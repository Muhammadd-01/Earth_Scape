"""Report generation (PDF, Excel, CSV, JSON, Parquet) from real analytical results."""
from __future__ import annotations

import asyncio
import io
import math
import json
import logging
from datetime import datetime
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from bson import ObjectId  # noqa: E402

from ..core.db import get_db, serialize, utcnow  # noqa: E402
from .mapreduce import latest_results  # noqa: E402
from .storage import get_storage  # noqa: E402

log = logging.getLogger("earthscape.reports")

class ReportUnavailable(ValueError):
    """The requested report cannot be built yet (missing job results, model, or data)."""


REPORT_TYPES = {
    "climate_trends": "Climate Trends",
    "temperature": "Temperature Analysis",
    "precipitation": "Precipitation Analysis",
    "anomalies": "Anomaly Detection",
    "predictions": "Machine Learning Predictions",
    "data_quality": "Data Quality",
    "ingestion": "Dataset Ingestion",
    "processing": "Processing Performance",
    "emissions": "Greenhouse Gas Emissions",
}
FORMATS = {"pdf": "application/pdf", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
           "csv": "text/csv", "json": "application/json", "parquet": "application/vnd.apache.parquet"}


def _in_range(df: pd.DataFrame, col: str, start: str | None, end: str | None) -> pd.DataFrame:
    if df.empty or col not in df:
        return df
    if start:
        df = df[df[col].astype(str) >= start]
    if end:
        df = df[df[col].astype(str) <= end]
    return df


async def build_report_data(rtype: str, params: dict) -> dict[str, Any]:
    """Returns {tables: {name: DataFrame}, summary: [(label, value)], methodology, limitations, sources, charts}."""
    db = get_db()
    start, end = params.get("start"), params.get("end")
    stations = params.get("station_ids") or []
    tables: dict[str, pd.DataFrame] = {}
    summary: list[tuple[str, Any]] = []
    sources: list[str] = []
    methodology = limitations = ""
    charts: list[dict] = []

    def job_src(job):
        return f"MapReduce job '{job['name']}' run {job['id']} (engine: {job['engine']}), output {job['output_location']}"

    if rtype in ("climate_trends", "temperature"):
        jt, rt = ("climate_trends", "trend") if rtype == "climate_trends" else ("temperature_analysis", "station_year")
        job, rows = await latest_results(jt, rt)
        if not job:
            raise ReportUnavailable(f"No successful '{jt}' job yet — run it from Big Data Processing first")
        sources.append(job_src(job))
        if rtype == "climate_trends":
            df = pd.DataFrame([r["values"] for r in rows])
            _, ann = await latest_results("climate_trends", "annual")
            annual = pd.DataFrame([r["values"] for r in ann])
            annual = _in_range(annual, "year", start[:4] if start else None, end[:4] if end else None)
            if stations:
                df, annual = df[df.station_id.isin(stations)], annual[annual.station_id.isin(stations)]
            tables = {"station_trends": df, "annual_means": annual}
            summary = [("Stations analysed", len(df)),
                       ("Mean trend (°C/decade)", round(df.slope_c_per_decade.mean(), 3) if len(df) else "n/a"),
                       ("Stations warming", int((df.slope_c_per_decade > 0).sum()) if len(df) else 0)]
            charts.append({"type": "line", "title": "Annual mean temperature anomaly by station (°C, vs 1991–2020)",
                           "df": annual.pivot_table(index="year", columns="station_id", values="anomaly_c") if len(annual) else None})
            methodology = ("Daily station temperatures were aggregated per year (years with <80% daily coverage excluded). "
                           "Trends are ordinary least-squares slopes of annual means; anomalies are relative to each "
                           "station's 1991–2020 mean.")
            limitations = ("Point-station trends include local effects (urbanisation, instrument changes) and are not "
                           "homogenised; R² indicates how much variance the linear trend explains.")
        else:
            df = pd.DataFrame([{"station_id": r["key"].split("|")[0], "year": int(r["key"].split("|")[1]), **r["values"]} for r in rows])
            df = _in_range(df, "year", start[:4] if start else None, end[:4] if end else None)
            if stations:
                df = df[df.station_id.isin(stations)]
            tables = {"station_year_temperature": df}
            summary = [("Station-years", len(df)), ("Mean of annual averages (°C)", round(df.avg_c.mean(), 2) if len(df) else "n/a"),
                       ("Highest recorded max (°C)", df.max_c.max() if len(df) else "n/a"),
                       ("Lowest recorded min (°C)", df.min_c.min() if len(df) else "n/a")]
            charts.append({"type": "line", "title": "Annual average temperature by station (°C)",
                           "df": df.pivot_table(index="year", columns="station_id", values="avg_c") if len(df) else None})
            methodology = "Hadoop MapReduce aggregation of daily TAVG/TMAX/TMIN (TAVG derived from (TMAX+TMIN)/2 when absent)."
            limitations = "Years with partial coverage are included in this table; compare counts before ranking years."
    elif rtype == "precipitation":
        job, rows = await latest_results("precipitation_analysis", "station_year")
        if not job:
            raise ReportUnavailable("No successful precipitation job yet")
        sources.append(job_src(job))
        df = pd.DataFrame([{"station_id": r["key"].split("|")[0], "year": int(r["key"].split("|")[1]), **r["values"]} for r in rows])
        df = _in_range(df, "year", start[:4] if start else None, end[:4] if end else None)
        if stations:
            df = df[df.station_id.isin(stations)]
        _, seas = await latest_results("precipitation_analysis", "station_season")
        seasonal = pd.DataFrame([{"station_id": r["key"].split("|")[0], "season": r["key"].split("|")[1], **r["values"]} for r in seas])
        tables = {"station_year_precipitation": df, "seasonal": seasonal}
        summary = [("Station-years", len(df)), ("Max daily rainfall (mm)", df.max_daily_mm.max() if len(df) else "n/a"),
                   ("Mean annual total (mm, years ≥300 days)", round(df[df.days >= 300].total_mm.mean(), 1) if len(df) else "n/a")]
        charts.append({"type": "bar", "title": "Mean annual precipitation by station (mm, years with ≥300 days)",
                       "df": df[df.days >= 300].groupby("station_id").total_mm.mean().to_frame() if len(df) else None})
        methodology = "Hadoop MapReduce totals of daily PRCP; wet day = ≥1 mm. Seasons are meteorological (DJF, MAM, JJA, SON)."
        limitations = "Missing days lower annual totals; filter by the 'days' column. Southern-hemisphere seasons are reversed."
    elif rtype == "anomalies":
        q: dict[str, Any] = {}
        if stations:
            q["station_id"] = {"$in": stations}
        if start or end:
            q["date"] = {}
            if start:
                q["date"]["$gte"] = datetime.fromisoformat(start)
            if end:
                q["date"]["$lte"] = datetime.fromisoformat(end)
        rows = await db.anomalies.find(q, {"_id": 0, "run_id": 0}).sort("date", -1).to_list(20000)
        df = pd.DataFrame(rows)
        if not df.empty:
            df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
        tables = {"anomalies": df}
        summary = [("Anomalies", len(df))] + ([(f"Severity {k}", v) for k, v in df.severity.value_counts().items()] if len(df) else [])
        if len(df):
            charts.append({"type": "bar", "title": "Anomalies by station and severity",
                           "df": df.pivot_table(index="station_id", columns="severity", values="metric", aggfunc="count").fillna(0)})
        sources.append("EarthScape anomaly detection runs (ml_models type 'anomaly')")
        methodology = ("Temperature z-scores against a ±7-day smoothed day-of-year climatology; rainfall above the station's "
                       "99.5th percentile of wet-day totals; Isolation Forest for unusual multivariate combinations.")
        limitations = "No labelled ground truth exists; detections are statistical flags requiring expert review."
    elif rtype == "predictions":
        model = None
        if params.get("model_id"):
            model = await db.ml_models.find_one({"_id": ObjectId(params["model_id"])})
        else:
            model = await db.ml_models.find_one({"model_type": "trend", "status": "active"}, sort=[("created_at", -1)])
        if not model:
            raise ReportUnavailable("No trained trend model available")
        pred = await db.predictions.find_one({"model_id": str(model["_id"])}, sort=[("created_at", -1)])
        fc = pd.DataFrame(pred["forecast"] if pred else [])
        hist = pd.DataFrame(pred["history"] if pred else [])
        cand = pd.DataFrame([{"model": k, **{f"recursive_{m}": v for m, v in val["recursive"].items()},
                              **{f"one_step_{m}": v for m, v in val["one_step"].items()}} for k, val in model["candidates"].items()])
        tables = {"forecast": fc, "history": hist, "model_comparison": cand}
        summary = [("Model", model["name"]), ("Version", model["version"]), ("Selected algorithm", model["algorithm"]),
                   ("Hold-out RMSE (°C)", model["metrics"]["rmse"]), ("Hold-out MAE (°C)", model["metrics"]["mae"]),
                   ("Hold-out R²", model["metrics"]["r2"])]
        if len(fc) and len(hist):
            charts.append({"type": "forecast", "title": "Observed and forecast monthly mean temperature (°C)",
                           "hist": hist, "fc": fc})
        sources.append(f"Model {model['_id']} trained on MongoDB observations ({model['training']['range'][0]} – {model['training']['range'][1]})")
        methodology = model["selection"] + ". " + model["interval"]["method"] + "."
        limitations = "Forecasts extrapolate past statistical structure and do not model climate forcing scenarios."
    elif rtype == "data_quality":
        job, rows = await latest_results("data_quality", "missing")
        if not job:
            raise ReportUnavailable("No successful data quality job yet")
        sources.append(job_src(job))
        allrows = await db.analytics_results.find({"job_id": job["id"]}, {"_id": 0}).to_list(50000)
        df = pd.DataFrame([{"record_type": r["record_type"], "key": r["key"], **r["values"]} for r in allrows])
        tables = {"quality_checks": df[df.record_type != "duplicate"], "duplicates": df[df.record_type == "duplicate"]}
        tot = df[(df.record_type == "total")]["count"].sum() if len(df) else 0
        summary = [("Rows checked", int(tot))] + [(f"{r.record_type}: {r.key}", int(r["count"])) for _, r in
                                                   df[df.record_type.isin(["missing", "invalid", "outlier", "inconsistent"])].iterrows()]
        methodology = "Hadoop MapReduce validation of every record (missing, duplicate keys, coordinates, timestamps, plausibility)."
        limitations = "Plausibility ranges are global physical limits, not station-specific climatology."
    elif rtype == "ingestion":
        rows = await db.datasets.find({"status": {"$ne": "deleted"}}, {"_id": 1, "name": 1, "category": 1, "file_format": 1,
                                       "record_count": 1, "file_size": 1, "quality_score": 1, "status": 1, "created_at": 1,
                                       "source": 1, "uploaded_by_name": 1}).to_list(1000)
        df = pd.DataFrame(serialize(rows))
        tables = {"datasets": df}
        summary = [("Datasets", len(df)), ("Records", int(df.record_count.fillna(0).sum()) if len(df) else 0)]
        sources.append("MongoDB datasets collection")
        methodology = "Metadata captured during validation and ingestion of each upload."
        limitations = "Quality score is a weighted heuristic (see Data Processing Workflow documentation)."
    elif rtype == "processing":
        rows = await db.jobs.find({}, {"logs": 0}).sort("created_at", -1).to_list(500)
        df = pd.DataFrame(serialize(rows))
        keep = [c for c in ["id", "name", "engine", "status", "created_at", "started_at", "finished_at", "duration_seconds",
                            "hadoop_job_id", "output_location", "error"] if c in df.columns]
        df = df[keep] if len(df) else df
        tables = {"jobs": df}
        if len(df):
            summary = [("Jobs", len(df)), ("Succeeded", int((df.status == "succeeded").sum())),
                       ("Failed", int((df.status == "failed").sum())),
                       ("Mean duration (s)", round(df.duration_seconds.dropna().mean(), 1) if "duration_seconds" in df else "n/a")]
            ok = df[df.status == "succeeded"]
            if len(ok):
                charts.append({"type": "bar", "title": "Mean job duration by job and engine (s)",
                               "df": ok.pivot_table(index="name", columns="engine", values="duration_seconds", aggfunc="mean")})
        sources.append("MongoDB jobs collection")
        methodology = "Durations measured from submission start to completion, including YARN scheduling overhead."
        limitations = "Single-node Hadoop timings are dominated by JVM/container start-up and do not reflect cluster scaling."
    elif rtype == "emissions":
        job, rows = await latest_results("ghg_analysis", "world_year")
        if not job:
            raise ReportUnavailable("No successful greenhouse gas job yet")
        sources.append(job_src(job) + "; data: Our World in Data CO2 and GHG dataset")
        df = pd.DataFrame([{"year": int(r["key"].split("|")[0]), "gas": r["key"].split("|")[1], "value_mt": r["values"]["value_mt"]} for r in rows])
        df = _in_range(df, "year", start[:4] if start else None, end[:4] if end else None)
        _, cats = await latest_results("ghg_analysis", "category_year")
        cdf = pd.DataFrame([{"year": int(r["key"].split("|")[0]), "category": r["key"].split("|")[1], "value_mt": r["values"]["value_mt"]} for r in cats])
        tables = {"world_emissions": df, "co2_by_category": _in_range(cdf, "year", start[:4] if start else None, end[:4] if end else None)}
        if len(df):
            pv = df.pivot_table(index="year", columns="gas", values="value_mt")
            charts.append({"type": "line", "title": "World emissions (Mt; CH4/N2O in Mt CO2-eq)", "df": pv[pv.index >= 1950]})
            latest = int(df.year.max())
            summary = [(f"World CO2 {latest} (Mt)", df[(df.year == latest) & (df.gas == "CO2")].value_mt.sum())]
        methodology = "Hadoop MapReduce sums over the OWID dataset; country rows (ISO-3 codes) and official World/continent aggregates kept separate."
        limitations = "Emissions are territorial estimates published by OWID; recent years may be revised."
    else:
        raise ReportUnavailable(f"Unknown report type {rtype}")
    return {"tables": tables, "summary": summary, "sources": sources, "methodology": methodology,
            "limitations": limitations, "charts": charts}


def _chart_png(chart: dict) -> bytes | None:
    fig, ax = plt.subplots(figsize=(7.5, 3.4), dpi=130)
    try:
        if chart["type"] == "forecast":
            h, f = chart["hist"], chart["fc"]
            ax.plot(pd.to_datetime(h.date), h.observed_c, color="#16A085", lw=1.2, label="Observed")
            ax.plot(pd.to_datetime(f.date), f.predicted_c, color="#F2B84B", lw=1.6, label="Forecast")
            ax.fill_between(pd.to_datetime(f.date), f.lower_c, f.upper_c, color="#F2B84B", alpha=0.25, label="95% interval")
            ax.legend(fontsize=7)
        else:
            df = chart.get("df")
            if df is None or len(df) == 0:
                return None
            df = df.iloc[:, :12]
            if chart["type"] == "line":
                df.plot(ax=ax, lw=1.1, legend=df.shape[1] <= 12)
            else:
                df.plot(kind="bar", ax=ax, legend=df.shape[1] > 1)
            if ax.get_legend():
                ax.legend(fontsize=6, ncol=3)
        ax.set_title(chart["title"], fontsize=9)
        ax.tick_params(labelsize=7)
        ax.grid(alpha=0.3)
        fig.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png")
        return buf.getvalue()
    finally:
        plt.close(fig)


def _cell(v) -> str:
    """Format one table value for the PDF; lists/dicts (e.g. per-season values) are shown compactly."""
    if isinstance(v, (list, tuple, dict)):
        return str(v)[:22]
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    return (str(round(v, 3)) if isinstance(v, float) else str(v))[:22]


def _pdf(title: str, meta: dict, data: dict) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import cm
    from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=1.6 * cm, rightMargin=1.6 * cm, topMargin=1.5 * cm,
                            bottomMargin=1.5 * cm, title=title)
    ss = getSampleStyleSheet()
    green = colors.HexColor("#16A085")
    story = [Paragraph("EarthScape Climate Agency", ss["Normal"]), Paragraph(title, ss["Title"]),
             Paragraph(f"Generated {meta['generated_at']} by {meta['generated_by']}", ss["Normal"]),
             Paragraph(f"Date range: {meta['date_range']} &nbsp; Stations: {meta['stations']}", ss["Normal"]),
             Spacer(1, 10), Paragraph("Summary", ss["Heading2"])]
    t = Table([["Measure", "Value"]] + [[str(a), str(b)] for a, b in data["summary"]], colWidths=[10 * cm, 6 * cm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), green), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                           ("GRID", (0, 0), (-1, -1), 0.25, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8)]))
    story.append(t)
    for chart in data["charts"]:
        png = _chart_png(chart)
        if png:
            story += [Spacer(1, 8), Image(io.BytesIO(png), width=17 * cm, height=7.7 * cm)]
    for name, df in data["tables"].items():
        if df is None or df.empty:
            continue
        story += [Paragraph(f"Table: {name.replace('_', ' ')} (first 40 of {len(df):,} rows)", ss["Heading3"])]
        sub = df.head(40).iloc[:, :8].copy()
        cells = [[str(c)[:18] for c in sub.columns]] + [[_cell(v) for v in row] for row in sub.itertuples(index=False)]
        tt = Table(cells, repeatRows=1)
        tt.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#102B32")),
                                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTSIZE", (0, 0), (-1, -1), 6),
                                ("GRID", (0, 0), (-1, -1), 0.2, colors.lightgrey)]))
        story.append(tt)
    story += [Paragraph("Methodology", ss["Heading2"]), Paragraph(data["methodology"], ss["Normal"]),
              Paragraph("Limitations", ss["Heading2"]), Paragraph(data["limitations"], ss["Normal"]),
              Paragraph("Sources", ss["Heading2"])] + [Paragraph("• " + s, ss["Normal"]) for s in data["sources"]]
    doc.build(story)
    return buf.getvalue()


def render(fmt: str, title: str, meta: dict, data: dict) -> bytes:
    tables = {k: v for k, v in data["tables"].items() if v is not None}
    if fmt == "pdf":
        return _pdf(title, meta, data)
    if fmt == "xlsx":
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine="openpyxl") as xw:
            info = pd.DataFrame([("Report", title), *meta.items(), *data["summary"], ("Methodology", data["methodology"]),
                                 ("Limitations", data["limitations"]), *[("Source", s) for s in data["sources"]]],
                                columns=["Field", "Value"])
            info.to_excel(xw, sheet_name="Report", index=False)
            for name, df in tables.items():
                df.to_excel(xw, sheet_name=name[:31], index=False)
        return buf.getvalue()
    if fmt == "csv":
        main = next(iter(tables.values()), pd.DataFrame())
        return main.to_csv(index=False).encode()
    if fmt == "json":
        return json.dumps({"title": title, **meta, "summary": [{"measure": a, "value": b} for a, b in data["summary"]],
                           "methodology": data["methodology"], "limitations": data["limitations"], "sources": data["sources"],
                           "tables": {k: json.loads(v.to_json(orient="records", date_format="iso")) for k, v in tables.items()}},
                          default=str, indent=2).encode()
    if fmt == "parquet":
        main = next(iter(tables.values()), pd.DataFrame())
        buf = io.BytesIO()
        main.astype({c: "string" for c in main.columns if main[c].dtype == object}).to_parquet(buf, index=False)
        return buf.getvalue()
    raise ReportUnavailable(f"Unsupported format {fmt}")


async def generate_report(rtype: str, fmt: str, params: dict, user: dict) -> dict:
    if fmt not in FORMATS:
        raise ReportUnavailable(f"Unsupported format {fmt}")
    data = await build_report_data(rtype, params)
    title = params.get("title") or f"{REPORT_TYPES[rtype]} Report"
    meta = {"generated_at": utcnow().strftime("%Y-%m-%d %H:%M UTC"), "generated_by": user["full_name"],
            "date_range": f"{params.get('start') or 'start'} → {params.get('end') or 'latest'}",
            "stations": ", ".join(params.get("station_ids") or []) or "all"}
    content = await asyncio.to_thread(render, fmt, title, meta, data)
    db = get_db()
    doc = {"title": title, "report_type": rtype, "format": fmt, "parameters": params, "size_bytes": len(content),
           "summary": [[str(a), str(b)] for a, b in data["summary"]], "sources": data["sources"],
           "created_by": str(user["_id"]), "created_by_name": user["full_name"], "created_at": utcnow()}
    res = await db.reports.insert_one(doc)
    path = f"reports/{res.inserted_id}.{fmt}"
    await asyncio.to_thread(get_storage().write_bytes, path, content)
    await db.reports.update_one({"_id": res.inserted_id}, {"$set": {"storage_path": path,
                                "storage_location": get_storage().absolute(path)}})
    doc.update({"_id": res.inserted_id, "storage_path": path})
    return doc
