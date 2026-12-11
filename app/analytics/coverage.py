"""Coverage analysis tempat sampah/TPS + rekomendasi lokasi baru.

Rekomendasi memakai heuristik greedy untuk Maximal Covering Location Problem: berulang kali pilih
titik laporan yang menutupi bobot keparahan terbesar yang belum terlayani. Jarak = garis lurus.
"""
import numpy as np
from scipy.spatial import cKDTree

from .common import Grid, PointSet


def covered_mask(xy: np.ndarray, facility_xy: np.ndarray, radius: np.ndarray) -> np.ndarray:
    covered = np.zeros(len(xy), dtype=bool)
    for f, r in zip(facility_xy, radius):
        covered |= np.linalg.norm(xy - f, axis=1) <= r
    return covered


def coverage_analysis(points: PointSet, facilities: list, boundary, new_radius_m: float = 250,
                      k: int = 5, min_reports: int = 2, cell_m: float = 100) -> dict:
    grid = Grid(boundary, cell_m)
    proj = grid.proj
    fxy = proj.to_xy([f["latitude"] for f in facilities], [f["longitude"] for f in facilities])
    radius = np.array([f["service_radius_m"] for f in facilities], dtype=float)
    area = grid.centers[grid.inside]
    area_cov = covered_mask(area, fxy, radius)
    result = {
        "facilities": len(facilities), "total": len(points), "new_radius_m": new_radius_m,
        "area_coverage_pct": float(100 * area_cov.mean()) if len(area) else 0.0,
        "report_coverage_pct": None, "severity_coverage_pct": None,
        "uncovered": [], "recommendations": [], "projected_severity_coverage_pct": None,
    }
    if not len(points):
        return result
    xy = proj.to_xy(points.lat, points.lng)
    w = points.weights("severity")
    covered = covered_mask(xy, fxy, radius)
    nearest = cKDTree(fxy).query(xy)[0] if len(facilities) else np.full(len(points), np.nan)
    result["report_coverage_pct"] = float(100 * covered.mean())
    result["severity_coverage_pct"] = float(100 * w[covered].sum() / w.sum())
    result["uncovered"] = [
        {"id": int(points.ids[i]), "lat": float(points.lat[i]), "lng": float(points.lng[i]),
         "severity": int(points.severity[i]),
         "nearest_m": None if np.isnan(nearest[i]) else float(nearest[i])}
        for i in np.flatnonzero(~covered)
    ]

    remaining = ~covered
    neighbors = cKDTree(xy).query_ball_point(xy, r=new_radius_m)
    served = float(w[covered].sum())
    for rank in range(1, k + 1):
        candidates = np.flatnonzero(remaining)
        if not len(candidates):
            break
        best, best_key = None, (0.0, 0.0)
        for i in candidates:
            hit = [j for j in neighbors[i] if remaining[j]]
            if len(hit) < min_reports:
                continue
            gain = float(w[hit].sum())
            # seri: pilih titik yang paling "di tengah" kelompoknya
            spread = float(np.linalg.norm(xy[hit] - xy[i], axis=1).mean())
            if (gain, -spread) > (best_key[0], -best_key[1]) or best is None:
                best, best_key = (i, hit), (gain, spread)
        if best is None:
            break
        i, hit = best
        remaining[hit] = False
        served += best_key[0]
        result["recommendations"].append({
            "rank": rank, "lat": float(points.lat[i]), "lng": float(points.lng[i]),
            "new_reports": len(hit), "new_severity": best_key[0],
            "nearest_existing_m": None if np.isnan(nearest[i]) else float(nearest[i]),
            "cumulative_severity_pct": float(100 * served / w.sum()),
        })
    result["projected_severity_coverage_pct"] = float(100 * served / w.sum())
    return result
