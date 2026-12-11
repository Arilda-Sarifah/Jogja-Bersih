"""Ringkasan publik untuk halaman utama: hanya data agregat dari laporan terverifikasi.

Tidak memuat foto, nama/kontak pelapor, maupun catatan internal petugas.
"""
import threading
import time

from fastapi import APIRouter, Depends

from ..analytics.clustering import dbscan_clusters
from ..analytics.common import load_points
from ..analytics.coverage import coverage_analysis
from ..analytics.priority import priority_ranking
from ..analytics.temporal import temporal_trend
from ..db import get_db
from ..geo import get_boundary
from ..timeutil import iso_wib, to_wib, utcnow

router = APIRouter(prefix="/api/public", tags=["publik"])

CACHE_SECONDS = 60
_cache: dict = {"at": 0.0, "data": None}
_lock = threading.Lock()


def _build(db) -> dict:
    boundary = get_boundary()
    now = to_wib(utcnow())
    points = load_points(db)
    facilities = db.query(
        "SELECT id, name, type, latitude, longitude, service_radius_m FROM facilities WHERE is_active=1")

    counts = {s: 0 for s in ("menunggu", "terverifikasi", "ditolak", "selesai")}
    for row in db.query("SELECT status, COUNT(*) AS n FROM reports GROUP BY status"):
        counts[row["status"]] = row["n"]
    critical = db.one("SELECT COUNT(*) AS n FROM reports WHERE status='terverifikasi' AND severity=4")["n"]
    demo = db.one("SELECT COUNT(*) AS n FROM reports WHERE is_demo=1")["n"]

    ranking = priority_ranking(points, facilities, boundary, now)["items"][:15]
    for item in ranking:
        item.pop("report_ids", None)
        item.pop("factors", None)

    clusters = dbscan_clusters(points, boundary)
    cover = coverage_analysis(points, facilities, boundary)
    trend = temporal_trend(points)

    decisions = db.query(
        "SELECT id, title, action_type, latitude, longitude, priority_score, status, due_date, created_at "
        "FROM decisions WHERE status <> 'batal' ORDER BY created_at DESC, id DESC LIMIT 30")
    for d in decisions:
        d["created_at"] = iso_wib(d["created_at"])
        d["due_date"] = str(d["due_date"]) if d["due_date"] else None

    return {
        "generated_at": iso_wib(utcnow()),
        "boundary": boundary.as_dict(),
        "counts": counts,
        "total": sum(counts.values()),
        "analyzed": len(points),
        "critical_open": critical,
        "demo_reports": demo,
        "heat": [[round(a, 5), round(b, 5), int(c)] for a, b, c in zip(points.lat, points.lng, points.severity)],
        "ranking": ranking,
        "clusters": [{k: c[k] for k in ("rank", "count", "open_count", "mean_severity", "lat", "lng",
                                         "radius_m", "hull")} for c in clusters["clusters"][:8]],
        "clusters_summary": {"n": len(clusters["clusters"]), "noise": clusters["noise"]},
        "coverage": {k: cover[k] for k in ("facilities", "area_coverage_pct", "report_coverage_pct",
                                           "severity_coverage_pct", "projected_severity_coverage_pct",
                                           "new_radius_m")} | {"recommendations": cover["recommendations"][:3]},
        "facilities": [{"name": f["name"], "type": f["type"], "lat": f["latitude"], "lng": f["longitude"],
                        "radius": f["service_radius_m"]} for f in facilities],
        "trend": {"mk": trend["trend"], "last_30": trend["last_30"], "prev_30": trend["prev_30"],
                  "prev_30_complete": trend.get("prev_30_complete", False),
                  "weekly": trend["weekly"], "by_hour": trend["by_hour"]},
        "decisions": decisions,
    }


@router.get("/overview")
def overview(db=Depends(get_db)):
    with _lock:
        if _cache["data"] is None or time.time() - _cache["at"] > CACHE_SECONDS:
            _cache["data"], _cache["at"] = _build(db), time.time()
        return _cache["data"]
