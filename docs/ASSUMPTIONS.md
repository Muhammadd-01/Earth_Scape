# Assumptions — EarthScape Climate Agency

The Aptech specification asks for the assumptions made during the project to be listed. They are grouped below, each with its consequence.

## Data

1. **Real public data stands in for the agency's own feeds.**
   - Weather stations: NOAA NCEI GHCN-Daily, 11 stations on six continents, 1970 to the latest available day.
   - Emissions: Our World in Data CO₂ and greenhouse-gas dataset.

   Both are public domain or CC BY. Attribution is in the dataset records and reports.
2. **Sensor streams are simulated** because the agency has no live sensor network to connect. The simulator places one sensor at each real station's coordinates and draws values around that station's real monthly climatology.
   - Every simulated event, sensor, alert and HDFS batch is labelled `simulated` and stored under `raw/sensors/simulated/`.
   - Simulated data is excluded from analytics and ML.
   - Real sensor readings can be sent to `POST /api/stream/events`; they are stored as `simulated: false`.
3. **"Satellite data" means gridded scientific products**: NetCDF grids (for example reanalysis or satellite-derived temperature) and single-band GeoTIFF rasters in geographic WGS 84, both flattened to date/lat/lon/value rows on ingest. GeoTIFFs in a projected CRS, or with rotated grids, are refused rather than reprojected by guesswork. Multispectral scene processing (band maths, cloud masking, HDF-EOS swaths) is out of scope.
4. **Coordinates are never generated.** Locations shown on maps come from the source files (GHCN station metadata, GeoJSON geometry, NetCDF coordinates). Rows without valid coordinates are excluded from the map.
5. **TAVG** is taken from the source when present, otherwise derived as (TMAX + TMIN) / 2. The derivation is counted in the ingestion log.
6. Climate baselines use **1991–2020** for anomalies and **1981–2010** for the impact model's hot-day threshold. Station-years with less than 80 % daily coverage are excluded from trends.

## Analytics and machine learning

7. **No labelled hazard data is available.** The impact model therefore predicts a temperature-derived indicator ("hot month") and makes **no claim to predict floods, droughts, wildfires or other hazards**.
8. **Anomalies are candidates for review, not confirmed events.** There is no ground truth, so detection precision cannot be measured. Analysts confirm or dismiss them.
9. **Correlation is not causation.** The temperature-vs-CO₂ correlation uses 11 stations, not a global temperature record, and both series trend over time.
10. Forecast intervals are empirical. They come from per-calendar-month residual spread, calibrated so 95 % of rolling-origin backtest errors fall inside, and widened beyond the 24-month backtest horizon. They assume the future error behaves like the past 6 backtest periods.
11. Models are refreshed on a schedule (hourly check on the leader instance) with a champion/challenger rule. A retrained model replaces the active one only if it beats the seasonal-naive baseline and is no more than 10 % worse than the active model's backtest RMSE. "Refine" therefore means "replace only when the evidence supports it", not "always use the newest model".

## Infrastructure

12. **Single-node Hadoop and Kafka in WSL 2** stand in for a production cluster, which fits the specification's 16 GB / i5–i7 hardware. Jobs run as real YARN applications on HDFS; scaling to more nodes needs configuration only (`DEPLOYMENT_GUIDE.md` §4).
13. **Impala** is not installed in the development environment. External-table DDL is provided and System Monitoring reports Impala as "not installed". It is not shown as running.
14. **Tableau** is not installed. Tableau-ready extracts are provided through the API, and `TABLEAU_GUIDE.md` explains how to connect.
15. "**Apache server**" in the specification is read as the web tier. Apache HTTP Server 2.4 (from XAMPP on the development machine) terminates HTTPS, serves the production build and load-balances two backend instances (`infra/apache/`). The certificate is self-signed for `localhost`, so browsers warn until it is trusted; production needs a CA-issued certificate. The Vite dev server is still used while developing.
16. **99 % uptime** is a target that is *measured*, not claimed. System Monitoring → Availability computes availability from health snapshots written every minute by every instance (a 5-minute period counts as up if any instance recorded one), excluding maintenance windows announced at least 24 hours ahead. The figure covers only the period the platform has actually run, so a short development period is not evidence of long-term uptime.
17. **Email** is written to an outbox folder (`backend/var/outbox`) because no SMTP relay is available in development.
18. **Docker** is not installed on the development machine (it needs administrator rights), so the Compose template was written but not executed. **R 4.6.2** is installed per-user, and `notebooks/climate_analysis.R` was executed with `Rscript`. "RStudio" in the specification is read as R-based analysis: the script runs unchanged in the RStudio IDE, which was not installed.

## Users and roles

19. Two roles, Administrator and Analyst, meet the specification's "e.g., administrators, analysts". Self-registration creates Analysts only; administrators are created by an administrator or by the seed script.
20. The seed accounts in `.env.example` are for development and demonstration only, and must be changed in any shared deployment.

## Security and privacy

21. **Restricted datasets** are encrypted with Fernet (AES-128-CBC + HMAC-SHA256) in the HDFS `secure/` zone, using `DATA_ENCRYPTION_KEY`. They are not visible to analysts and are excluded from Hadoop MapReduce, because MapReduce reads files directly and cannot decrypt them. MongoDB Community Edition has no at-rest encryption, so restricted rows loaded into MongoDB are protected by access control only. Use MongoDB Enterprise/Atlas encryption or an encrypted disk in production.
22. **Data-protection controls** follow common privacy-law principles (notice, consent, access, erasure, retention). They are technical controls, and no formal legal review was carried out. Erasure anonymises shared records, such as tickets and the audit log, instead of deleting them, so the platform's history stays consistent.
23. **Multiple backend instances** share one MongoDB. The request rate limiter is per instance, so the effective limit grows with the number of instances; a shared store such as Redis would make it global.
