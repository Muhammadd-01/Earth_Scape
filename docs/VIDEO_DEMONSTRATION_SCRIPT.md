# Video Demonstration Script — EarthScape Climate Agency

> **Recorded video:** `docs/video/earthscape_walkthrough.mp4` (2 min 24 s, 1440×900, captioned, no voice). It was recorded from the live platform by `backend/scripts/record_walkthrough.py`, which drives Edge headless over the DevTools protocol and encodes with ffmpeg; re-run the script to record a fresh copy. The script below is for a longer narrated version presented by the team.

**Target length:** 10–12 minutes. **Resolution:** 1920×1080, browser zoom 100 %, dark theme.

**Tools:** OBS Studio (free) or Xbox Game Bar (Win + Alt + R). Record the browser window plus one terminal. Narrate live or add a voice-over afterwards.

## Before recording

1. Start the services:
   ```bash
   bash infra/scripts/start-wsl.sh
   ```
   Then check them with `status-wsl.sh`. HDFS, YARN and Kafka should all be up.
2. Start the backend and the frontend (`INSTALLATION_GUIDE.md` §5). Load the data once with `load_demo_data`, then `--jobs`, then `--ml`.
3. Open http://localhost:9870 and http://localhost:8088 in two spare tabs.
4. Clear notifications, and stop the simulator if it is running. Have `data/samples/ghcn_heathrow_sample.nc` ready for the upload scene.
5. Sign out, so the video starts at the login page.

## Scenes

| # | Time | Screen | Action | Narration (key points) |
|---|---|---|---|---|
| 1 | 0:00 | Login | Show the login page and its branding | "EarthScape Climate Agency — Understanding Climate. Predicting Tomorrow. A big-data platform on Hadoop, Kafka and MongoDB." |
| 2 | 0:30 | Login → Overview | Sign in as the administrator | JWT sign-in with a rotating refresh cookie. Point to the KPIs: 274,973 records, 11 stations, anomalies, models. "Every number is computed from stored data; the source line names the Hadoop job." |
| 3 | 1:30 | Overview | Scroll the charts; switch the station filter | Temperature trend, anomaly distribution, precipitation, regional comparison, heatmap, emissions. |
| 4 | 2:15 | Data Ingestion → Upload | Upload the NetCDF sample. Show the profile, quality score and mapping. Commit; show the progress and the ready state | "Six formats are supported. Files are validated and partitioned into HDFS by region and year, and the checksum is verified." |
| 5 | 3:15 | HDFS browser + NameNode UI tab | Open `/earthscape/raw/weather/...`; show the same path on :9870 | "This is real HDFS, not a local folder." |
| 6 | 3:45 | Big Data Processing | Run **Temperature Analysis** on engine Hadoop. Switch to the YARN tab (:8088) and show the application running. Return and show map/reduce progress, then succeeded with counters | "Five MapReduce jobs run as Hadoop Streaming on YARN, with about 219,000 input records." |
| 7 | 5:00 | Climate Monitoring | Start the simulator. Show events arriving and the "Kafka · earthscape.sensors.raw" and "(simulated sensor)" labels | "Kafka streaming to WebSockets. Simulated sensors are always labelled." |
| 8 | 5:45 | Alerts | Show threshold alerts with occurrence counts; acknowledge one; show the rules tab and test a rule | "Alerts are de-duplicated, with a cooldown after they're resolved." |
| 9 | 6:30 | Geospatial Analytics | Toggle layers; click a station | "Coordinates come only from the source data." |
| 10 | 7:00 | Machine Learning → Predictions | Registry metrics; generate a 24-month forecast; point at the interval and the baseline comparison | "Time-ordered validation. Each model is compared with a seasonal-naive baseline." |
| 11 | 8:00 | Anomaly Detection | Chart by severity; open an anomaly, read its explanation, mark it investigating | "Three methods. No ground truth, so these are candidates for review." |
| 12 | 8:45 | Reports | Generate a Climate Trends PDF; open it and show the sources and limitations sections | PDF, Excel, CSV, JSON and Parquet are available. |
| 13 | 9:30 | Support Center | Create a ticket; reply as staff with an internal note | |
| 14 | 10:00 | System Monitoring | Service health (Impala "not installed"); CPU and memory; performance; audit log | "Only measured values are shown; nothing is estimated." |
| 15 | 10:30 | Users + Settings | Show the permission matrix; create a backup and verify it | Encrypted backups, copied to HDFS. |
| 16 | 11:00 | Sign out, then sign in as the analyst | The admin sections disappear. Open `/users` directly: **Access restricted** | "Role-based access is enforced by the backend as well as the UI." |
| 17 | 11:30 | Terminal | `pytest -q` (69 passed) and `npm test` (15 passed) | Close on the tagline. |

## After recording

- Stop the simulator with **Stop & flush**.
- Export as MP4 (H.264). Keep it under 500 MB, or upload it unlisted and put the link in the README.
- Still frames for the report are in `docs/screenshots/`.
