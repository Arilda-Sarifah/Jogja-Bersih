"""Utilitas geospasial: jarak, proyeksi lokal meter, dan batas wilayah studi."""
import json
import math
from functools import lru_cache

import numpy as np

from .config import settings

EARTH_RADIUS_M = 6_371_008.8


def haversine_m(lat1, lng1, lat2, lng2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(a))


class LocalProjection:
    """Proyeksi equirectangular lokal (meter). Galatnya dapat diabaikan untuk skala kota."""

    def __init__(self, lat0: float, lng0: float):
        self.lat0, self.lng0 = lat0, lng0
        self.ky = math.pi * EARTH_RADIUS_M / 180.0
        self.kx = self.ky * math.cos(math.radians(lat0))

    def to_xy(self, lat, lng) -> np.ndarray:
        lat = np.asarray(lat, dtype=float)
        lng = np.asarray(lng, dtype=float)
        return np.column_stack([(lng - self.lng0) * self.kx, (lat - self.lat0) * self.ky])

    def to_latlng(self, x, y):
        return self.lat0 + np.asarray(y) / self.ky, self.lng0 + np.asarray(x) / self.kx


def _in_ring(lat: float, lng: float, ring) -> bool:
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > lat) != (yj > lat) and lng < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def _dist_to_ring_m(lat: float, lng: float, ring) -> float:
    """Jarak terdekat (meter) titik ke garis tepi ring, pada proyeksi lokal di sekitar titik."""
    ky = math.pi * EARTH_RADIUS_M / 180.0
    kx = ky * math.cos(math.radians(lat))
    best = float("inf")
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        ax, ay, bx, by = (x1 - lng) * kx, (y1 - lat) * ky, (x2 - lng) * kx, (y2 - lat) * ky
        dx, dy = bx - ax, by - ay
        t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, -(ax * dx + ay * dy) / (dx * dx + dy * dy)))
        best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


class Boundary:
    def __init__(self, south, west, north, east, polygons=None, buffer_m: float = 0.0):
        """Kotak batas sudah termasuk perluasan; untuk poligon, buffer_m = jarak toleransi dari tepi."""
        self.south, self.west, self.north, self.east = south, west, north, east
        self.polygons = polygons  # list polygon; polygon = [ring_luar, lubang...]
        self.buffer_m = buffer_m

    @classmethod
    def from_geojson(cls, data: dict, buffer_m: float = 0.0):
        polygons = []

        def collect(obj):
            kind = obj.get("type")
            if kind == "FeatureCollection":
                for feature in obj["features"]:
                    collect(feature)
            elif kind == "Feature":
                collect(obj["geometry"])
            elif kind == "Polygon":
                polygons.append(obj["coordinates"])
            elif kind == "MultiPolygon":
                polygons.extend(obj["coordinates"])

        collect(data)
        if not polygons:
            raise ValueError("GeoJSON batas wilayah tidak berisi Polygon/MultiPolygon")
        lngs = [pt[0] for poly in polygons for pt in poly[0]]
        lats = [pt[1] for poly in polygons for pt in poly[0]]
        south, north, west, east = min(lats), max(lats), min(lngs), max(lngs)
        d_lat = buffer_m / (math.pi * EARTH_RADIUS_M / 180.0)
        d_lng = d_lat / math.cos(math.radians((south + north) / 2))
        return cls(south - d_lat, west - d_lng, north + d_lat, east + d_lng, polygons, buffer_m)

    def contains(self, lat: float, lng: float) -> bool:
        if not (self.south <= lat <= self.north and self.west <= lng <= self.east):
            return False
        if self.polygons is None:
            return True
        if any(_in_ring(lat, lng, poly[0]) and not any(_in_ring(lat, lng, h) for h in poly[1:])
               for poly in self.polygons):
            return True
        return self.buffer_m > 0 and any(_dist_to_ring_m(lat, lng, poly[0]) <= self.buffer_m
                                         for poly in self.polygons)

    @property
    def projection(self) -> LocalProjection:
        return LocalProjection((self.south + self.north) / 2, (self.west + self.east) / 2)

    def as_dict(self) -> dict:
        return {
            "bounds": [[self.south, self.west], [self.north, self.east]],
            "polygons": self.polygons,
            "approximate": self.polygons is None,
            "buffer_km": self.buffer_m / 1000,
        }


@lru_cache(maxsize=1)
def get_boundary() -> Boundary:
    buffer_m = settings.boundary_buffer_km * 1000
    if settings.boundary_file.exists():
        return Boundary.from_geojson(json.loads(settings.boundary_file.read_text("utf-8")), buffer_m)
    d_lat = buffer_m / (math.pi * EARTH_RADIUS_M / 180.0)
    d_lng = d_lat / math.cos(math.radians((settings.bbox_south + settings.bbox_north) / 2))
    return Boundary(settings.bbox_south - d_lat, settings.bbox_west - d_lng,
                    settings.bbox_north + d_lat, settings.bbox_east + d_lng, None, buffer_m)
