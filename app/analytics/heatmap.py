"""Heatmap kepadatan: titik berbobot untuk Leaflet.heat + peringkat sel terpadat."""
import numpy as np

from .common import Grid, PointSet


def density_heatmap(points: PointSet, boundary, weight: str = "severity", cell_m: float = 100, top: int = 10) -> dict:
    w = points.weights(weight)
    result = {
        "total": len(points),
        "weight": weight,
        "cell_m": cell_m,
        "points": [[float(a), float(b), float(c)] for a, b, c in zip(points.lat, points.lng, w)],
        "top_cells": [],
    }
    if not len(points):
        return result
    grid = Grid(boundary, cell_m)
    xy = grid.proj.to_xy(points.lat, points.lng)
    totals = grid.totals(xy, w)
    counts = grid.totals(xy, np.ones(len(points)))
    for idx in np.argsort(-totals, kind="stable")[:top]:
        if totals[idx] <= 0:
            break
        lat, lng = grid.center_latlng(idx)
        result["top_cells"].append({
            "lat": lat, "lng": lng, "bounds": grid.cell_bounds(idx),
            "count": int(counts[idx]), "weight": float(totals[idx]),
        })
    return result
