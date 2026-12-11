"""Waktu disimpan sebagai UTC di database, dianalisis dan ditampilkan dalam WIB."""
from datetime import date, datetime, time, timedelta, timezone

WIB_OFFSET = timedelta(hours=7)  # Asia/Jakarta, tanpa daylight saving


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)


def to_wib(utc_naive: datetime) -> datetime:
    return utc_naive + WIB_OFFSET


def wib_today() -> date:
    return to_wib(utcnow()).date()


def wib_date_start_utc(d: date) -> datetime:
    return datetime.combine(d, time.min) - WIB_OFFSET


def iso_wib(utc_naive):
    if utc_naive is None:
        return None
    return to_wib(utc_naive).isoformat(timespec="seconds") + "+07:00"
