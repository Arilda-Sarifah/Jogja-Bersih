"""Konfigurasi aplikasi, dibaca dari environment / berkas .env."""
import os
import secrets
from dataclasses import dataclass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

try:
    from dotenv import load_dotenv

    load_dotenv(BASE_DIR / ".env")
except ImportError:  # pragma: no cover - dotenv opsional
    pass


def _int(name: str, default: int) -> int:
    return int(os.getenv(name, default))


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "ya"}


def _path(name: str, default: str) -> Path:
    p = Path(os.getenv(name, default))
    return p if p.is_absolute() else BASE_DIR / p


@dataclass
class Settings:
    db_host: str = os.getenv("DB_HOST", "127.0.0.1")
    db_port: int = _int("DB_PORT", 3306)
    db_user: str = os.getenv("DB_USER", "jogja")
    db_password: str = os.getenv("DB_PASSWORD", "")
    db_name: str = os.getenv("DB_NAME", "jogja_bersih")

    # Jika SECRET_KEY kosong, kunci acak dibuat saat start (sesi login hilang saat restart).
    secret_key: str = os.getenv("SECRET_KEY") or secrets.token_urlsafe(48)
    token_hours: int = _int("TOKEN_HOURS", 12)
    cookie_secure: bool = _bool("COOKIE_SECURE", False)

    # Penyimpanan foto di disk lokal. Database hanya menyimpan path relatif.
    upload_dir: Path = _path("UPLOAD_DIR", "storage/uploads")
    max_upload_mb: int = _int("MAX_UPLOAD_MB", 10)

    # Aturan kualitas laporan
    same_place_radius_m: int = _int("SAME_PLACE_RADIUS_M", 25)
    max_reports_per_place: int = _int("MAX_REPORTS_PER_PLACE", 3)
    limit_window_days: int = _int("LIMIT_WINDOW_DAYS", 0)  # 0 = sepanjang waktu
    count_rejected: bool = _bool("COUNT_REJECTED", True)
    max_gps_accuracy_m: int = _int("MAX_GPS_ACCURACY_M", 100)
    allow_manual_location: bool = _bool("ALLOW_MANUAL_LOCATION", False)

    # Batas wilayah studi: GeoJSON (opsional) atau kotak batas perkiraan
    boundary_file: Path = _path("BOUNDARY_FILE", "data/batas_kota.geojson")
    bbox_south: float = float(os.getenv("BBOX_SOUTH", -7.845))
    bbox_west: float = float(os.getenv("BBOX_WEST", 110.340))
    bbox_north: float = float(os.getenv("BBOX_NORTH", -7.763))
    bbox_east: float = float(os.getenv("BBOX_EAST", 110.415))
    # Perluasan wilayah layanan ke segala arah (km) agar mudah diuji saat presentasi. 0 = tanpa perluasan.
    boundary_buffer_km: float = float(os.getenv("BOUNDARY_BUFFER_KM", 5))


settings = Settings()
