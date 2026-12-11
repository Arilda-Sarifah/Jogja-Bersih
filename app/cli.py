"""Perintah administrasi:

  python -m app.cli init-db
  python -m app.cli create-petugas --nama "Budi" --email budi@dlh.example --no-hp 081200000000
  python -m app.cli seed-demo          (data SINTETIS untuk demonstrasi)
  python -m app.cli clear-demo
"""
import argparse
import getpass
import re

from .config import BASE_DIR, settings
from .db import Database, connect
from .security import hash_password
from .seed import clear_demo, seed_demo
from .timeutil import utcnow


def init_db():
    if not re.fullmatch(r"[A-Za-z0-9_]+", settings.db_name):
        raise SystemExit("DB_NAME hanya boleh huruf, angka, dan garis bawah.")
    try:
        conn = connect(with_database=False)
        with conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{settings.db_name}` CHARACTER SET utf8mb4")
        conn.close()
    except Exception as exc:  # user tanpa hak CREATE DATABASE: database dianggap sudah ada
        print(f"Info: database tidak dibuat otomatis ({exc}).")
    db = Database(connect())
    schema = (BASE_DIR / "sql" / "schema.sql").read_text("utf-8")
    lines = [line for line in schema.splitlines() if not line.lstrip().startswith("--")]
    for statement in "\n".join(lines).split(";\n"):
        if statement.strip():
            db.execute(statement)
    db.commit()
    db.close()
    print(f"Database '{settings.db_name}' siap.")


def create_officer(args):
    from .routers.auth import EMAIL_RE, normalize_phone

    email = args.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise SystemExit("Format email tidak valid.")
    password = getpass.getpass("Kata sandi petugas (min. 8 karakter): ")
    if len(password) < 8 or password != getpass.getpass("Ulangi kata sandi: "):
        raise SystemExit("Kata sandi terlalu pendek atau tidak sama.")
    db = Database(connect())
    db.execute(
        "INSERT INTO users (nama, email, no_hp, password_hash, role, created_at) "
        "VALUES (%s,%s,%s,%s,'petugas',%s)",
        (args.nama, email, normalize_phone(args.no_hp), hash_password(password), utcnow()))
    db.commit()
    db.close()
    print(f"Akun petugas {email} dibuat.")


def main():
    parser = argparse.ArgumentParser(description="Administrasi Jogja Bersih")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init-db")
    officer = sub.add_parser("create-petugas")
    officer.add_argument("--nama", required=True)
    officer.add_argument("--email", required=True)
    officer.add_argument("--no-hp", required=True)
    seed = sub.add_parser("seed-demo")
    seed.add_argument("--jumlah", type=int, default=450)
    sub.add_parser("clear-demo")
    args = parser.parse_args()

    if args.command == "init-db":
        init_db()
    elif args.command == "create-petugas":
        create_officer(args)
    else:
        db = Database(connect())
        try:
            if args.command == "seed-demo":
                print(seed_demo(db, args.jumlah))
            else:
                print(clear_demo(db))
        finally:
            db.close()


if __name__ == "__main__":
    main()
