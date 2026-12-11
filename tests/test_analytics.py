"""Uji algoritma pada data buatan dengan jawaban yang sudah diketahui."""
import json
from datetime import datetime, timedelta

import numpy as np
import pytest

from app.analytics.clustering import dbscan_clusters
from app.analytics.common import PointSet
from app.analytics.coverage import coverage_analysis
from app.analytics.heatmap import density_heatmap
from app.analytics.priority import priority_ranking
from app.analytics.temporal import mann_kendall, temporal_trend
from app.geo import Boundary, haversine_m

BOUNDARY = Boundary(-7.845, 110.340, -7.763, 110.415)
PROJ = BOUNDARY.projection
NOW = datetime(2026, 6, 30, 12)


def make(xy, severity=3, days_ago=None, is_open=True):
    xy = np.asarray(xy, dtype=float)
    n = len(xy)
    lat, lng = PROJ.to_latlng(xy[:, 0], xy[:, 1])
    days_ago = np.zeros(n) if days_ago is None else np.asarray(days_ago)
    return PointSet(ids=np.arange(1, n + 1), lat=lat, lng=lng,
                    severity=np.broadcast_to(severity, n).astype(int),
                    is_open=np.broadcast_to(is_open, n).astype(bool),
                    times=[NOW - timedelta(days=float(d)) for d in days_ago])


@pytest.fixture
def scene():
    """80 titik padat di (1000, 1000) + 100 titik acak."""
    rng = np.random.default_rng(3)
    dense = rng.normal([1000, 1000], 60, (80, 2))
    noise = rng.uniform(-3500, 3500, (100, 2))
    return make(np.vstack([dense, noise]), days_ago=rng.uniform(0, 150, 180))


def near_dense(lat, lng, limit=300):
    t_lat, t_lng = PROJ.to_latlng(1000, 1000)
    return haversine_m(lat, lng, float(t_lat), float(t_lng)) < limit


def test_heatmap_finds_densest_cell(scene):
    result = density_heatmap(scene, BOUNDARY)
    assert result["total"] == 180 and near_dense(result["top_cells"][0]["lat"], result["top_cells"][0]["lng"])


def test_dbscan(scene):
    result = dbscan_clusters(scene, BOUNDARY, eps_m=100, min_samples=5)
    top = result["clusters"][0]
    assert top["count"] >= 70 and near_dense(top["lat"], top["lng"], 100)


def test_coverage_and_recommendation(scene):
    lat, lng = PROJ.to_latlng(-3000, -3000)
    facility = [{"latitude": float(lat), "longitude": float(lng), "service_radius_m": 200}]
    result = coverage_analysis(scene, facility, BOUNDARY, new_radius_m=250, k=3)
    first = result["recommendations"][0]
    assert near_dense(first["lat"], first["lng"], 200) and first["new_reports"] >= 70
    assert result["projected_severity_coverage_pct"] > result["severity_coverage_pct"]
    assert coverage_analysis(scene, [], BOUNDARY)["report_coverage_pct"] == 0


def test_mann_kendall():
    assert mann_kendall(range(1, 13))["trend"] == "meningkat"
    assert mann_kendall(range(12, 0, -1))["sen_slope"] == -1
    assert mann_kendall([5] * 10)["trend"] == "tidak signifikan"


def test_temporal_totals(scene):
    result = temporal_trend(scene)
    assert sum(d["count"] for d in result["daily"]) == 180
    assert sum(m["count"] for m in result["monthly"]) == 180
    assert sum(result["by_hour"]) == sum(result["by_weekday"]) == sum(result["by_severity"]) == 180


def test_priority(scene):
    items = priority_ranking(scene, [], BOUNDARY, NOW)["items"]
    assert near_dense(items[0]["lat"], items[0]["lng"], 100)
    assert 0 <= items[-1]["score"] <= items[0]["score"] <= 100
    closed = make(np.zeros((8, 2)), is_open=False)
    assert priority_ranking(closed, [], BOUNDARY, NOW)["items"] == []


@pytest.mark.parametrize("xy", [np.empty((0, 2)), np.zeros((1, 2)), np.zeros((12, 2))])
def test_edge_cases_are_json_safe(xy):
    points = make(xy) if len(xy) else PointSet.from_rows([])
    outputs = [
        density_heatmap(points, BOUNDARY), dbscan_clusters(points, BOUNDARY),
        coverage_analysis(points, [], BOUNDARY), temporal_trend(points), priority_ranking(points, [], BOUNDARY, NOW),
    ]
    json.dumps(outputs, allow_nan=False)


def test_polygon_boundary():
    square = {"type": "Polygon", "coordinates": [[[110.36, -7.81], [110.38, -7.81], [110.38, -7.79],
                                                  [110.36, -7.79], [110.36, -7.81]]]}
    boundary = Boundary.from_geojson(square)
    assert boundary.contains(-7.80, 110.37) and not boundary.contains(-7.80, 110.39)
    assert density_heatmap(make([[0, 0], [10, 10]]), boundary)["top_cells"]


def test_polygon_buffer_extends_by_distance():
    square = {"type": "Polygon", "coordinates": [[[110.36, -7.81], [110.38, -7.81], [110.38, -7.79],
                                                  [110.36, -7.79], [110.36, -7.81]]]}
    b = Boundary.from_geojson(square, buffer_m=5000)
    assert b.contains(-7.80, 110.38 + 4.8 / 110.3) and not b.contains(-7.80, 110.38 + 5.3 / 110.3)
    assert not b.contains(-7.79 + 5.2 / 111.2, 110.37)
    # sudut: jarak diagonal > 5 km harus ditolak walau masuk kotak batas
    assert not b.contains(-7.79 + 4.5 / 111.2, 110.38 + 4.5 / 110.3)
