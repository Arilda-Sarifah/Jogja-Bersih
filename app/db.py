"""Akses MySQL (PyMySQL) dengan query berparameter."""
from .config import settings


class Database:
    def __init__(self, conn):
        self.conn = conn

    def query(self, sql: str, params=()) -> list[dict]:
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            return list(cur.fetchall())

    def one(self, sql: str, params=()):
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def execute(self, sql: str, params=()) -> int:
        """Jalankan INSERT/UPDATE/DELETE, kembalikan id baris baru (untuk INSERT)."""
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.lastrowid

    def commit(self):
        self.conn.commit()

    def rollback(self):
        self.conn.rollback()

    def close(self):
        self.conn.close()


def connect(with_database: bool = True):
    import pymysql
    from pymysql.cursors import DictCursor

    return pymysql.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_password,
        database=settings.db_name if with_database else None,
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=False,
    )


def get_db():
    """Dependency FastAPI: satu koneksi per request. Handler wajib commit() sendiri."""
    db = Database(connect())
    try:
        yield db
    finally:
        try:
            db.rollback()
        finally:
            db.close()
