"""Additional chapters: end-to-end workflows (Part I), data sources (Part II), roles and permissions (Part II).

Station and dataset figures were read from the platform's MongoDB on 21 December 2026.
"""
S = "screens/"
D = "diagrams/"

WORKFLOWS = ("End-to-end workflows",
 "Six common tasks from start to finish, showing how the pages work together.",
 f"""
The previous chapters describe each page on its own. Real work crosses several pages. These walkthroughs follow the
order an analyst or administrator would actually take. Each lists the role it needs.

## Workflow 1: Load a new dataset and analyse it

*Role: Administrator.*

1. **Data Ingestion → Upload & validate.** Drop the file. Wait for the profile and the quality score.
2. Check the **column mapping**. If the date or station column was not recognised, choose it from the dropdown.
   Choose the temperature unit if the file is not in °C.
3. Read the **issues** panel. Many invalid coordinates or timestamps usually mean the wrong column was mapped.
4. **Commit.** The dataset appears in the catalogue as *processing*, then *ready*. Open it and select **Verify
   checksum** to confirm the copy in HDFS is intact.
5. **Big Data Processing.** Run **Data Quality Analysis** on the new dataset first. Its counts show whether the data
   is fit for the other jobs.
6. Run **Temperature**, **Precipitation** and **Climate Trend Analysis**. Watch map and reduce progress on each card.
7. Open the **Overview**. The charts now include the new stations, and their source lines name the YARN jobs.

{{{{tip:Run the jobs with the engine on **Auto**. If HDFS or YARN is down, the job fails with a clear message
instead of quietly running somewhere else, so you always know where a result came from.}}}}

## Workflow 2: Investigate a heat event

*Role: Analyst.*

1. A **High alert** card appears at the top right, for example from the *Extreme heat* rule (daily mean above
   35 °C).
2. Open **Anomaly Detection**, filter by the station and the last month, and sort by severity.
3. Open the anomaly. Read the explanation, for example "9.8 °C above the 15 July climatological mean", and the
   method that flagged it.
4. Check the context in **Data Explorer**: the station, a daily granularity and the weeks around the event.
5. Compare with neighbouring stations on the **Geospatial** map.
6. Set the anomaly to **investigating** with a note. When you are sure, set it to **confirmed** or **dismissed**.
7. **Acknowledge** the alert so colleagues know someone is on it, then **Resolve** it when done.

## Workflow 3: Produce a forecast briefing

*Role: Analyst.*

1. **Predictions.** Choose the station model and a 12-month horizon, then **Generate forecast**.
2. Read the **accuracy panel** before anything else. If the model does not beat climatology for this station,
   say so in the briefing.
3. **Reports.** Choose *Predictions*, format *PDF*, the station and a title, then **Generate & download**.
4. The PDF contains the forecast table with its 95 % intervals, the method, the backtest metrics and the limitations,
   so the briefing carries its own caveats.

{{{{honest:A forecast is a range, not a number. Quote the interval ("between 24.1 and 26.9 °C"), not only the central
value.}}}}

## Workflow 4: Set up an alert for your station

*Role: Analyst (personal rule) or Administrator (global rule).*

1. **Alerts & Notifications → Alert rules → New rule.**
2. Name it, choose the **metric** (for example *Precipitation*), the operator *greater than* and a threshold such as
   50 mm, the station, a **severity** and a cooldown of 60 minutes.
3. Select **Test**. EarthScape evaluates the rule against the latest real observation and tells you whether it would
   fire now.
4. Save. From now on, a matching reading raises an alert and a notification card appears for you (or, for a global
   rule, for everyone).
5. In **Settings → Notifications**, check that your minimum severity is not set above the rule's severity, or you
   will not see the card.

## Workflow 5: Retrain and roll back a model

*Role: Administrator.*

1. **Machine Learning → Training.** Choose *Temperature forecast*, the station, and start the run.
2. When it finishes, the registry shows the new version with its backtest metrics next to the old one.
3. If the new version is worse, select **Activate** on the previous version. Predictions immediately use it again.
4. To let EarthScape do this automatically, enable the scheduled refresh in **Settings → System → Machine learning**.
   It trains a challenger and promotes it only if it beats the champion on the same backtest; every decision is
   listed under **Auto-refresh**.

## Workflow 6: Plan maintenance without hurting availability

*Role: Administrator.*

1. **Settings → System → Maintenance.** Schedule the window at least 24 hours ahead, with a title and a message
   that says what users will notice.
2. Every user gets a notification immediately and a reminder before the window starts; a banner shows in the app.
3. During the window, restart services as needed. The time is excluded from availability.
4. Afterwards, check **System Monitoring → Service health** and **Availability**.

{{{{fig:{D}use_cases.png|Who does what: the use cases behind these workflows.|diagram}}}}
""")

DATA_SOURCES = ("Data sources and stations",
 "The real datasets in EarthScape, the stations they cover, and how data quality is scored.",
 """
## Datasets

| Dataset | Source | Category | Records | Quality score | Status |
|---|---|---|---|---|---|
| GHCN-Daily: 11 global stations (1970 to present) | NOAA NCEI Global Historical Climatology Network – Daily | weather | 218,704 | 98.3 | ready |
| OWID CO₂ and Greenhouse Gas Emissions | Our World in Data (github.com/owid/co2-data) | emissions | 56,269 | 77.6 | ready |

Both are public datasets, downloaded from their publishers and credited on every report that uses them. Neither is
modified: EarthScape keeps the original file, and every derived value can be traced back to it.

The emissions score is lower because the OWID file covers many countries and years for which some gases were never
reported. Those cells are genuinely empty, so they count as missing; EarthScape does not fill them in.

## Weather stations

| Station | GHCN ID | Country | Region | Latitude | Longitude | Elevation | Period | Days |
|---|---|---|---|---|---|---|---|---|
| Beijing | CHM00054511 | China | Asia | 39.933 | 116.283 | 55 m | 1970–2025 | 20,311 |
| Heathrow (London) | UKM00003772 | United Kingdom | Europe | 51.478 | −0.461 | 25 m | 1973–2025 | 19,214 |
| Jomo Kenyatta Intl (Nairobi) | KE000063740 | Kenya | Africa | −1.317 | 36.917 | 1,624 m | 1970–2025 | 20,204 |
| Los Angeles Intl Airport | USW00023174 | United States | North America | 33.938 | −118.387 | 30 m | 1970–2026 | 20,804 |
| Moscow | RSM00027612 | Russia | Europe | 55.833 | 37.617 | 156 m | 1970–2022 | 18,456 |
| New Delhi / Safdarjung | IN022021900 | India | Asia | 28.583 | 77.200 | 216 m | 1970–2025 | 19,432 |
| New York Central Park | USW00094728 | United States | North America | 40.779 | −73.969 | 43 m | 1970–2026 | 20,804 |
| Potsdam | GM000003342 | Germany | Europe | 52.383 | 13.064 | 81 m | 1970–2026 | 20,758 |
| São Paulo (Airport) | BR00E3-0520 | Brazil | South America | −23.617 | −46.650 | 802 m | 1970–2025 | 20,271 |
| Sydney (Observatory Hill) | ASN00066062 | Australia | Oceania | −33.861 | 151.205 | 39 m | 1970–2020 | 18,506 |
| Tokyo | JA000047662 | Japan | Asia | 35.683 | 139.767 | 36 m | 1970–2025 | 19,944 |

Coordinates and elevations come from the GHCN station inventory. The periods end where each station's published
record ends; Sydney's ends in 2020 and Moscow's in early 2022 because the published series stop there.

The stations were chosen to cover six continents and very different climates: humid subtropical (Tokyo, São Paulo, Sydney,
New York), continental (Moscow, Beijing), oceanic (London, Potsdam), Mediterranean (Los Angeles), semi-arid monsoon
(New Delhi) and subtropical highland (Nairobi).

## Variables

| Variable | Meaning | Unit | Used for |
|---|---|---|---|
| TAVG | Daily mean temperature | °C | Trends, forecasts, anomalies, dashboards |
| TMAX, TMIN | Daily maximum and minimum temperature | °C | Diurnal range, extremes, alerts |
| PRCP | Daily precipitation | mm | Totals, wet days, extreme rainfall |
| CO₂ and other gases | Annual emissions by country and sector | million tonnes | Emission trends, correlation with temperature |

GHCN publishes values in tenths of a degree and of a millimetre. The download script (`scripts/fetch_climate_data.py`)
converts them to °C and mm. Where a day has no TAVG but has both TMAX and TMIN, the script uses their mean, which is
the usual convention for stations that do not report a daily mean.

## How the quality score is calculated

Every dataset gets a score out of 100 when it is profiled. It starts at 100 and loses points in proportion to the
share of problems found:

| Problem | Weight |
|---|---|
| Missing cells | 40 % |
| Duplicate rows | 20 % |
| Invalid coordinates (outside ±90° / ±180°) | 15 % |
| Invalid or unreadable timestamps | 15 % |
| Physically implausible values (for example 70 °C or −100 °C) | 10 % |

A dataset where 5 % of cells are missing and nothing else is wrong therefore scores 98. The score is a guide, not a
gate: the profile shows exactly which columns and rows caused each deduction.

## Simulated sensors

The live-stream demonstration uses simulated sensors named `SIM-…`. Each sits at the coordinates of a real station
and produces readings around that station's real monthly climate, with noise and occasional injected spikes so that
alerts can be demonstrated.

{{honest:Simulated readings are stored with `simulated: true`, labelled *(simulated sensor)* in every view, tagged on
any alert they cause, and excluded from analytics, model training and reports of observations. They exist to show the
pipeline working, not to describe the climate.}}

## Attribution

- Menne, M. J. et al. *Global Historical Climatology Network – Daily (GHCN-Daily)*, NOAA National Centers for
  Environmental Information.
- Ritchie, H., Rosado, P. and Roser, M. *CO₂ and Greenhouse Gas Emissions*, Our World in Data.
- Coastlines and country outlines on the globe and maps: Natural Earth (public domain).
""")

PERMS = [
    ("datasets:read", "See the dataset catalogue, profiles and logs", "Data Ingestion (read)", "✓", "✓"),
    ("data:explore", "Query observations by station, date and granularity", "Data Explorer, Geospatial", "✓", "✓"),
    ("data:export", "Download data as CSV, Excel or Parquet", "Explorer, dataset exports", "✓", "✓"),
    ("jobs:read", "See processing jobs and their results", "Big Data Processing (read)", "✓", "✓"),
    ("analytics:run", "Use analytics results in dashboards", "Overview, Monitoring", "✓", "✓"),
    ("ml:read", "See models, metrics and correlations", "Machine Learning (read)", "✓", "✓"),
    ("predictions:run", "Generate forecasts", "Predictions", "✓", "✓"),
    ("anomalies:read", "See detected anomalies", "Anomaly Detection", "✓", "✓"),
    ("anomalies:investigate", "Change an anomaly's review status and add notes", "Anomaly Detection", "✓", "✓"),
    ("reports:create", "Generate reports", "Reports", "✓", "✓"),
    ("reports:read", "Download reports from the archive", "Reports", "✓", "✓"),
    ("alerts:read", "See alerts and acknowledge them", "Alerts & Notifications", "✓", "✓"),
    ("alerts:personal", "Create personal alert rules", "Alert rules", "✓", "✓"),
    ("support:create", "Raise and follow own support tickets", "Support Center", "✓", "✓"),
    ("stream:read", "Receive the live sensor stream", "Climate Monitoring", "✓", "✓"),
    ("profile:manage", "Edit own profile, password, sessions, privacy", "Settings", "✓", "✓"),
    ("users:manage", "Create, edit, deactivate and erase users", "User Management", "", "✓"),
    ("roles:manage", "Change a user's role", "User Management", "", "✓"),
    ("datasets:manage", "Upload, delete and re-process datasets; browse HDFS", "Data Ingestion", "", "✓"),
    ("ingestion:configure", "Change ingestion settings and mappings", "Data Ingestion, Settings", "", "✓"),
    ("jobs:execute", "Run, cancel and retry MapReduce jobs", "Big Data Processing", "", "✓"),
    ("ml:manage", "Train, activate and schedule models", "Machine Learning", "", "✓"),
    ("alerts:configure", "Create global alert rules; see system alerts", "Alert rules", "", "✓"),
    ("monitoring:read", "See service health, performance and availability", "System Monitoring", "", "✓"),
    ("settings:manage", "Change system settings; schedule maintenance", "Settings → System", "", "✓"),
    ("support:manage", "Handle all tickets; internal notes", "Support Center", "", "✓"),
    ("stream:control", "Start and stop the stream; flush to HDFS", "Climate Monitoring", "", "✓"),
    ("backups:manage", "Create, verify and restore backups", "Settings → Backups", "", "✓"),
    ("audit:read", "Read the audit log", "System Monitoring", "", "✓"),
]

_rows = "\n".join(f"| `{p}` | {d} | {w} | {a} | {b} |" for p, d, w, a, b in PERMS)

ROLES = ("Roles and permissions",
 "Exactly what each role can do, and how the platform enforces it.",
 f"""
## Two roles, 29 permissions

EarthScape has two roles. **Analysts** hold 16 permissions: everything needed to explore, analyse, forecast, report
and raise alerts for themselves. **Administrators** hold all 29: the analyst set plus 13 that change data, the
system or other people's accounts.

| Permission | Allows | Where it shows | Analyst | Admin |
|---|---|---|---|---|
{_rows}

## How it is enforced

- **On the server, on every request.** Each API route declares the permission it needs. The check runs before the
  route does anything, and a missing permission returns *403 Forbidden*. The interface hiding a button is a
  convenience, not the protection.
- **Object-level rules** apply on top of permissions:
    - analysts see and reply to their own support tickets only, and never see internal notes;
    - personal alert rules and their alerts belong to their owner;
    - ingestion and job-failure alerts reach administrators only;
    - real-time pushes are sent only to the users entitled to them, so a notification never reaches a browser that
    could not have fetched it.
- **The role is checked again on each request,** from the database, not only from the token. A demoted or deactivated
  user loses access at their next request, and their sessions can be revoked at once.

## Safeguards for administrators

- An administrator cannot remove their own administrator role or deactivate themselves.
- The last active administrator cannot be demoted, deactivated or erased.
- Every administrative change is written to the audit log with who, what, when and from where.

## What analysts never see

The navigation hides Data Ingestion management, Big Data Processing controls, User Management, System Monitoring and
the System and Backups settings. The routes behind them also refuse analysts, so typing the address or calling the API
directly gives the same *403*, shown in the app as "You don't have permission to do that."

{{{{fig:{D}auth.png|Every request carries a short-lived access token; the server checks the token, the user's current role and the route's permission.|diagram}}}}
""")
