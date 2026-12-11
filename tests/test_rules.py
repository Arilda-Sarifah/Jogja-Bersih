import pytest

from app.analytics.common import load_points
from app.config import settings
from app.errors import AppError
from app.seed import clear_demo, seed_demo
from app.services import reports as svc

LAT, LNG = -7.8000, 110.3700
M = 1 / 111_195  # ±1 meter dalam derajat lintang


def send(db, user, photo, lat=LAT, lng=LNG, accuracy=10, source="gps"):
    return svc.submit_report(db, user, lat, lng, accuracy, source, "", photo)


def test_fourth_report_at_same_place_is_rejected(db, make_user, make_photo):
    user = make_user()
    for i in range(3):
        assert send(db, user, make_photo(), LAT + i * 5 * M)["remaining_here"] == 2 - i
    with pytest.raises(AppError) as err:
        send(db, user, make_photo(), LAT + 12 * M)
    assert err.value.status == 409
    assert db.one("SELECT COUNT(*) AS n FROM reports")["n"] == 3


def test_limit_is_per_person_and_per_place(db, make_user, make_photo):
    a, b = make_user(), make_user()
    for _ in range(3):
        send(db, a, make_photo())
    send(db, b, make_photo())                      # orang lain di titik sama
    send(db, a, make_photo(), LAT + 40 * M)        # orang sama di tempat lain
    assert svc.quota(db, a, LAT, LNG)["remaining"] == 0
    assert svc.quota(db, b, LAT, LNG)["remaining"] == 2


def test_rejected_reports_count_unless_configured(db, make_user, make_photo, monkeypatch):
    user, officer = make_user(), make_user("petugas")
    ids = [send(db, user, make_photo())["id"] for _ in range(3)]
    svc.review_report(db, officer, ids[0], "ditolak", note="buram")
    with pytest.raises(AppError):
        send(db, user, make_photo())
    monkeypatch.setattr(settings, "count_rejected", False)
    send(db, user, make_photo())


def test_same_photo_cannot_be_sent_twice(db, make_user, make_photo):
    photo = make_photo()
    send(db, make_user(), photo)
    with pytest.raises(AppError, match="sudah pernah"):
        send(db, make_user(), photo, LAT + 500 * M)


@pytest.mark.parametrize("kwargs,message", [
    ({"accuracy": 500}, "terlalu rendah"),
    ({"accuracy": None}, "tidak tersedia"),
    ({"source": "manual"}, "otomatis"),
    ({"lat": -6.2, "lng": 106.8}, "luar wilayah"),
    ({"lat": float("nan")}, "tidak valid"),
])
def test_invalid_locations(db, make_user, make_photo, kwargs, message):
    with pytest.raises(AppError, match=message):
        send(db, make_user(), make_photo(), **kwargs)


@pytest.mark.parametrize("data", [b"", b"<?php echo 1; ?>"])
def test_invalid_files(db, make_user, data):
    with pytest.raises(AppError):
        send(db, make_user(), data)


def test_photo_saved_locally_and_path_recorded(db, make_user, make_photo):
    rid = send(db, make_user(), make_photo(fmt="PNG"))["id"]
    row = db.one("SELECT photo_path, thumb_path FROM reports WHERE id=%s", (rid,))
    assert (settings.upload_dir / row["photo_path"]).is_file()
    assert (settings.upload_dir / row["thumb_path"]).is_file()


def test_only_reviewed_reports_enter_analysis(db, make_user, make_photo):
    user, officer = make_user(), make_user("petugas")
    ids = [send(db, user, make_photo(), LAT + i * 100 * M)["id"] for i in range(4)]
    assert len(load_points(db)) == 0
    svc.review_report(db, officer, ids[0], "terverifikasi", severity=3)
    svc.review_report(db, officer, ids[1], "terverifikasi", severity=1)
    svc.review_report(db, officer, ids[1], "selesai")
    svc.review_report(db, officer, ids[2], "ditolak", note="bukan sampah")
    points = load_points(db)
    assert sorted(points.ids) == ids[:2]
    assert sorted(points.severity) == [1, 3]
    assert list(load_points(db, open_only=True).ids) == [ids[0]]
    assert list(load_points(db, min_severity=2).ids) == [ids[0]]
    assert db.one("SELECT COUNT(*) AS n FROM review_logs")["n"] == 4


def test_review_validation(db, make_user, make_photo):
    officer = make_user("petugas")
    rid = send(db, make_user(), make_photo())["id"]
    for status, extra in [("terverifikasi", {}), ("terverifikasi", {"severity": 7}),
                          ("ditolak", {}), ("selesai", {})]:
        with pytest.raises(AppError):
            svc.review_report(db, officer, rid, status, **extra)
    assert db.one("SELECT status FROM reports WHERE id=%s", (rid,))["status"] == "menunggu"


def test_seed_respects_limit_and_can_be_cleared(db):
    seed_demo(db, 120)
    rows = db.query("SELECT user_id, latitude, longitude FROM reports")
    assert len(rows) == 120
    from app.geo import haversine_m

    # laporan ke-n seorang pengguna tidak boleh punya >= 3 pendahulu dalam radius
    seen = []
    for r in db.query("SELECT user_id, latitude, longitude FROM reports ORDER BY id"):
        near = sum(u == r["user_id"] and haversine_m(a, b, r["latitude"], r["longitude"]) <= 25 for u, a, b in seen)
        assert near < 3
        seen.append((r["user_id"], r["latitude"], r["longitude"]))
    clear_demo(db)
    assert db.one("SELECT COUNT(*) AS n FROM users")["n"] == 0


def test_service_area_extends_5km_beyond_city(monkeypatch):
    from app.geo import get_boundary, haversine_m

    get_boundary.cache_clear()
    b = get_boundary()
    assert haversine_m(-7.845, 110.38, b.south, 110.38) == pytest.approx(5000, abs=5)
    assert b.contains(-7.8449 - 4.9 / 111.195, 110.38)        # 4,9 km di selatan batas kota: diterima
    assert not b.contains(-7.845 - 5.2 / 111.195, 110.38)      # 5,2 km: ditolak
    monkeypatch.setattr(settings, "boundary_buffer_km", 0)
    get_boundary.cache_clear()
    assert not get_boundary().contains(-7.846, 110.38)
    get_boundary.cache_clear()
