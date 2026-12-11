"""Data tempat sampah/TPS dan pencatatan keputusan petugas."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from ..db import get_db
from ..errors import AppError
from ..geo import get_boundary
from ..security import require_officer
from ..timeutil import iso_wib, utcnow

router = APIRouter(prefix="/api", tags=["pengelolaan"])

FACILITY_TYPES = "^(tps|tps3r|kontainer|tong)$"
ACTIONS = "^(tambah_tempat_sampah|angkut|patroli|edukasi|lainnya)$"
DECISION_STATUS = "^(rencana|berjalan|selesai|batal)$"


class FacilityIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    type: str = Field(pattern=FACILITY_TYPES)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    service_radius_m: int = Field(ge=25, le=5000)


class DecisionIn(BaseModel):
    title: str = Field(min_length=3, max_length=150)
    action_type: str = Field(pattern=ACTIONS)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    priority_score: Optional[float] = Field(default=None, ge=0, le=100)
    note: str = Field(default="", max_length=1000)
    due_date: Optional[date] = None


class DecisionUpdate(BaseModel):
    status: str = Field(pattern=DECISION_STATUS)


def _check_area(lat, lng):
    if not get_boundary().contains(lat, lng):
        raise AppError("Titik berada di luar wilayah layanan.")


@router.get("/facilities")
def list_facilities(officer=Depends(require_officer), db=Depends(get_db)):
    return db.query(
        "SELECT id, name, type, latitude, longitude, service_radius_m, is_demo FROM facilities "
        "WHERE is_active=1 ORDER BY name")


@router.post("/facilities", status_code=201)
def add_facility(body: FacilityIn, officer=Depends(require_officer), db=Depends(get_db)):
    _check_area(body.latitude, body.longitude)
    new_id = db.execute(
        "INSERT INTO facilities (name, type, latitude, longitude, service_radius_m, created_at) "
        "VALUES (%s,%s,%s,%s,%s,%s)",
        (body.name.strip(), body.type, body.latitude, body.longitude, body.service_radius_m, utcnow()))
    db.commit()
    return {"id": new_id}


@router.delete("/facilities/{facility_id}")
def deactivate_facility(facility_id: int, officer=Depends(require_officer), db=Depends(get_db)):
    if not db.one("SELECT id FROM facilities WHERE id=%s AND is_active=1", (facility_id,)):
        raise AppError("Fasilitas tidak ditemukan.", 404)
    db.execute("UPDATE facilities SET is_active=0 WHERE id=%s", (facility_id,))
    db.commit()
    return {"ok": True}


@router.get("/decisions")
def list_decisions(officer=Depends(require_officer), db=Depends(get_db)):
    rows = db.query(
        "SELECT d.id, d.title, d.action_type, d.latitude, d.longitude, d.priority_score, d.note, d.status, "
        "d.due_date, d.created_at, d.updated_at, u.nama AS petugas FROM decisions d "
        "JOIN users u ON u.id=d.created_by ORDER BY d.created_at DESC, d.id DESC")
    for r in rows:
        r["created_at"], r["updated_at"] = iso_wib(r["created_at"]), iso_wib(r["updated_at"])
        r["due_date"] = str(r["due_date"]) if r["due_date"] else None
    return rows


@router.post("/decisions", status_code=201)
def add_decision(body: DecisionIn, officer=Depends(require_officer), db=Depends(get_db)):
    _check_area(body.latitude, body.longitude)
    now = utcnow()
    new_id = db.execute(
        "INSERT INTO decisions (title, action_type, latitude, longitude, priority_score, note, status, "
        "due_date, created_by, created_at, updated_at) VALUES (%s,%s,%s,%s,%s,%s,'rencana',%s,%s,%s,%s)",
        (body.title.strip(), body.action_type, body.latitude, body.longitude, body.priority_score,
         body.note.strip(), body.due_date, officer["id"], now, now))
    db.commit()
    return {"id": new_id}


@router.patch("/decisions/{decision_id}")
def update_decision(decision_id: int, body: DecisionUpdate, officer=Depends(require_officer),
                    db=Depends(get_db)):
    if not db.one("SELECT id FROM decisions WHERE id=%s", (decision_id,)):
        raise AppError("Keputusan tidak ditemukan.", 404)
    db.execute("UPDATE decisions SET status=%s, updated_at=%s WHERE id=%s",
               (body.status, utcnow(), decision_id))
    db.commit()
    return {"ok": True}
