#!/usr/bin/env python3
"""Job 3 - Climate trend analysis (reducer).
Per station: annual means (years with >= 80% daily coverage), anomalies against the 1991-2020 mean,
ordinary-least-squares trend in degC/decade with R^2, and seasonal trends."""
import os
import sys

sys.path.insert(0, os.getcwd())  # Hadoop ships -files as symlinks into the task working directory
import es_mr  # noqa: E402

MIN_DAYS_YEAR = 292   # 80% of 365
MIN_DAYS_SEASON = 72  # 80% of ~90


def ols(points):
    n = len(points)
    if n < 10:
        return None
    mx = sum(x for x, _ in points) / n
    my = sum(y for _, y in points) / n
    sxx = sum((x - mx) ** 2 for x, _ in points)
    if sxx == 0:
        return None
    sxy = sum((x - mx) * (y - my) for x, y in points)
    slope = sxy / sxx
    intercept = my - slope * mx
    ss_tot = sum((y - my) ** 2 for _, y in points)
    ss_res = sum((y - (intercept + slope * x)) ** 2 for x, y in points)
    r2 = 1 - ss_res / ss_tot if ss_tot else 0.0
    return slope, intercept, r2


for sid, values in es_mr.grouped():
    years, seasons = {}, {}
    region, lat = "unknown", ""
    for v in values:
        p = v.split("|")
        if p[0] == "Y":
            a = years.setdefault(int(p[1]), [0.0, 0]); a[0] += float(p[2]); a[1] += int(p[3])
            region, lat = p[4], p[5]
        else:
            a = seasons.setdefault((int(p[1]), p[2]), [0.0, 0]); a[0] += float(p[3]); a[1] += int(p[4])
            region, lat = p[5], p[6]
    annual = {y: s / n for y, (s, n) in years.items() if n >= MIN_DAYS_YEAR}
    excluded = sorted(y for y, (_, n) in years.items() if n < MIN_DAYS_YEAR)
    base = [t for y, t in annual.items() if 1991 <= y <= 2020]
    baseline = sum(base) / len(base) if len(base) >= 20 else None
    for y in sorted(annual):
        es_mr.output("annual", "%s|%d" % (sid, y), {
            "station_id": sid, "year": y, "mean_c": round(annual[y], 3), "days": years[y][1], "region": region,
            "anomaly_c": round(annual[y] - baseline, 3) if baseline is not None else None})
    fit = ols(sorted(annual.items()))
    first = [annual[y] for y in sorted(annual)[:10]]
    last = [annual[y] for y in sorted(annual)[-10:]]
    es_mr.output("trend", sid, {
        "station_id": sid, "region": region, "latitude": lat, "years_used": len(annual),
        "years_excluded_low_coverage": excluded,
        "first_year": min(annual) if annual else None, "last_year": max(annual) if annual else None,
        "slope_c_per_decade": round(fit[0] * 10, 4) if fit else None, "r2": round(fit[2], 4) if fit else None,
        "baseline_1991_2020_c": round(baseline, 3) if baseline is not None else None,
        "first_decade_mean_c": round(sum(first) / len(first), 3) if first else None,
        "last_decade_mean_c": round(sum(last) / len(last), 3) if last else None})
    for s in ("DJF", "MAM", "JJA", "SON"):
        pts = sorted((y, v[0] / v[1]) for (y, ss), v in seasons.items() if ss == s and v[1] >= MIN_DAYS_SEASON)
        fit = ols(pts)
        es_mr.output("seasonal_trend", "%s|%s" % (sid, s), {
            "station_id": sid, "season": s, "seasons_used": len(pts),
            "mean_c": round(sum(t for _, t in pts) / len(pts), 3) if pts else None,
            "slope_c_per_decade": round(fit[0] * 10, 4) if fit else None, "r2": round(fit[2], 4) if fit else None})
