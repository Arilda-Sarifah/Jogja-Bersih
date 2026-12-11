import io
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.config import settings  # noqa: E402
from app.timeutil import utcnow  # noqa: E402
from tests.sqlite_db import SqliteDatabase  # noqa: E402


@pytest.fixture(autouse=True)
def default_rules(monkeypatch, tmp_path):
    """Tes tidak bergantung pada isi .env pengguna."""
    for name, value in {
        "same_place_radius_m": 25, "max_reports_per_place": 3, "limit_window_days": 0,
        "count_rejected": True, "max_gps_accuracy_m": 100, "allow_manual_location": False,
        "upload_dir": tmp_path / "uploads", "max_upload_mb": 10,
    }.items():
        monkeypatch.setattr(settings, name, value)


@pytest.fixture
def db():
    database = SqliteDatabase()
    database.create_schema()
    yield database
    database.close()


@pytest.fixture
def make_user(db):
    counter = {"n": 0}

    def create(role="warga"):
        counter["n"] += 1
        n = counter["n"]
        uid = db.execute(
            "INSERT INTO users (nama, email, no_hp, password_hash, role, created_at) VALUES (%s,%s,%s,'x',%s,%s)",
            (f"U{n}", f"u{n}@t.id", f"0812{n:08d}", role, utcnow()))
        db.commit()
        return uid

    return create


@pytest.fixture
def make_photo():
    rng = np.random.default_rng(1)

    def create(size=(400, 300), fmt="JPEG"):
        pixels = rng.integers(0, 255, (size[1], size[0], 3), dtype=np.uint8)
        buf = io.BytesIO()
        Image.fromarray(pixels).save(buf, fmt)
        return buf.getvalue()

    return create
