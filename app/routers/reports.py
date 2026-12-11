"""Laporan warga (LBS) dan review petugas."""
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from ..config import settings
from ..db import get_db
from ..errors import AppError
from ..geo import get_boundary, haversine_m
from ..photos import resolve_photo
from ..security import current_user, require_officer
from ..services import reports as service

router = APIRouter(prefix="/api", tags=["laporan"])

STATUSES = ("menunggu", "terverifikasi", "ditolak", "selesai")


class ReviewIn(BaseModel):
    status: str
    severity: Optional[int] = Field(default=None, ge=1, le=4)
    volume_m3: Optional[float] = Field(default=None, ge=0, le=10000)
    note: str = Field(default="", max_length=500)


@router.get("/config")
def public_config():
    return {
        "same_place_radius_m": settings.same_place_radius_m,
        "max_reports_per_place": settings.max_reports_per_place,
        "max_gps_accuracy_m": settings.max_gps_accuracy_m,
        "allow_manual_location": settings.allow_manual_location,
        "max_upload_mb": settings.max_upload_mb,
        "boundary": get_boundary().as_dict(),
        "severity_labels": service.SEVERITY_LABELS,
    }


@router.post("/reports", status_code=201)
def create_report(
    photo: UploadFile = File(...),
    latitude: float = Form(...),
    longitude: float = Form(...),
    accuracy: Optional[float] = Form(None),
    source: str = Form("gps"),
    description: str = Form(""),
    user=Depends(current_user),
    db=Depends(get_db),
):
    if user["role"] != "warga":
        raise AppError("Pelaporan hanya untuk akun warga.", 403)
    data = photo.file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    return service.submit_report(db, user["id"], latitude, longitude, accuracy, source, description, data)


@router.get("/reports/quota")
def report_quota(latitude: float = Query(..., ge=-90, le=90), longitude: float = Query(..., ge=-180, le=180),
                 user=Depends(current_user), db=Depends(get_db)):
    return service.quota(db, user["id"], latitude, longitude)


@router.get("/reports/mine")
def my_reports(user=Depends(current_user), db=Depends(get_db)):
    rows = db.query(
        "SELECT id, latitude, longitude, description, status, severity, review_note, created_at, reviewed_at "
        "FROM reports WHERE user_id=%s ORDER BY created_at DESC, id DESC LIMIT 200", (user["id"],))
    return [service.serialize(r) for r in rows]


@router.get("/reports/{report_id}/photo")
def report_photo(report_id: int, thumb: bool = False, user=Depends(current_user), db=Depends(get_db)):
    row = db.one("SELECT user_id, photo_path, thumb_path FROM reports WHERE id=%s", (report_id,))
    if not row or (user["role"] != "petugas" and row["user_id"] != user["id"]):
        raise AppError("Foto tidak ditemukan.", 404)
    path = resolve_photo(settings.upload_dir, row["thumb_path" if thumb else "photo_path"])
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})


@router.get("/review/queue")
def review_queue(status: str = "menunggu", page: int = Query(1, ge=1), per_page: int = Query(20, ge=1, le=100),
                 officer=Depends(require_officer), db=Depends(get_db)):
    if status not in STATUSES:
        raise AppError("Status tidak dikenal.")
    order = "ASC" if status == "menunggu" else "DESC"  # antrean: yang terlama dulu
    rows = db.query(
        "SELECT r.id, r.latitude, r.longitude, r.status, r.severity, r.description, r.created_at, "
        "r.is_demo, u.nama AS pelapor FROM reports r JOIN users u ON u.id=r.user_id "
        f"WHERE r.status=%s ORDER BY r.created_at {order}, r.id {order} LIMIT %s OFFSET %s",
        (status, per_page, (page - 1) * per_page))
    counts = {s: 0 for s in STATUSES}
    for row in db.query("SELECT status, COUNT(*) AS n FROM reports GROUP BY status"):
        counts[row["status"]] = row["n"]
    return {"items": [service.serialize(r) for r in rows], "counts": counts, "page": page, "per_page": per_page}


@router.get("/review/{report_id}")
def review_detail(report_id: int, officer=Depends(require_officer), db=Depends(get_db)):
    row = db.one(
        "SELECT r.id, r.user_id, r.latitude, r.longitude, r.gps_accuracy_m, r.location_source, "
        "r.exif_distance_m, r.photo_path, r.description, r.status, r.severity, r.volume_m3, r.review_note, "
        "r.created_at, r.reviewed_at, r.resolved_at, r.is_demo, u.nama AS pelapor, u.no_hp "
        "FROM reports r JOIN users u ON u.id=r.user_id WHERE r.id=%s", (report_id,))
    if not row:
        raise AppError("Laporan tidak ditemukan.", 404)
    lat, lng = row["latitude"], row["longitude"]
    candidates = db.query(
        "SELECT id, user_id, latitude, longitude, status, severity, created_at FROM reports "
        "WHERE id<>%s AND latitude BETWEEN %s AND %s AND longitude BETWEEN %s AND %s "
        "ORDER BY created_at DESC LIMIT 200",
        (report_id, lat - 0.001, lat + 0.001, lng - 0.001, lng + 0.001))
    nearby = []
    for other in candidates:
        distance = haversine_m(lat, lng, other["latitude"], other["longitude"])
        if distance <= 75:
            same_user = other.pop("user_id") == row["user_id"]
            nearby.append({**service.serialize(other), "distance_m": distance, "same_reporter": same_user})
    logs = db.query(
        "SELECT l.from_status, l.to_status, l.severity, l.note, l.created_at, u.nama AS petugas "
        "FROM review_logs l JOIN users u ON u.id=l.officer_id WHERE l.report_id=%s ORDER BY l.id", (report_id,))
    row.pop("user_id")
    return {"report": service.serialize(row), "nearby": nearby,
            "logs": [service.serialize(x) for x in logs]}


@router.post("/review/{report_id}")
def review(report_id: int, body: ReviewIn, officer=Depends(require_officer), db=Depends(get_db)):
    return service.review_report(db, officer["id"], report_id, body.status, body.severity,
                                 body.note, body.volume_m3)
