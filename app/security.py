"""Hash kata sandi, token sesi, dan dependency otorisasi."""
import hashlib
import hmac
import secrets
import time

import jwt
from fastapi import Depends, Request

from .config import settings
from .db import get_db
from .errors import AppError

COOKIE_NAME = "jb_token"
PBKDF2_ITERATIONS = 600_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt, digest = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
        return hmac.compare_digest(calc.hex(), digest)
    except ValueError:
        return False


def create_token(user_id: int) -> str:
    now = int(time.time())
    payload = {"sub": str(user_id), "iat": now, "exp": now + settings.token_hours * 3600}
    return jwt.encode(payload, settings.secret_key, algorithm="HS256")


def current_user(request: Request, db=Depends(get_db)) -> dict:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise AppError("Silakan login terlebih dahulu.", 401)
    try:
        user_id = int(jwt.decode(token, settings.secret_key, algorithms=["HS256"])["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise AppError("Sesi tidak valid atau kedaluwarsa. Silakan login ulang.", 401)
    # Peran selalu dibaca dari database, bukan dari token.
    user = db.one(
        "SELECT id, nama, email, no_hp, role FROM users WHERE id=%s AND is_active=1", (user_id,)
    )
    if not user:
        raise AppError("Akun tidak aktif.", 401)
    return user


def require_officer(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "petugas":
        raise AppError("Hanya petugas yang dapat mengakses fitur ini.", 403)
    return user
