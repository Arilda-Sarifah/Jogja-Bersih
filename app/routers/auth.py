import re
import time

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field

from ..config import settings
from ..db import get_db
from ..errors import AppError
from ..security import COOKIE_NAME, create_token, current_user, hash_password, verify_password
from ..timeutil import utcnow

router = APIRouter(prefix="/api/auth", tags=["auth"])

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_FAILS, FAIL_WINDOW = 8, 900
_failures: dict = {}  # pembatas percobaan login (per proses)


class RegisterIn(BaseModel):
    nama: str = Field(min_length=2, max_length=100)
    email: str = Field(max_length=150)
    no_hp: str = Field(max_length=25)
    password: str = Field(min_length=8, max_length=128)


class LoginIn(BaseModel):
    email: str = Field(max_length=150)
    password: str = Field(max_length=128)


def normalize_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("62"):
        digits = "0" + digits[2:]
    if not re.fullmatch(r"08\d{7,12}", digits):
        raise AppError("Nomor HP harus nomor seluler Indonesia, mis. 081234567890.")
    return digits


def _start_session(response: Response, user_id: int):
    response.set_cookie(
        COOKIE_NAME, create_token(user_id), max_age=settings.token_hours * 3600,
        httponly=True, samesite="strict", secure=settings.cookie_secure, path="/",
    )


@router.post("/register", status_code=201)
def register(body: RegisterIn, response: Response, db=Depends(get_db)):
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise AppError("Format email tidak valid.")
    phone = normalize_phone(body.no_hp)
    if db.one("SELECT id FROM users WHERE email=%s OR no_hp=%s", (email, phone)):
        raise AppError("Email atau nomor HP sudah terdaftar.", 409)
    user_id = db.execute(
        "INSERT INTO users (nama, email, no_hp, password_hash, role, created_at) "
        "VALUES (%s,%s,%s,%s,'warga',%s)",
        (body.nama.strip(), email, phone, hash_password(body.password), utcnow()),
    )
    db.commit()
    _start_session(response, user_id)
    return {"id": user_id, "nama": body.nama.strip(), "role": "warga"}


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db=Depends(get_db)):
    email = body.email.strip().lower()
    key = (request.client.host if request.client else "?", email)
    now = time.time()
    recent = [t for t in _failures.get(key, []) if now - t < FAIL_WINDOW]
    if len(recent) >= MAX_FAILS:
        raise AppError("Terlalu banyak percobaan login. Coba lagi dalam 15 menit.", 429)
    user = db.one(
        "SELECT id, nama, role, password_hash FROM users WHERE email=%s AND is_active=1", (email,))
    if not user or not verify_password(body.password, user["password_hash"]):
        _failures[key] = recent + [now]
        raise AppError("Email atau kata sandi salah.", 401)
    _failures.pop(key, None)
    _start_session(response, user["id"])
    return {"id": user["id"], "nama": user["nama"], "role": user["role"]}


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
def me(user=Depends(current_user)):
    return user
