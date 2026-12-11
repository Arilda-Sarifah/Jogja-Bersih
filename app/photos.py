"""Validasi, pembersihan, dan penyimpanan foto di disk lokal."""
import hashlib
import io
import uuid
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

from .errors import AppError

Image.MAX_IMAGE_PIXELS = 60_000_000  # cegah "decompression bomb"
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "MPO"}


@dataclass
class ProcessedPhoto:
    sha256: str
    full: bytes
    thumb: bytes
    exif_gps: tuple | None


def _exif_gps(img):
    """Ambil koordinat GPS dari EXIF (jika ada) sebagai pembanding untuk petugas."""
    try:
        gps = img.getexif().get_ifd(0x8825)
        if not gps or 2 not in gps or 4 not in gps:
            return None

        def degrees(v):
            return float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600

        lat, lng = degrees(gps[2]), degrees(gps[4])
        if gps.get(1) == "S":
            lat = -lat
        if gps.get(3) == "W":
            lng = -lng
        if not (-90 <= lat <= 90 and -180 <= lng <= 180) or (lat == 0 and lng == 0):
            return None
        return lat, lng
    except Exception:  # EXIF rusak tidak boleh menggagalkan laporan
        return None


def _jpeg(img, max_side: int, quality: int) -> bytes:
    copy = img.copy()
    copy.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    copy.save(buf, "JPEG", quality=quality)  # disimpan ulang tanpa metadata EXIF
    return buf.getvalue()


def process_photo(data: bytes, max_bytes: int) -> ProcessedPhoto:
    if not data:
        raise AppError("Foto wajib diunggah.")
    if len(data) > max_bytes:
        raise AppError(f"Ukuran foto melebihi {max_bytes // (1024 * 1024)} MB.", 413)
    try:
        img = Image.open(io.BytesIO(data))
        if img.format not in ALLOWED_FORMATS:
            raise AppError("Format foto harus JPG, PNG, atau WEBP.", 415)
        gps = _exif_gps(img)
        img.load()
        img = ImageOps.exif_transpose(img).convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise AppError("Berkas bukan foto yang valid.", 415)
    if min(img.size) < 200:
        raise AppError("Resolusi foto terlalu kecil (minimal 200 piksel).")
    return ProcessedPhoto(
        sha256=hashlib.sha256(data).hexdigest(),
        full=_jpeg(img, 1600, 85),
        thumb=_jpeg(img, 360, 75),
        exif_gps=gps,
    )


def save_photo(photo: ProcessedPhoto, upload_dir: Path, when) -> tuple[str, str]:
    """Simpan ke <upload_dir>/YYYY/MM/<uuid>.jpg dan kembalikan path relatif."""
    folder = Path(f"{when:%Y}") / f"{when:%m}"
    (upload_dir / folder).mkdir(parents=True, exist_ok=True)
    name = uuid.uuid4().hex
    full = folder / f"{name}.jpg"
    thumb = folder / f"{name}_thumb.jpg"
    (upload_dir / full).write_bytes(photo.full)
    (upload_dir / thumb).write_bytes(photo.thumb)
    return full.as_posix(), thumb.as_posix()


def delete_files(upload_dir: Path, *paths: str):
    for p in paths:
        (upload_dir / p).unlink(missing_ok=True)


def resolve_photo(upload_dir: Path, relative: str) -> Path:
    root = upload_dir.resolve()
    target = (root / relative).resolve()
    if not target.is_relative_to(root) or not target.is_file():
        raise AppError("Foto tidak ditemukan di penyimpanan.", 404)
    return target
