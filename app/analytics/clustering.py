"""Clustering DBSCAN pada koordinat meter: menemukan kelompok titik sampah berdekatan."""
import numpy as np
from scipy.spatial import ConvexHull, QhullError
from sklearn.cluster import DBSCAN

from .common import PointSet


def dbscan_clusters(points: PointSet, boundary, eps_m: float = 120, min_samples: int = 5) -> dict:
    result = {"total": len(points), "eps_m": eps_m, "min_samples": min_samples,
              "clusters": [], "noise": 0, "labels": []}
    if not len(points):
        return result
    proj = boundary.projection
    xy = proj.to_xy(points.lat, points.lng)
    labels = DBSCAN(eps=eps_m, min_samples=min_samples).fit(xy).labels_
    result["noise"] = int((labels == -1).sum())

    clusters = []
    for label in sorted(set(labels) - {-1}):
        members = np.flatnonzero(labels == label)
        pts = xy[members]
        center = pts.mean(axis=0)
        lat, lng = proj.to_latlng(*center)
        hull = []
        if len(np.unique(pts, axis=0)) >= 3:
            try:
                for v in ConvexHull(pts).vertices:
                    a, b = proj.to_latlng(*pts[v])
                    hull.append([float(a), float(b)])
            except QhullError:  # semua titik segaris
                pass
        sev = points.severity[members]
        times = [points.times[i] for i in members]
        clusters.append({
            "label": int(label),
            "count": int(len(members)),
            "open_count": int(points.is_open[members].sum()),
            "total_severity": int(sev.sum()),
            "mean_severity": float(sev.mean()),
            "max_severity": int(sev.max()),
            "lat": float(lat),
            "lng": float(lng),
            "radius_m": float(np.linalg.norm(pts - center, axis=1).max()),
            "hull": hull,
            "first_report": min(times).date().isoformat(),
            "last_report": max(times).date().isoformat(),
            "members": [int(i) for i in members],
        })
    clusters.sort(key=lambda c: (-c["total_severity"], c["label"]))
    for rank, c in enumerate(clusters, 1):
        c["rank"] = rank
    result["clusters"] = clusters
    result["labels"] = [int(x) for x in labels]
    return result
