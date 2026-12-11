from dataclasses import dataclass

import numpy as np

from ..geo import Boundary
from ..timeutil import to_wib, wib_date_start_utc

ANALYSIS_STATUSES = ("terverifikasi", "selesai")


@dataclass
class PointSet:
    ids: np.ndarray
    lat: np.ndarray
    lng: np.ndarray
    severity: np.ndarray      # 1..4
    is_open: np.ndarray       # True jika belum ditangani
    times: list               # datetime WIB

    def __len__(self):
        return len(self.ids)

    def weights(self, mode: str = "severity") -> np.ndarray:
        return self.severity.astype(float) if mode == "severity" else np.ones(len(self))

    @classmethod
    def from_rows(cls, rows):
        return cls(
            ids=np.array([r["id"] for r in rows], dtype=int),
            lat=np.array([r["latitude"] for r in rows], dtype=float),
            lng=np.array([r["longitude"] for r in rows], dtype=float),
            severity=np.array([r["severity"] for r in rows], dtype=int),
            is_open=np.array([r["status"] == "terverifikasi" for r in rows], dtype=bool),
            times=[to_wib(r["created_at"]) for r in rows],
        )


def load_points(db, date_from=None, date_to=None, min_severity: int = 1, open_only: bool = False) -> PointSet:
    """Hanya laporan yang sudah diverifikasi petugas (termasuk yang sudah selesai ditangani)."""
    statuses = ("terverifikasi",) if open_only else ANALYSIS_STATUSES
    marks = ",".join(["%s"] * len(statuses))
    sql = (
        "SELECT id, latitude, longitude, severity, status, created_at FROM reports "
        f"WHERE status IN ({marks}) AND severity IS NOT NULL AND severity >= %s"
    )
    params = [*statuses, min_severity]
    if date_from:
        sql += " AND created_at >= %s"
        params.append(wib_date_start_utc(date_from))
    if date_to:
        from datetime import timedelta

        sql += " AND created_at < %s"
        params.append(wib_date_start_utc(date_to + timedelta(days=1)))
    sql += " ORDER BY created_at, id"
    return PointSet.from_rows(db.query(sql, params))


class Grid:
    """Grid persegi beraturan (meter) yang menutupi wilayah studi."""

    def __init__(self, boundary: Boundary, cell_m: float):
        self.cell = float(cell_m)
        self.proj = boundary.projection
        sw, ne = self.proj.to_xy([boundary.south, boundary.north], [boundary.west, boundary.east])
        self.x0, self.y0 = sw
        self.nx = int(np.ceil((ne[0] - sw[0]) / self.cell))
        self.ny = int(np.ceil((ne[1] - sw[1]) / self.cell))
        xs = self.x0 + (np.arange(self.nx) + 0.5) * self.cell
        ys = self.y0 + (np.arange(self.ny) + 0.5) * self.cell
        gx, gy = np.meshgrid(xs, ys)  # baris = selatan -> utara
        self.centers = np.column_stack([gx.ravel(), gy.ravel()])
        if boundary.polygons is None:
            self.inside = np.ones(len(self.centers), dtype=bool)
        else:
            lat, lng = self.proj.to_latlng(self.centers[:, 0], self.centers[:, 1])
            self.inside = np.array([boundary.contains(a, b) for a, b in zip(lat, lng)])

    def cell_index(self, xy: np.ndarray) -> np.ndarray:
        ix = np.clip(((xy[:, 0] - self.x0) // self.cell).astype(int), 0, self.nx - 1)
        iy = np.clip(((xy[:, 1] - self.y0) // self.cell).astype(int), 0, self.ny - 1)
        return iy * self.nx + ix

    def totals(self, xy: np.ndarray, weights: np.ndarray) -> np.ndarray:
        return np.bincount(self.cell_index(xy), weights=weights, minlength=self.nx * self.ny)

    def bounds_latlng(self):
        lat, lng = self.proj.to_latlng(
            [self.x0, self.x0 + self.nx * self.cell], [self.y0, self.y0 + self.ny * self.cell]
        )
        return [[float(lat[0]), float(lng[0])], [float(lat[1]), float(lng[1])]]

    def cell_bounds(self, index: int):
        cx, cy = self.centers[index]
        h = self.cell / 2
        lat, lng = self.proj.to_latlng([cx - h, cx + h], [cy - h, cy + h])
        return [[float(lat[0]), float(lng[0])], [float(lat[1]), float(lng[1])]]

    def center_latlng(self, index: int):
        lat, lng = self.proj.to_latlng(*self.centers[index])
        return float(lat), float(lng)
