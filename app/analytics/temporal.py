"""Tren temporal: deret harian/mingguan/bulanan, pola jam & hari, uji Mann-Kendall + Sen's slope."""
from datetime import timedelta

import numpy as np
from scipy.special import erfc

from .common import PointSet

DAYS = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"]


def mann_kendall(series) -> dict:
    x = np.asarray(series, dtype=float)
    n = len(x)
    if n < 4:
        return {"n": n, "trend": "data belum cukup", "p_value": None, "tau": None, "sen_slope": None}
    i, j = np.triu_indices(n, 1)
    diff = x[j] - x[i]
    s = float(np.sign(diff).sum())
    ties = np.unique(x, return_counts=True)[1]
    var = (n * (n - 1) * (2 * n + 5) - (ties * (ties - 1) * (2 * ties + 5)).sum()) / 18
    z = 0.0 if var <= 0 or s == 0 else (s - np.sign(s)) / np.sqrt(var)
    p = float(erfc(abs(z) / np.sqrt(2)))
    trend = "tidak signifikan" if p >= 0.05 else ("meningkat" if z > 0 else "menurun")
    return {"n": n, "trend": trend, "p_value": p, "tau": s / (n * (n - 1) / 2),
            "sen_slope": float(np.median(diff / (j - i)))}


def temporal_trend(points: PointSet, date_from=None, date_to=None) -> dict:
    result = {"total": len(points), "daily": [], "weekly": [], "monthly": [], "by_hour": [0] * 24,
              "by_weekday": [0] * 7, "by_severity": [0] * 4, "weekday_labels": DAYS,
              "trend": mann_kendall([]), "last_30": 0, "prev_30": 0}
    if not len(points):
        return result
    dates = [t.date() for t in points.times]
    start = date_from or min(dates)
    end = date_to or max(dates)
    n = (end - start).days + 1
    count = np.zeros(n)
    sev = np.zeros(n)
    for d, s, t in zip(dates, points.severity, points.times):
        k = (d - start).days
        if 0 <= k < n:
            count[k] += 1
            sev[k] += s
        result["by_hour"][t.hour] += 1
        result["by_weekday"][d.weekday()] += 1
        result["by_severity"][s - 1] += 1
    for k in range(n):
        window = count[max(0, k - 6):k + 1]
        result["daily"].append({"date": (start + timedelta(days=k)).isoformat(), "count": int(count[k]),
                                "ma7": float(window.mean())})
    # minggu penuh 7 hari dihitung mundur dari tanggal akhir (sisa hari di awal dibuang)
    for s in range(n % 7, n, 7):
        result["weekly"].append({"start": (start + timedelta(days=s)).isoformat(),
                                 "count": int(count[s:s + 7].sum()), "severity": int(sev[s:s + 7].sum())})
    months: dict = {}
    for k in range(n):
        key = (start + timedelta(days=k)).strftime("%Y-%m")
        m = months.setdefault(key, {"month": key, "count": 0, "severity": 0})
        m["count"] += int(count[k])
        m["severity"] += int(sev[k])
    result["monthly"] = list(months.values())
    result["trend"] = mann_kendall([w["count"] for w in result["weekly"]])
    result["last_30"] = int(count[-30:].sum())
    result["prev_30"] = int(count[-60:-30].sum()) if n > 30 else 0
    result["prev_30_complete"] = n >= 60
    return result
