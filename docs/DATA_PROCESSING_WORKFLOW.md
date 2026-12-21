# Data Processing Workflow — EarthScape Climate Agency

Data passes through four stages: **acquisition → ingestion → distributed batch processing (Hadoop MapReduce) → serving**. Real-time sensor events flow through Kafka alongside the batch path. The diagrams are in `SYSTEM_ARCHITECTURE.md` §4, §8 and §9.

## 1. Acquisition (real public data)

`scripts/fetch_climate_data.py` downloads two public datasets. Neither needs an API key.

| Dataset | Source | Content | Rows loaded |
|---|---|---|---:|
| GHCN-Daily, 11 stations, 1970 → present | NOAA NCEI `pub/data/ghcn/daily/by_station/*.csv.gz` | TMAX, TMIN, TAVG (°C), PRCP (mm) per station-day. Coordinates come from `ghcnd-stations.txt`. | 218,704 |
| CO₂ and greenhouse-gas emissions | Our World in Data `owid/co2-data` | Country/year CO₂, CH₄, N₂O, per-capita and share columns | 56,269 |

The 11 stations are New York Central Park, Los Angeles Intl, Heathrow, Potsdam, Moscow, New Delhi, Beijing, Tokyo, Sydney Observatory Hill, Nairobi Jomo Kenyatta Intl and São Paulo. They cover six continents.

`data/samples/` holds small real subsets of both datasets for tests and demos: CSV, JSON, Parquet, Excel, GeoJSON and NetCDF3/NetCDF4.

## 2. Ingestion pipeline (`backend/app/services/ingestion.py`)

| Step | What happens | Failure behaviour |
|---|---|---|
| Upload | Streamed to `var/staging` with a size limit (`MAX_UPLOAD_MB`, default 250) and a SHA-256 hash | 413 if too large, 400 if empty |
| Format detection | Extension plus magic bytes (`PAR1`, `PK`, `CDF`/HDF5, JSON first byte, NUL bytes in CSV) | 422 with the reason (for example "has a .parquet extension but is not a Parquet file") |
| Parsing | pandas (CSV, JSON, Excel), pyarrow (Parquet), GeoJSON features flattened to longitude/latitude, xarray (NetCDF via scipy for classic files, h5netcdf/h5py for NetCDF4) | 422 |
| Profiling | Column types, null counts, duplicate rows, invalid coordinates, unparseable timestamps, values outside physically plausible ranges, a quality score from 0–100, a suggested role→column mapping, and a 50-row preview | — |
| Review | The admin checks the preview and edits the mapping in the Upload wizard, then commits | — |
| Normalisation | Applies the mapping; derives TAVG from (TMAX+TMIN)/2 when it is missing; converts °F or K to °C when that unit is chosen; drops rows with invalid coordinates or timestamps; removes duplicates | Logged and counted in the ingestion log |
| Storage | Original file → `raw/<category>/original/<id>/`. Normalised CSV partitions → `raw/<category>/source=<slug>/region=<r>/year=<y>/` (with header row) | Dataset status `failed` plus a system alert |
| Integrity | Re-reads the stored original from HDFS and compares its SHA-256. Repeatable later with **Verify checksum** | Status `failed` on a mismatch |
| Query store | Station-day observations → MongoDB `observations`. Station registry updated with **coordinates from the file only**: none are generated | — |

Progress (stage, percentage, log lines) is written to the dataset document. The UI polls it while any dataset is processing.

## 3. Hadoop MapReduce jobs (`backend/mapreduce/jobs/`)

Every job is Hadoop Streaming with Python **standard-library-only** mappers and reducers. The shared helper `es_mr.py` handles CSV parsing, numbers, counters and output. Submission (`services/mapreduce.py`):

```
hadoop jar $HADOOP_HOME/share/hadoop/tools/lib/hadoop-streaming-3.4.3.jar \
  -D mapreduce.job.name=earthscape-<job> -D mapreduce.job.reduces=2 \
  -D mapreduce.input.fileinputformat.split.maxsize=134217728 -D stream.map.input.ignoreKey=true \
  -files es_mr.py,<job>_mapper.py,<job>_reducer.py -cmdenv ES_COLUMNS=<schema> \
  -inputformat org.apache.hadoop.mapred.lib.CombineTextInputFormat \
  -input /earthscape/raw/<category>/source=*/... -output /earthscape/<area>/<job>-<id> \
  -mapper "python3 <job>_mapper.py" -reducer "python3 <job>_reducer.py"
```

**Why CombineTextInputFormat:** a dataset is split into many small region/year partitions. Combining them into 128 MB splits avoids starting one YARN container per tiny file. `stream.map.input.ignoreKey=true` stops the file offset key from being prepended to each record.

| Job | Input | Map key → reduce output (record types) | Last verified YARN run (219,037 input records) |
|---|---|---|---|
| **Temperature Analysis** | weather | `station`, `station_year`, `station_month`, `region`, `region_year`, `year`, `month` → count, mean, min, max, mean TMAX/TMIN | job_…_0013, 32.2 s, 8,140 records |
| **Precipitation Analysis** | weather | `station`, `station_year`, `station_month`, `station_monthclim`, `station_season`, `region`, `region_season`, `year` → total, wet days (≥ 1 mm), max daily | job_…_0014, 34.2 s, 7,969 records |
| **Climate Trend Analysis** | weather | per-station annual means (years < 80 % coverage excluded) → `annual` (mean, anomaly vs 1991–2020), `trend` (OLS slope °C/decade, R²), `seasonal_trend` | job_…_0015, 28.1 s, 639 records |
| **Data Quality Analysis** | weather, sensors | `total`, `station_rows`, `missing`, `station_missing`, `invalid` (timestamp, coordinates, Tmin > Tmax), `outlier` (physically implausible values), `duplicate` (station-day seen > 1). Record types appear only when they occur; the GHCN dataset produced none of the invalid, outlier or duplicate types | job_…_0012, 26.1 s, 48 records |
| **Greenhouse Gas Analysis** | emissions | `world_year`, `year_gas`, `country_year`, `country_total`, `continent_year`, `category_year` | job_…_0016, 28.1 s, 137,576 records |

All five jobs ran on the real single-node YARN cluster (Hadoop 3.4.3, `engine = hadoop`). YARN reported 13 applications completed and 0 failed for the final runs. Earlier failed attempts (21 job documents: 6 succeeded, 14 failed, 1 cancelled) are kept in the job history. They record real debugging runs: a wrong Python path, then corrupted keys before `ignoreKey` was added.

**After a job:** the backend reads `part-*` from HDFS, parses `record_type<TAB>key<TAB>json` lines into `analytics_results` (tagged with `job_id` and `engine`), and stores the counters (map input/output records, reduce tasks, HDFS bytes).

**Engine selection.**
- `hadoop` runs only when HDFS and YARN are both reachable; otherwise it fails with HTTP 422.
- `auto` picks Hadoop when it is available and otherwise falls back to the **local streaming runner**. That runner executes the *same* mapper and reducer scripts as `mapper | sort | reducer` subprocesses.
- Results produced by the local runner carry `engine = local` and are shown as "Local runner · not distributed". They are never presented as Hadoop output.

**Correctness tests** (`backend/tests/test_mapreduce.py`) run the real scripts through map → sort → reduce and compare the results with independent pandas aggregations. The trend job is also checked to recover a known injected +0.3 °C/decade trend.

## 4. Streaming (`backend/app/services/streaming.py`)

1. **Producers:** the simulator (one `SIM-<station>` sensor per station, at real station coordinates, `simulated: true`) and `POST /api/stream/events` (`simulated: false`, admin only).
2. **Kafka:** topic `earthscape.sensors.raw` with 3 partitions, keyed by `sensor_id`.
3. **Consumer** (`earthscape-backend` group):
   - Validates coordinate and value ranges; rejected events are counted.
   - Stores events in `stream_events`, with a 7-day TTL.
   - Updates the `sensors` registry and runs the alert rules.
   - Broadcasts on the WebSocket `stream` channel.
4. **Batch to HDFS:** every 60 s, and on **Stop & flush**, buffered events are written as JSON lines to `raw/sensors/<simulated|live>/date=YYYY-MM-DD/`. On 2026-12-21 this produced 11 files totalling 1.53 MB, read back through WebHDFS.

## 5. Serving

| Consumer | Source |
|---|---|
| Overview KPIs and charts | MongoDB aggregations over `observations` plus the newest `analytics_results` per job type, with the source job shown |
| Data Explorer | `observations` aggregated by day, month or year in MongoDB (simulated rows excluded) |
| Geospatial map | `stations` (real coordinates), high-severity `anomalies`, live `sensors` (marked simulated) |
| Reports | `analytics_results`, `ml_models`, `predictions`, `anomalies`, rendered as PDF, Excel, CSV, JSON or Parquet and stored in HDFS `reports/` |
| Tableau | `/api/analytics/exports/tableau/<view>` (CSV, Parquet, Excel) and the Impala DDL in `infra/impala/` |
