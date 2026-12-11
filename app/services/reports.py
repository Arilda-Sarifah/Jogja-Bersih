"""Aturan bisnis laporan: pengiriman, batas laporan per lokasi, dan review petugas."""
import math
from datetime import timedelta

from ..config import settings
from ..errors import AppError
from ..geo import get_boundary, haversine_m
from ..photos import delete_files, process_photo, save_photo
from ..timeutil import iso_wib, utcnow

SEVERITY_LABELS = {1: "Ringan", 2: "Sedang", 3: "Berat", 4: "Kritis"}

# status asal -> status tujuan yang diizinkan
TRANSITIONS = {
    "menunggu": {"terverifikasi", "ditolak"},
    "terverifikasi": {"terverifikasi", "ditolak", "selesai"},
    "ditolak": {"terverifikasi"},
    "selesai": {"terverifikasi"},
}


def nearby_own_reports(db, user_id: int, lat: float, lng: float) -> int:
    """Jumlah laporan milik pengguna dalam radius 'lokasi yang sama'."""
    radius = settings.same_place_radius_m
    dlat = radius / 110_000  # prefilter kotak, sedikit lebih lebar dari radius
    dlng = radius / (110_000 * math.cos(math.radians(lat)))
    sql = (
        "SELECT latitude, longitude FROM reports WHERE user_id=%s "
        "AND latitude BETWEEN %s AND %s AND longitude BETWEEN %s AND %s"
    )
    params = [user_id, lat - dlat, lat + dlat, lng - dlng, lng + dlng]
    if not settings.count_rejected:
        sql += " AND status <> 'ditolak'"
    if settings.limit_window_days > 0:
        sql += " AND created_at >= %s"
        params.append(utcnow() - timedelta(days=settings.limit_window_days))
    rows = db.query(sql, params)
    return sum(haversine_m(lat, lng, r["latitude"], r["longitude"]) <= radius for r in rows)


def quota(db, user_id: int, lat: float, lng: float) -> dict:
    used = nearby_own_reports(db, user_id, lat, lng)
    limit = settings.max_reports_per_place
    return {
        "used": used,
        "limit": limit,
        "remaining": max(0, limit - used),
        "radius_m": settings.same_place_radius_m,
        "inside_area": get_boundary().contains(lat, lng),
    }


def validate_location(lat, lng, accuracy, source):
    if not (math.isfinite(lat) and math.isfinite(lng)):
        raise AppError("Koordinat tidak valid.")
    if source not in ("gps", "manual"):
        raise AppError("Sumber lokasi tidak dikenal.")
    if source == "manual" and not settings.allow_manual_location:
        raise AppError("Lokasi harus dideteksi otomatis oleh GPS perangkat.")
    if source == "gps":
        if accuracy is None or not math.isfinite(accuracy) or accuracy < 0:
            raise AppError("Akurasi GPS tidak tersedia. Deteksi ulang lokasi Anda.")
        if accuracy > settings.max_gps_accuracy_m:
            raise AppError(
                f"Akurasi GPS ±{accuracy:.0f} m terlalu rendah (maksimal ±{settings.max_gps_accuracy_m} m). "
                "Pindah ke area terbuka lalu deteksi ulang."
            )
    if not get_boundary().contains(lat, lng):
        raise AppError("Lokasi berada di luar wilayah layanan Kota Yogyakarta.")


def submit_report(db, user_id: int, lat: float, lng: float, accuracy, source: str,
                  description: str, photo_bytes: bytes) -> dict:
    description = (description or "").strip()
    if len(description) > 500:
        raise AppError("Keterangan maksimal 500 karakter.")
    validate_location(lat, lng, accuracy, source)
    photo = process_photo(photo_bytes, settings.max_upload_mb * 1024 * 1024)

    # Kunci baris pengguna agar dua unggahan bersamaan tidak bisa melewati batas.
    # commit() dulu supaya snapshot transaksi baru dimulai setelah kunci diperoleh.
    db.commit()
    db.one("SELECT id FROM users WHERE id=%s FOR UPDATE", (user_id,))

    if db.one("SELECT id FROM reports WHERE photo_sha256=%s", (photo.sha256,)):
        db.rollback()
        raise AppError("Foto ini sudah pernah dilaporkan. Ambil foto baru di lokasi.", 409)

    used = nearby_own_reports(db, user_id, lat, lng)
    if used >= settings.max_reports_per_place:
        db.rollback()
        raise AppError(
            f"Batas tercapai: Anda sudah melapor {used} kali dalam radius "
            f"{settings.same_place_radius_m} m dari titik ini (maksimal {settings.max_reports_per_place}).",
            409,
        )

    now = utcnow()
    exif_lat = exif_lng = exif_distance = None
    if photo.exif_gps:
        exif_lat, exif_lng = photo.exif_gps
        exif_distance = haversine_m(lat, lng, exif_lat, exif_lng)

    full, thumb = save_photo(photo, settings.upload_dir, now)
    try:
        report_id = db.execute(
            "INSERT INTO reports (user_id, latitude, longitude, gps_accuracy_m, location_source, "
            "exif_latitude, exif_longitude, exif_distance_m, photo_path, thumb_path, photo_sha256, "
            "description, status, created_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,'menunggu',%s)",
            (user_id, lat, lng, accuracy if source == "gps" else None, source, exif_lat, exif_lng,
             exif_distance, full, thumb, photo.sha256, description, now),
        )
        db.commit()
    except Exception as exc:
        db.rollback()
        delete_files(settings.upload_dir, full, thumb)
        if type(exc).__name__ == "IntegrityError":  # foto sama dikirim bersamaan oleh akun lain
            raise AppError("Foto ini sudah pernah dilaporkan.", 409)
        raise
    return {
        "id": report_id,
        "status": "menunggu",
        "remaining_here": settings.max_reports_per_place - used - 1,
        "created_at": iso_wib(now),
    }


def review_report(db, officer_id: int, report_id: int, status: str, severity=None,
                  note: str = "", volume_m3=None) -> dict:
    note = (note or "").strip()
    db.commit()
    report = db.one("SELECT id, status, severity, volume_m3 FROM reports WHERE id=%s FOR UPDATE", (report_id,))
    if not report:
        raise AppError("Laporan tidak ditemukan.", 404)
    old = report["status"]
    if status not in TRANSITIONS.get(old, set()):
        db.rollback()
        raise AppError(f"Status '{old}' tidak dapat diubah menjadi '{status}'.", 409)
    if status == "terverifikasi":
        severity = severity if severity is not None else report["severity"]
        if severity not in SEVERITY_LABELS:
            db.rollback()
            raise AppError("Tingkat keparahan (1-4) wajib dipilih saat verifikasi.")
        volume_m3 = volume_m3 if volume_m3 is not None else report["volume_m3"]
    else:
        if status == "ditolak" and not note:
            db.rollback()
            raise AppError("Alasan penolakan wajib diisi.")
        # penilaian lama dipertahankan saat selesai, dihapus saat ditolak
        severity = report["severity"] if status == "selesai" else None
        volume_m3 = report["volume_m3"] if status == "selesai" else None
    if len(note) > 500:
        db.rollback()
        raise AppError("Catatan maksimal 500 karakter.")

    now = utcnow()
    resolved_at = now if status == "selesai" else None
    if old == "menunggu" or status != "selesai":
        db.execute(
            "UPDATE reports SET status=%s, severity=%s, volume_m3=%s, review_note=%s, reviewed_by=%s, "
            "reviewed_at=COALESCE(reviewed_at, %s), resolved_at=%s WHERE id=%s",
            (status, severity, volume_m3, note, officer_id, now, resolved_at, report_id),
        )
    else:
        db.execute(
            "UPDATE reports SET status=%s, review_note=%s, resolved_at=%s WHERE id=%s",
            (status, note, resolved_at, report_id),
        )
    db.execute(
        "INSERT INTO review_logs (report_id, officer_id, from_status, to_status, severity, note, created_at) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s)",
        (report_id, officer_id, old, status, severity, note, now),
    )
    db.commit()
    return {"id": report_id, "status": status, "severity": severity}


def serialize(row: dict) -> dict:
    out = dict(row)
    for key in ("created_at", "reviewed_at", "resolved_at"):
        if key in out:
            out[key] = iso_wib(out[key])
    if out.get("severity"):
        out["severity_label"] = SEVERITY_LABELS[out["severity"]]
    return out
