"""Data SINTETIS untuk demonstrasi. Bukan data sampah nyata Kota Yogyakarta.

Semua baris ditandai is_demo=1 dan dapat dihapus dengan `python -m app.cli clear-demo`.
"""
import hashlib
import io
import shutil
from datetime import timedelta

import numpy as np
from PIL import Image, ImageDraw

from .config import settings
from .errors import AppError
from .geo import get_boundary, haversine_m
from .timeutil import utcnow

# (porsi, offset relatif terhadap pusat wilayah [dy, dx] dalam meter, sebaran m, rata-rata keparahan)
HOTSPOTS = [
    (0.17, (900, -1200), 70, 3.1),
    (0.13, (-1500, 800), 90, 2.4),
    (0.11, (2100, 1500), 60, 2.0),
    (0.09, (-600, -2300), 110, 2.7),
    (0.07, (-2600, -300), 80, 1.7),
]
BURST = (0.12, (300, 2200), 80, 3.4)  # lonjakan 3 minggu terakhir (terlihat di tren temporal)


def _placeholder(number: int) -> bytes:
    img = Image.new("RGB", (480, 360), (222, 226, 220))
    draw = ImageDraw.Draw(img)
    draw.rectangle([12, 12, 467, 347], outline=(120, 130, 115), width=3)
    draw.text((160, 160), "FOTO CONTOH (DATA DEMO)", fill=(60, 70, 55))
    draw.text((210, 185), f"#{number}", fill=(60, 70, 55))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=70)
    return buf.getvalue()


def seed_demo(db, total: int = 450, seed: int = 7) -> str:
    if db.one("SELECT COUNT(*) AS n FROM reports WHERE is_demo=1")["n"]:
        raise AppError("Data demo sudah ada. Jalankan clear-demo terlebih dahulu.")
    rng = np.random.default_rng(seed)
    boundary = get_boundary()
    proj = boundary.projection
    now = utcnow()
    folder = settings.upload_dir / "demo"
    folder.mkdir(parents=True, exist_ok=True)

    users = []
    for i in range(150):
        users.append(db.execute(
            "INSERT INTO users (nama, email, no_hp, password_hash, role, is_active, is_demo, created_at) "
            "VALUES (%s,%s,%s,'!','warga',0,1,%s)",
            (f"Warga Contoh {i + 1:03d}", f"demo{i + 1:03d}@contoh.invalid", f"DEMO{i + 1:05d}", now)))
    officer = db.execute(
        "INSERT INTO users (nama, email, no_hp, password_hash, role, is_active, is_demo, created_at) "
        "VALUES (%s,%s,%s,'!','petugas',0,1,%s)",
        ("Petugas Contoh", "petugas.demo@contoh.invalid", "DEMOPTG", now))

    history: dict = {u: [] for u in users}
    shares = [h[0] for h in HOTSPOTS] + [BURST[0]]
    shares.append(1 - sum(shares))
    created = attempts = 0
    while created < total and attempts < total * 20:
        attempts += 1
        group = int(rng.choice(len(shares), p=shares))
        if group < len(HOTSPOTS) + 1:
            _, (dy, dx), spread, mean_sev = (HOTSPOTS + [BURST])[group]
            x, y = rng.normal(dx, spread), rng.normal(dy, spread)
            lat, lng = proj.to_latlng(x, y)
        else:
            lat = rng.uniform(boundary.south, boundary.north)
            lng = rng.uniform(boundary.west, boundary.east)
            mean_sev = 1.8
        lat, lng = float(lat), float(lng)
        if not boundary.contains(lat, lng):
            continue
        age = rng.uniform(0, 21) if group == len(HOTSPOTS) else rng.uniform(0, 180)
        day = now - timedelta(days=int(age))
        hour_wib = int(rng.choice([6, 7, 8, 9, 12, 16, 17, 18], p=[.17, .22, .17, .09, .08, .1, .1, .07]))
        when = day.replace(hour=(hour_wib - 7) % 24, minute=int(rng.integers(60)), second=0)
        if (hour_wib - 7) < 0:
            when -= timedelta(days=1)
        if when > now:
            when -= timedelta(days=1)

        user = users[int(rng.integers(len(users)))]
        near = sum(haversine_m(lat, lng, a, b) <= settings.same_place_radius_m for a, b in history[user])
        if near >= settings.max_reports_per_place:
            continue
        history[user].append((lat, lng))
        created += 1

        age_days = (now - when).total_seconds() / 86400
        roll = rng.random()
        if age_days < 4 and roll < 0.55:
            status = "menunggu"
        elif roll < 0.06:
            status = "ditolak"
        elif age_days > 30 and roll < 0.55:
            status = "selesai"
        else:
            status = "terverifikasi"
        severity = int(np.clip(round(rng.normal(mean_sev, 0.8)), 1, 4))
        reviewed = None if status == "menunggu" else min(now, when + timedelta(hours=float(rng.uniform(2, 40))))
        resolved = min(now, reviewed + timedelta(days=float(rng.uniform(1, 12)))) if status == "selesai" else None

        data = _placeholder(created)
        relative = f"demo/demo_{created:05d}.jpg"
        (settings.upload_dir / relative).write_bytes(data)
        db.execute(
            "INSERT INTO reports (user_id, latitude, longitude, gps_accuracy_m, location_source, photo_path, "
            "thumb_path, photo_sha256, description, status, severity, review_note, reviewed_by, reviewed_at, "
            "resolved_at, is_demo, created_at) VALUES (%s,%s,%s,%s,'gps',%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,1,%s)",
            (user, lat, lng, float(rng.uniform(4, 30)), relative, relative,
             hashlib.sha256(data).hexdigest(), "Data contoh: tumpukan sampah liar", status,
             severity if status in ("terverifikasi", "selesai") else None,
             "Data contoh: foto tidak jelas" if status == "ditolak" else "",
             officer if reviewed else None, reviewed, resolved, when))

    facilities = 0
    kinds = [("tps", 400), ("tps3r", 450), ("kontainer", 250), ("tong", 150)]
    while facilities < 40:
        lat = float(rng.uniform(boundary.south, boundary.north))
        lng = float(rng.uniform(boundary.west, boundary.east))
        if not boundary.contains(lat, lng):
            continue
        facilities += 1
        kind, radius = kinds[facilities % len(kinds)]
        db.execute(
            "INSERT INTO facilities (name, type, latitude, longitude, service_radius_m, is_demo, created_at) "
            "VALUES (%s,%s,%s,%s,%s,1,%s)",
            (f"Fasilitas Contoh {facilities:02d}", kind, lat, lng, radius, now))
    db.commit()
    return f"Data demo dibuat: {created} laporan sintetis, {facilities} fasilitas contoh."


def clear_demo(db) -> str:
    # laporan asli yang di-review akun demo tidak mungkin ada karena akun demo tidak bisa login
    db.execute("DELETE FROM review_logs WHERE report_id IN (SELECT id FROM reports WHERE is_demo=1)")
    db.execute("DELETE FROM reports WHERE is_demo=1")
    db.execute("DELETE FROM facilities WHERE is_demo=1")
    db.execute("DELETE FROM users WHERE is_demo=1")
    db.commit()
    shutil.rmtree(settings.upload_dir / "demo", ignore_errors=True)
    return "Data demo dihapus."
