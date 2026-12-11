"""Penentuan prioritas penanganan: skor komposit transparan per lokasi (0-100).

Unit prioritas = klaster DBSCAN yang masih punya laporan terbuka, ditambah laporan "Kritis"
terbuka yang berdiri sendiri. Bobot faktor dapat diubah pada WEIGHTS.
"""
import numpy as np

from .clustering import dbscan_clusters
from .common import PointSet
from .coverage import covered_mask

WEIGHTS = {
    "kepadatan": 0.35,     # total keparahan laporan terbuka, relatif terhadap lokasi tertinggi
    "keparahan": 0.30,     # rata-rata keparahan (1 -> 0, 4 -> 1)
    "kebaruan": 0.20,      # peluruhan eksponensial umur laporan (30 hari)
    "kesenjangan": 0.15,   # proporsi laporan di luar jangkauan tempat sampah
}


def category(score: float) -> str:
    if score >= 70:
        return "Mendesak"
    if score >= 50:
        return "Tinggi"
    if score >= 30:
        return "Sedang"
    return "Rendah"


def recommend(f: dict, mean_sev: float, max_sev: int) -> list:
    actions = []
    if max_sev >= 4 or mean_sev >= 3:
        actions.append("angkut")
    if f["kesenjangan"] >= 0.5:
        actions.append("tambah_tempat_sampah")
    if f["kebaruan"] >= 0.7 and f["kesenjangan"] < 0.5:  # laporan baru berulang di dekat fasilitas
        actions.append("patroli")
    if not actions:
        actions.append("edukasi" if mean_sev < 2 else "angkut")
    return actions


def priority_ranking(points: PointSet, facilities: list, boundary, now,
                     eps_m: float = 120, min_samples: int = 5) -> dict:
    result = {"weights": WEIGHTS, "items": []}
    if not len(points):
        return result
    proj = boundary.projection
    xy = proj.to_xy(points.lat, points.lng)
    fxy = proj.to_xy([f["latitude"] for f in facilities], [f["longitude"] for f in facilities])
    covered = covered_mask(xy, fxy, np.array([f["service_radius_m"] for f in facilities], dtype=float))

    clusters = dbscan_clusters(points, boundary, eps_m, min_samples)
    groups = [(c["members"], c["lat"], c["lng"], c["radius_m"], "klaster") for c in clusters["clusters"]]
    labels = clusters["labels"]
    for i in range(len(points)):
        if labels[i] == -1 and points.is_open[i] and points.severity[i] == 4:
            groups.append(([i], float(points.lat[i]), float(points.lng[i]), 0.0, "titik kritis"))

    candidates = []
    for members, lat, lng, radius, kind in groups:
        opened = [i for i in members if points.is_open[i]]
        if opened:
            candidates.append((members, opened, lat, lng, radius, kind))
    if not candidates:
        return result
    max_load = max(points.severity[o].sum() for _, o, *_ in candidates)

    for members, opened, lat, lng, radius, kind in candidates:
        sev = points.severity[opened]
        ages = np.array([max(0.0, (now - points.times[i]).total_seconds() / 86400) for i in opened])
        factors = {
            "kepadatan": float(sev.sum() / max_load),
            "keparahan": float((sev.mean() - 1) / 3),
            "kebaruan": float(np.exp(-ages / 30).mean()),
            "kesenjangan": float((~covered[opened]).mean()),
        }
        score = 100 * sum(WEIGHTS[k] * v for k, v in factors.items())
        result["items"].append({
            "kind": kind, "lat": lat, "lng": lng, "radius_m": radius, "score": round(score, 1),
            "category": category(score), "total_reports": len(members), "open_reports": len(opened),
            "mean_severity": float(sev.mean()), "max_severity": int(sev.max()),
            "oldest_open_days": int(ages.max()), "factors": factors,
            "actions": recommend(factors, float(sev.mean()), int(sev.max())),
            "report_ids": [int(points.ids[i]) for i in opened],
        })
    result["items"].sort(key=lambda x: -x["score"])
    for rank, item in enumerate(result["items"], 1):
        item["rank"] = rank
    return result
