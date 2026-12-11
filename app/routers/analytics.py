"""Endpoint dashboard dan Geospatial Intelligence (khusus petugas)."""
import csv
import io
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, Query, Response

from ..analytics.clustering import dbscan_clusters
from ..analytics.common import load_points
from ..analytics.coverage import coverage_analysis
from ..analytics.heatmap import density_heatmap
from ..analytics.priority import priority_ranking
from ..analytics.temporal import temporal_trend
from ..db import get_db
from ..errors import AppError
from ..geo import get_boundary
from ..security import require_officer
from ..services.reports import serialize
from ..timeutil import iso_wib, to_wib, utcnow

router = APIRouter(prefix="/api", tags=["analisis"], dependencies=[Depends(require_officer)])


class Filters:
    def __init__(
        self,
        date_from: Optional[date] = None,
        date_to: Optional[date] = None,
        min_severity: int = Query(1, ge=1, le=4),
        open_only: bool = False,
    ):
        if date_from and date_to and date_from > date_to:
            raise AppError("Tanggal awal harus sebelum tanggal akhir.")
        self.date_from, self.date_to = date_from, date_to
        self.min_severity, self.open_only = min_severity, open_only

    def load(self, db):
        return load_points(db, self.date_from, self.date_to, self.min_severity, self.open_only)


def active_facilities(db) -> list:
    return db.query(
        "SELECT id, name, type, latitude, longitude, service_radius_m FROM facilities WHERE is_active=1")


@router.get("/dashboard/summary")
def summary(db=Depends(get_db)):
    counts = {s: 0 for s in ("menunggu", "terverifikasi", "ditolak", "selesai")}
    for row in db.query("SELECT status, COUNT(*) AS n FROM reports GROUP BY status"):
        counts[row["status"]] = row["n"]
    demo = db.one("SELECT COUNT(*) AS n FROM reports WHERE is_demo=1")["n"]
    critical = db.one(
        "SELECT COUNT(*) AS n FROM reports WHERE status='terverifikasi' AND severity=4")["n"]
    return {"counts": counts, "total": sum(counts.values()), "critical_open": critical,
            "demo_reports": demo, "facilities": len(active_facilities(db))}


@router.get("/dashboard/points")
def map_points(status: Optional[str] = None, db=Depends(get_db)):
    sql = ("SELECT id, latitude, longitude, status, severity, description, created_at FROM reports")
    params = ()
    if status:
        sql += " WHERE status=%s"
        params = (status,)
    sql += " ORDER BY created_at DESC, id DESC LIMIT 5000"
    return [serialize(r) for r in db.query(sql, params)]


@router.get("/analytics/heatmap")
def heatmap(weight: str = Query("severity", pattern="^(severity|count)$"),
            f: Filters = Depends(), db=Depends(get_db)):
    return density_heatmap(f.load(db), get_boundary(), weight)


@router.get("/analytics/clusters")
def clusters(eps_m: float = Query(120, ge=20, le=1000), min_samples: int = Query(5, ge=2, le=50),
             f: Filters = Depends(), db=Depends(get_db)):
    result = dbscan_clusters(f.load(db), get_boundary(), eps_m, min_samples)
    result.pop("labels")
    for c in result["clusters"]:
        c.pop("members")
    return result


@router.get("/analytics/coverage")
def coverage(new_radius_m: float = Query(250, ge=50, le=2000), k: int = Query(5, ge=1, le=20),
             f: Filters = Depends(), db=Depends(get_db)):
    facilities = active_facilities(db)
    return coverage_analysis(f.load(db), facilities, get_boundary(), new_radius_m, k)


@router.get("/analytics/temporal")
def temporal(f: Filters = Depends(), db=Depends(get_db)):
    result = temporal_trend(f.load(db), f.date_from, f.date_to)
    rows = db.query("SELECT created_at, reviewed_at, resolved_at FROM reports WHERE reviewed_at IS NOT NULL")

    def median_hours(pairs):
        values = sorted((b - a).total_seconds() / 3600 for a, b in pairs)
        if not values:
            return None
        mid = len(values) // 2
        return values[mid] if len(values) % 2 else (values[mid - 1] + values[mid]) / 2

    result["median_review_hours"] = median_hours([(r["created_at"], r["reviewed_at"]) for r in rows])
    result["median_resolve_hours"] = median_hours(
        [(r["created_at"], r["resolved_at"]) for r in rows if r["resolved_at"]])
    return result


@router.get("/analytics/priority")
def priority(f: Filters = Depends(), db=Depends(get_db)):
    now = to_wib(utcnow())
    return priority_ranking(f.load(db), active_facilities(db), get_boundary(), now)


def _safe_cell(value):
    # cegah "CSV injection" saat dibuka di spreadsheet
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


@router.get("/export/reports.csv")
def export_csv(db=Depends(get_db)):
    columns = ["id", "created_at", "latitude", "longitude", "gps_accuracy_m", "location_source", "status",
               "severity", "volume_m3", "description", "review_note", "reviewed_at", "resolved_at",
               "photo_path", "is_demo"]
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(columns)
    for row in db.query(f"SELECT {', '.join(columns)} FROM reports ORDER BY id"):
        for key in ("created_at", "reviewed_at", "resolved_at"):
            row[key] = iso_wib(row[key])
        writer.writerow([_safe_cell(row[c]) for c in columns])
    return Response(out.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="laporan_jogja_bersih.csv"'})
