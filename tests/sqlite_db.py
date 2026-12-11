"""Pengganti MySQL berbasis SQLite KHUSUS PENGUJIAN, dibangun dari sql/schema.sql.

Tidak menguji perilaku khas MySQL seperti penguncian baris (FOR UPDATE).
"""
import re
import sqlite3
from datetime import date, datetime
from pathlib import Path

sqlite3.register_adapter(datetime, lambda v: v.isoformat(" ", "seconds"))
sqlite3.register_adapter(date, lambda v: v.isoformat())
sqlite3.register_converter("DATETIME", lambda b: datetime.fromisoformat(b.decode()))

SCHEMA = Path(__file__).resolve().parent.parent / "sql" / "schema.sql"


def _to_sqlite(schema: str) -> str:
    schema = re.sub(r"--[^\n]*", "", schema)
    schema = re.sub(r"INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT", schema)
    schema = re.sub(r"ENUM\([^)]*\)", "TEXT", schema)
    schema = re.sub(r"COMMENT '[^']*'", "", schema)
    schema = re.sub(r"\) ENGINE=[^;]*;", ");", schema)
    schema = re.sub(r"UNIQUE KEY \w+ (\([^)]*\))", r"UNIQUE \1", schema)
    schema = re.sub(r"\n\s*KEY \w+ \([^)]*\),?", "", schema)
    return re.sub(r",(\s*\);)", r"\1", schema)


class SqliteDatabase:
    def __init__(self, path=":memory:"):
        self.conn = sqlite3.connect(path, detect_types=sqlite3.PARSE_DECLTYPES, check_same_thread=False,
                                    timeout=20)
        self.conn.row_factory = lambda cur, row: {c[0]: v for c, v in zip(cur.description, row)}

    def create_schema(self):
        self.conn.executescript(_to_sqlite(SCHEMA.read_text("utf-8")))

    def _run(self, sql, params):
        return self.conn.execute(sql.replace(" FOR UPDATE", "").replace("%s", "?"), tuple(params))

    def query(self, sql, params=()):
        return self._run(sql, params).fetchall()

    def one(self, sql, params=()):
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def execute(self, sql, params=()):
        return self._run(sql, params).lastrowid

    def commit(self):
        self.conn.commit()

    def rollback(self):
        self.conn.rollback()

    def close(self):
        self.conn.close()
