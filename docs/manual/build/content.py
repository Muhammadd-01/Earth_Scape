"""Chapters of the EarthScape platform manual: (title, lead paragraph, markdown).

Markup extras: {{fig:path|caption|size}} (size: full, half, phone, diagram), {{note:..}} {{tip:..}} {{honest:..}}
{{warn:..}} callouts, {{swatches}} for the palette. Existing docs are pulled in with include() so the manual stays
consistent with them.
"""
from pathlib import Path

from includes import include

GLOBE = (Path(__file__).resolve().parent / "globe.png").as_uri()

COVER = f"""<section class="cover">
  <div class="stars"></div>
  <div class="sun"></div>
  <div class="orbit"></div>
  <img class="globe" src="{GLOBE}" alt="">
  <div class="brand"><div class="mark"></div><div><b>Earth<span>Scape</span></b><small>CLIMATE AGENCY</small></div></div>
  <div class="kicker">Platform documentation · Version 1.0</div>
  <h1>Climate Intelligence <span>Platform</span></h1>
  <div class="sub">The complete guide to EarthScape: how to use every module, and how the platform is built,
  secured, operated and tested, from Hadoop and Kafka to machine-learning forecasts.</div>
  <div class="chips"><span>Hadoop · HDFS · YARN</span><span>Kafka streaming</span><span>MongoDB</span>
  <span>Machine learning</span><span>FastAPI</span><span>React</span><span>Role-based security</span></div>
  <div class="tag">Understanding Climate. Predicting Tomorrow.</div>
  <svg class="dunes" viewBox="0 0 210 62" preserveAspectRatio="none" xmlns="http://www.w3.org/2000/svg">
    <path d="M0 30 C 30 18, 55 34, 85 26 S 140 12, 170 22 S 200 30, 210 24 L210 62 L0 62Z" fill="#0E4C7A" opacity=".55"/>
    <path d="M0 40 C 35 28, 60 44, 95 36 S 150 24, 180 34 S 205 38, 210 36 L210 62 L0 62Z" fill="#C9A36A"/>
    <path d="M0 46 C 40 38, 70 52, 110 44 S 160 36, 210 44 L210 62 L0 62Z" fill="#E3CFA4"/>
  </svg>
  <div class="meta"><div><b>EarthScape Climate Agency</b><br>Big-data climate analytics platform</div>
  <div style="text-align:right"><b>December 2026</b><br>Page 1</div></div>
</section>"""

S = "screens/"
D = "diagrams/"

CHAPTERS = [
# ------------------------------------------------------------------ 1
("Executive summary",
 "What EarthScape is, what it does, and what is true about it today.",
 f"""
EarthScape is a climate intelligence platform built for the EarthScape Climate Agency. It collects climate data from
weather stations, satellite-style gridded products and sensor streams, stores it in a Hadoop data lake, processes it
with MapReduce on YARN, and turns it into dashboards, maps, forecasts, anomaly reviews, alerts and reports for two
kinds of users: **climate analysts** and **administrators**.

## What the platform does

| Area | What users get |
|---|---|
| Data collection | Upload CSV, JSON, GeoJSON, Excel, Parquet, NetCDF and GeoTIFF files with automatic profiling and a quality score; stream sensor readings through Kafka |
| Storage | A partitioned HDFS data lake (`raw`, `processed`, `analytics`, `models`, `reports`, `backups`) and MongoDB as the fast query store |
| Processing | Five Hadoop Streaming MapReduce jobs on YARN: temperature, precipitation, climate trends, data quality and greenhouse gases |
| Analytics | Interactive dashboards, a data explorer, a map with real station coordinates, correlations and a realistic sun-lit globe |
| Machine learning | Per-station temperature forecasts with calibrated 95 % intervals, three-method anomaly detection, correlation analysis and a "hot month" indicator |
| Operations | Threshold and event alerts with themed notifications, PDF/Excel/CSV/Parquet reports, a support desk, system monitoring with measured availability |
| Security | Role-based access on every API route, rotating sessions, encryption in transit and for restricted data, audit trail, privacy controls |

## Key facts at the time of writing

- **Real data.** 274,973 rows from NOAA GHCN-Daily (11 stations on six continents, 1970 to 2026) and the Our World in
  Data CO₂ dataset. Simulated sensor data exists only for the live-stream demonstration and is labelled everywhere.
- **Real big-data infrastructure.** Hadoop 3.4.3 (HDFS + YARN) and Kafka 3.9.1 run in WSL 2; every MapReduce job in
  the dashboards ran as a YARN application.
- **Forecast quality.** All 11 station models beat the seasonal-naive baseline by 16 to 40 %, and their 95 % intervals
  contain 92 to 98 % of backtest outcomes. Typical error is 0.5 to 2.5 °C on a monthly mean, which is what monthly
  weather noise allows.
- **Production-style deployment.** An Apache HTTPS gateway balances two API instances with leader election and
  failover (36 of 36 requests succeeded while the leader was killed).
- **Quality.** 100 backend tests and 23 frontend tests pass; all 20 functional and 12 non-functional requirements are
  implemented (chapter 22).

{{{{honest:EarthScape never invents data. Missing values show as "—", unmeasured services show as *unavailable*,
anomalies are *candidates for review*, and the impact model does **not** claim to predict floods, droughts or other
hazards, because no labelled hazard data exists. Impala and Tableau Desktop are not installed: DDL templates and
Tableau-ready exports are provided instead.}}}}

{{{{fig:{S}overview.png|The Overview page: live indicators, the sun-lit globe with the stations, and the navigation in its floating, rounded sidebar.}}}}

## Who should read what

Part I (chapters 3 to 10) is the user guide, written for analysts and administrators, with a screenshot of every page.
Part II (chapters 11 to 23) is the technical reference: architecture, data, processing, machine learning, database,
security, API, installation, testing, requirements and assumptions.
"""),

# ------------------------------------------------------------------ 2
("Introduction and scope",
 "The agency's problem, the objectives of the platform and the boundaries of this release.",
 """
## Background

The EarthScape Climate Agency monitors climate conditions and advises on climate risk. Its data comes from many
places: decades of weather-station records, gridded satellite and reanalysis products, emission inventories and
sensor networks. Each arrives in its own format and at its own pace, from monthly bulk files to readings every few
seconds. Before this platform, combining them meant manual spreadsheets, scripts that only one person could run, and
results nobody could reproduce.

## Problem statement

The agency needs one platform that can:

1. ingest large and varied climate datasets, historical and real time, with their quality checked on the way in;
2. store them durably at scale and process them in parallel;
3. find trends, anomalies and correlations, and forecast what comes next with honest uncertainty;
4. present all of it in dashboards that analysts can explore without writing code;
5. alert the right people when a threshold is crossed or a job fails;
6. stay secure, private, monitored and available.

## Objectives

| # | Objective | Where it is met |
|---|---|---|
| O1 | Centralise climate data in a scalable, partitioned store | HDFS data lake (chapter 12) |
| O2 | Process data in parallel with Hadoop | MapReduce on YARN (chapter 14) |
| O3 | Integrate real-time streams with batch data | Kafka pipeline (chapter 14) |
| O4 | Produce forecasts, anomaly detection and correlations | Machine learning (chapter 15) |
| O5 | Give analysts interactive, customisable dashboards | Part I |
| O6 | Notify users of important events in real time | Alerts and notifications (chapter 7) |
| O7 | Protect data and access | Security and privacy (chapter 17) |
| O8 | Measure performance and availability | System monitoring (chapter 8) |

## Scope of this release

**In scope:** every functional requirement F1 to F20 and non-functional requirement N1 to N12 of the specification,
the specified software (Hadoop, HDFS, MongoDB, Jupyter, R, Apache server), Kafka for streaming, documentation and a
recorded walkthrough video.

**Out of scope:** a multi-node production cluster (the single-node cluster scales by configuration), hazard prediction
without labelled hazard data, multispectral satellite scene processing, multi-factor authentication, and installation
of Impala and Tableau Desktop (templates and exports are provided).

## Stakeholders and roles

| Stakeholder | Interest | Role in the platform |
|---|---|---|
| Climate analysts | Explore data, forecast, review anomalies, report | **Analyst**: 16 permissions |
| Data and platform administrators | Load data, run jobs, train models, manage users, keep the system healthy | **Administrator**: all 29 permissions |
| Agency management | Reliable briefings and alerts | Consumers of reports and alerts |
| Data providers | Correct attribution | Attribution kept on every dataset and report |

Self-registration always creates an Analyst. Administrators are created by another administrator.
"""),

# ------------------------------------------------------------------ 3
("Getting started",
 "Signing in, finding your way around the interface, searching, switching theme and using EarthScape on a phone.",
 f"""
## Signing in

Open the application in a browser. In development it is served at `http://localhost:5173`; behind the production
gateway at `https://localhost:8443`. The sign-in page shows the platform's purpose next to a live globe.

{{{{fig:{S}login.png|Sign-in page. The globe on the left is rendered in the browser and lit by the real position of the sun.}}}}

1. Enter your **Email** and **Password**. The eye button shows the password while you type.
2. Tick **Keep me signed in** to stay signed in for 7 days; otherwise the session lasts one day.
3. Select **Sign in**.

After five wrong passwords in a row the account is locked for 15 minutes. The message is the same for an unknown email
and a wrong password, so nobody can use the form to discover who has an account.

{{{{tip:**Forgot password?** sends a single-use link that is valid for 30 minutes. Using it signs the account out
everywhere else. In development the email is written to `backend/var/outbox/` instead of being sent.}}}}

## Registering as an analyst

**Register as an analyst** opens the registration form. A password needs at least 10 characters with an upper-case
letter, a lower-case letter, a digit and a symbol; the form checks this as you type and the server checks it again.
You must accept the **privacy notice** before the account is created, and the platform records which version you
accepted.

{{{{fig2:{S}register.png|{S}privacy.png|Registration (left): the privacy notice must be accepted. The notice itself (right) says what is collected, why, how long it is kept and your rights; it is public, so it can be read before signing up.}}}}



## The workspace

After signing in you see the workspace. It has three floating, rounded panels on a deep-sea background:

- **The sidebar** (left) groups the pages into Intelligence, Data Platform, Analytics, Operations and Administration.
  Pages your role cannot use are not shown. The button at the top of the header collapses the sidebar to icons, and
  the choice is saved to your profile.
- **The header** holds global search, the **Live** connection indicator, the theme switch, the notification bell and
  the user menu.
- **The content area** shows the page, with breadcrumbs at the top and a thin sun-coloured progress bar that fills as
  you scroll.

Every container has rounded corners and reacts to the pointer: cards lift slightly, gain a sun-coloured edge and show
a soft light that follows the mouse. Buttons ripple from the point you press. Pages fade and slide in when you open
them, and cards further down rise into view as you scroll.

## Global search

Press **Ctrl K** (or click the search box) and type at least two letters. Results cover datasets, stations, reports
and models; pick one to open it.

{{{{fig:{S}search.png|Global search: typing "Bei" finds the Beijing station.}}}}

## Dark and light themes

The sun / moon button in the header switches theme. The new theme spreads from the button as a growing circle until it
covers the screen; browsers without that capability fade between the themes, and if your system asks for reduced
motion the switch is instant. Your choice is saved to your profile and follows you to other devices.

## The Live indicator

**Live** (green) means the WebSocket connection is open: stream readings, job progress and notifications arrive
without reloading. If the connection drops it reconnects by itself, waiting a little longer each time.

## Using EarthScape on a phone

The interface adapts to small screens. The sidebar becomes a slide-in menu opened from the menu button, cards stack
in one column and tables scroll sideways.

{{{{fig:{S}mobile_pair.png|EarthScape on a phone: the Overview (left) and the slide-in navigation menu (right).|phone}}}}

## Staying signed in safely

If you leave EarthScape idle for 30 minutes (the administrator can change this), it signs you out to protect the data
on screen. One minute before, a notification warns you; moving the mouse or pressing a key keeps you signed in.
Activity in any EarthScape tab counts for all of them.
"""),

# ------------------------------------------------------------------ 4
("Intelligence pages",
 "Overview, Climate Monitoring, Data Explorer and Geospatial Analytics: the pages analysts use every day.",
 f"""
## Overview

The Overview is the home page. Every number on it is computed from stored data or from MapReduce outputs; nothing is
typed in by hand.

The hero panel shows the platform in four figures (stations, records, years covered and anomalies) and the
interactive globe. The globe is drawn pixel by pixel in the browser: oceans, land coloured by climate zone, Arctic sea
ice, a specular glint where the sun reflects on water, an atmosphere at the edge, and day and night computed from the
**real position of the sun** at the current time. Each station is a marker at its real coordinates, coloured by its
mean temperature. Drag to rotate, use the buttons to zoom, and click a marker to open the station.

Below the hero, indicator cards show datasets, records, active data sources and the average temperature of the last
12 months, followed by anomalies, active processing jobs, models and open alerts. Use the station selector at the top
right to focus the whole page on one station.

{{{{fig2:{S}overview_charts.png|{S}overview_more.png|Overview charts. Left: temperature anomaly by year, anomaly distribution, precipitation and regional comparison, each naming the job that produced it. Right: the monthly temperature heatmap and ingestion activity.}}}}

The small **source** line under each chart names the job that produced it and where it ran: **Hadoop · YARN**, or
**Local runner · not distributed** if an administrator ran it without the cluster.



## Climate Monitoring

Climate Monitoring shows the live sensor feed. Readings travel from Kafka through the consumer and reach your browser
over the WebSocket within a second. The cards at the top show the event rate and the latest values; below are a live
chart per metric and the event table.

{{{{fig:{S}monitoring.png|Climate Monitoring with the stream idle. Administrators start the simulator from the control panel on the right.}}}}

- **Pause** freezes the view without stopping the stream.
- Filter by sensor to follow one station.
- Administrators can **Start** or **Stop** the sensor simulator and choose its interval, and **Stop & flush** writes
  buffered events to HDFS immediately.

{{{{honest:Readings from sensors named `SIM-…` come from the simulator and are always labelled *(simulated sensor)*. They
are placed at real station coordinates and drawn around each station's real monthly climate, but they are not
observations, and they are excluded from analytics and model training.}}}}

## Data Explorer

The Data Explorer answers questions such as "how has the yearly mean temperature changed at these stations?" without
writing code. The aggregation runs in MongoDB over every stored daily record.

1. Choose one or more **Stations** from the rounded multi-select. Each chosen station appears as a chip; the cross on
   a chip removes it, and the filter box at the top of the list narrows long lists.
2. Set **From** and **To** dates, a **Granularity** (day, month or year) and a **Metric**.
3. Switch between **Chart** and **Table**, and download the result with **CSV**.

{{{{fig2:{S}explorer_stations.png|{S}explorer.png|Data Explorer. Left: choosing stations; tick boxes show the selection and chips can be removed directly. Right: annual mean temperature for four stations, 2000 to 2026.}}}}



## Geospatial Analytics

The map shows every station at the coordinates from its source data, coloured by the selected metric. Three layers can
be switched on and off: weather stations, high-severity anomalies, and simulated stream sensors. Filter by metric,
region and dates, and click a station to see its values. The list on the right ranks the stations.

{{{{fig:{S}geo.png|Geospatial Analytics: stations coloured by mean temperature on an interactive map.}}}}

{{{{note:EarthScape never generates coordinates. Rows without valid coordinates are kept in the database but left off the
map, and the ingestion log counts them.}}}}
"""),

# ------------------------------------------------------------------ 5
("Data platform",
 "Loading datasets into the HDFS data lake and running Hadoop MapReduce jobs on YARN (administrators).",
 f"""
## Data Ingestion

Data Ingestion is where data enters the platform. The banner at the top reports the storage backend
(**Hadoop Distributed File System via WebHDFS**), its health and its capacity. There are three tabs.

{{{{fig:{S}ingestion.png|Data Ingestion: the dataset catalogue with record counts, quality scores and status.}}}}

### Datasets

The catalogue lists every dataset with its category, format, record count, quality score and status. Open one to see:

- its **profile**: column types, missing values, duplicates, invalid coordinates and timestamps, outliers;
- a **preview** of the first rows;
- the **ingestion log**, step by step;
- its **SHA-256 checksum** and a **Verify checksum** button that re-reads the stored copy from HDFS and compares it;
- **exports** in CSV, Excel and Parquet.

### Upload & validate

1. Drop a file: CSV, JSON, GeoJSON, Excel, Parquet, NetCDF (version 3 or 4) or GeoTIFF.
2. EarthScape checks that the content matches the extension (a renamed file is refused), profiles it and gives a
   quality score.
3. Review the suggested **column mapping** (date, station, latitude, longitude, temperature, precipitation and so on)
   and the temperature unit; °F and K are converted to °C.
4. Tick **simulated** if the data is not real observations, and **restricted** if it must be encrypted.
5. **Commit**. Progress is shown until the dataset is *ready*.

On commit the original file is stored unchanged, the rows are normalised, written to HDFS in
`source=/region=/year=` partitions, verified by checksum, and loaded into MongoDB for fast queries.

{{{{tip:If an upload fails, open the dataset and read its ingestion log. The usual causes are a file whose content does
not match its extension, no date column, or no valid coordinates.}}}}

### HDFS browser

Browse the `/earthscape` tree, download files and, with confirmation, delete them.

## Big Data Processing

This page runs the five MapReduce jobs. The **YARN** banner shows the ResourceManager state, active NodeManagers,
running applications and available memory.

{{{{fig:{S}processing.png|Big Data Processing: one card per MapReduce job, and the job history with engine, input size, duration and status.}}}}

| Job | What it computes |
|---|---|
| Temperature Analysis | Means, minima and maxima by station, year, month and region |
| Precipitation Analysis | Totals, wet days and maximum daily rainfall by station, season and region |
| Climate Trend Analysis | Annual means, anomalies against 1991–2020, warming trend in °C per decade |
| Data Quality Analysis | Missing, invalid, duplicate and implausible values per station |
| Greenhouse Gas Analysis | Emissions by year, gas, country, continent and sector |

To run a job:

1. Choose the input datasets and the engine. **Auto** uses Hadoop when HDFS and YARN are both reachable.
2. Select **Run job**. Map and reduce progress update live.
3. Open the run to see its counters, results, logs and the link to the YARN application. **Cancel** and **Retry** are
   available while it matters.

Results feed the Overview charts, the Machine Learning page and the reports as soon as a job succeeds.
"""),

# ------------------------------------------------------------------ 6
("Analytics pages",
 "Machine Learning, Predictions and Anomaly Detection: models, forecasts and candidate anomalies.",
 f"""
## Machine Learning

The **Model registry** lists every model version with its type, scope, algorithm, key metrics and status.

{{{{fig2:{S}ml.png|{S}ml_autorefresh.png|Machine Learning. Left: the model registry, one temperature model per station plus the anomaly, correlation and impact models. Right: auto-refresh decisions, with why each challenger was promoted or the champion kept.}}}}

Other tabs:

- **Training** (administrators) starts a training run for a station's trend model, anomaly detection, correlation or
  the impact indicator. Progress appears live, and a failed run records its error.
- **Correlation** shows the correlation matrix between temperature, precipitation and diurnal range anomalies, the
  per-station results, and temperature against world CO₂ emissions, with the reminder that correlation is not
  causation.
- **Impact indicator** shows the "hot month" classifier with its metrics and limitations.
- **Auto-refresh** shows the scheduled champion/challenger retraining and every decision it made.



An administrator can **Activate** an earlier version to roll back.

## Predictions

1. Choose a **Station model** and a **Horizon** (1 to 120 months).
2. Select **Generate forecast**.

The chart shows the observed monthly means, the forecast and its **95 % interval**. The accuracy panel compares the
model with two baselines (seasonal naive and 30-year climatology) on the same rolling-origin backtest, and shows how
the error grows with lead time. The table lists each forecast month with its interval.

{{{{fig2:{S}predictions.png|{S}predictions_more.png|Predictions. Left: a 24-month forecast for Moscow with its 95 % interval and the accuracy panel. Right: error by lead time and the forecast table.}}}}



{{{{honest:Monthly temperature includes weather noise that no model can forecast months ahead. Expect errors of about 0.5
to 2.5 °C. Check the comparison with the baselines before using a forecast: for Los Angeles, New Delhi and São Paulo
the model is no better than the 30-year climatology, and the page says so.}}}}

## Anomaly Detection

Three independent methods flag unusual days: a z-score against the day-of-year climate, extreme rainfall percentiles,
and an Isolation Forest. The page shows totals by severity, a chart by year and a filterable list.

{{{{fig:{S}anomalies.png|Anomaly Detection: 1,749 candidates by year and severity, and the stations with the most detections.}}}}

Open an anomaly to read its plain-language explanation (for example, "daily mean temperature was 9.8 °C above the
15 July climatological mean") and set its review status: **new → investigating → confirmed** or **dismissed**, with a
note. There is no labelled ground truth, so detections are candidates for an analyst's judgement, not confirmed
events.
"""),

# ------------------------------------------------------------------ 7
("Alerts, notifications, reports and support",
 "How EarthScape tells you what matters, and how you share results and get help.",
 f"""
## Alerts

The **Alerts** tab lists alerts with their number, title, category, severity, status, occurrences and when they were
last seen. Filter by status (open, acknowledged, resolved, all), by severity, or search by title.

{{{{fig:{S}alerts.png|Alerts. Simulated-sensor alerts carry a "from simulated data" tag.}}}}

- **Acknowledge** tells colleagues you are on it; **Resolve** closes the alert; **Reopen** brings it back.
- A condition that keeps triggering updates one alert and increases its *occurrences* count instead of creating
  duplicates.
- After an alert is resolved, the rule's **cooldown** stops it from re-alerting straight away.

Alerts come from four sources: threshold rules on stream readings, new high-severity anomalies, failed processing jobs
and failed ingestions. The last two are visible to administrators only.

## Alert rules

The **Alert rules** tab lists rules. Select **New rule** to create one:

| Field | Meaning |
|---|---|
| Name, Description | How the alert is titled and explained |
| Metric | Mean, maximum or minimum temperature, precipitation, humidity, wind, pressure, detected anomaly, job failure or ingestion failure |
| Operator, Threshold | Greater than, less than, at least, at most, or outside a range |
| Station | One station, or all stations |
| Severity | low, medium, high or critical |
| Cooldown | Minutes before a resolved alert may fire again |
| Scope | **Personal** (only you are notified) or **Global** (everyone; administrators only) |

{{{{fig2:{S}alert_rules.png|{S}alert_rule_form.png|Left: alert rules with their conditions, scope, severity and cooldown. Right: creating a rule; the rounded dropdown springs open and ticks the current choice.}}}}



**Test** evaluates a rule against the latest real observation and tells you whether it would fire, without raising an
alert.

## Notifications

Every alert reaches the people entitled to it in two ways:

1. a **notification card** slides in at the **top right** of the screen, in the site's colours;
2. the **bell** in the header counts unread notifications and lists them.

{{{{fig:{S}toasts.png|Notification cards, top right. Each severity has its own colour, label and icon; the bar at the bottom shows how long the card stays.|full}}}}

| Kind | Colour | Stays on screen |
|---|---|---|
| Critical alert | Coral with a sunset edge, pulsing icon | 12 seconds |
| High alert | Sunset orange | 9 seconds |
| Medium alert | Sun gold | 7 seconds |
| Low alert | Sand | 6 seconds |
| Error | Coral | 7 seconds |
| Warning | Orange | 6.5 seconds |
| Success | Green | 4.5 seconds |
| Information | Sky blue | 5 seconds |

Hovering over a card pauses its timer; the cross dismisses it. At most four cards are shown at once, and an identical
message arriving twice within five seconds is shown once.

{{{{fig:{S}notifications.png|The notification centre under the bell. Mark one or all as read, or open the alerts centre.}}}}

{{{{fig:{D}notifications.png|How an alert reaches a user, and how errors are translated before display.|diagram}}}}

### Messages you will never see

EarthScape never shows code, stack traces or internal error text. Every message passes through one translator:

- a message written for people, such as "Email already registered", is shown as it is;
- a server failure becomes "Something went wrong. Please try again in a moment.";
- a lost connection becomes "We couldn't reach the EarthScape server. Check your connection and try again.";
- missing permission, a missing item, too many attempts and invalid form fields each get their own plain sentence;
- if a page itself fails, only that page shows a friendly panel with **Try again**; the rest of the app keeps working.

Choose which notifications you receive in **Settings → Notifications** (in-app on or off, minimum severity, muted
categories).

## Reports

Reports turn data into documents you can share.

1. Choose a **Report type**: climate trends, temperature, precipitation, anomalies, predictions, data quality,
   emissions, and (administrators only) processing and ingestion.
2. Choose a **Format**: PDF, Excel, CSV, JSON or Parquet.
3. Optionally give a title, a date range and stations, then **Generate & download**.

{{{{fig:{S}reports.png|Reports: the generator on the left and the archive on the right.}}}}

Every report lists its data sources, methodology and limitations. Reports are kept in the archive (and in HDFS
`/earthscape/reports`) to download again or delete.

## Support Center

Raise a ticket with a subject, category (technical issue, data request, feature request, account, other), priority
and description, then follow the conversation. Staff can change status, priority and assignee, and add internal notes
that analysts never see. Analysts only see their own tickets.

{{{{fig:{S}support.png|Support Center: ticket counts by status and the ticket list.}}}}
"""),

# ------------------------------------------------------------------ 8
("Administration",
 "System Monitoring, User Management and Settings (administrators).",
 f"""
## System Monitoring

System Monitoring shows the platform's health from measurements only. Anything that cannot be measured shows
*unavailable*, never an estimate.

{{{{fig:{S}system.png|Service health: API, MongoDB, HDFS, YARN, Kafka and Impala (reported honestly as not installed), with CPU, memory, disk and process figures.}}}}

| Tab | What it shows |
|---|---|
| Service health | Status and response of each service, host CPU, memory and disk, HDFS and YARN details, MongoDB and streaming figures |
| Availability | Measured availability against the 99 % target, per day, with incidents and announced maintenance |
| Instances | Each backend instance, its heartbeat, and which one is the leader |
| Performance | Request rate, average and 95th-percentile latency, errors and the slowest routes |
| Job history | Every processing job with its engine and duration |
| System events | Captured warnings and errors |
| Audit log | Every change made by a signed-in user |

{{{{fig2:{S}system_availability.png|{S}system_instances.png|Left: availability computed from health snapshots written every minute by every instance, with announced maintenance excluded. Right: two backend instances behind the load balancer; the leader runs the scheduler and the Kafka consumer.}}}}



{{{{honest:Availability is **measured**, not claimed. A few days of development operation are not evidence of long-term
99 % uptime, and the page shows only the period it has measured.}}}}

## User Management

Create users with an invitation or a password, and search and filter the list. Open a user to change their role,
force a secure credential reset, revoke all their sessions, deactivate or reactivate them, **Erase personal data**,
and see their sign-ins and activity. The **Permissions** tab shows the role matrix.

{{{{fig:{S}users.png|User Management.}}}}

Administrators cannot demote or deactivate themselves, and the last administrator cannot be erased.

## Settings

| Tab | Who | What |
|---|---|---|
| Profile | everyone | Name, organisation, job title, theme |
| Security | everyone | Change password, active sessions (revoke any), sign-in history |
| Notifications | everyone | In-app notifications, minimum severity, muted categories |
| Privacy | everyone | The notice you accepted, **Download my data** (JSON), **Erase my account** |
| System | administrators | Processing, streaming, machine learning (including the refresh schedule), alerts, retention, maintenance announcements, application |
| Backups | administrators | Create, verify and restore encrypted backups |

{{{{fig:{S}settings.png|Settings: profile and appearance.}}}}

{{{{fig2:{S}settings_privacy.png|{S}settings_system.png|Settings. Left: privacy, with the accepted notice, data export and account erasure. Right: system settings for processing, machine learning with the scheduled refresh, streaming and alerts.}}}}



### Announcing maintenance

In **Settings → System → Maintenance**, schedule a window at least 24 hours ahead with a title and message. Every user
is notified, a banner appears in the app, a reminder goes out before it starts, and the window is excluded from the
availability figures. Cancelling it notifies everyone too.
"""),

# ------------------------------------------------------------------ 9
("Interface design system",
 "The colours, shapes, motion and accessibility rules behind EarthScape's interface.",
 f"""
## Colour: deep sea, sand and sun

The palette follows the **60-30-10 rule**. Deep-sea blues cover about 60 % of the screen (backgrounds and panels),
sand covers about 30 % (text, borders, secondary surfaces), and the sun colours mark the remaining 10 %: primary
buttons, the active page, highlights and focus.

{{{{swatches}}}}

Semantic colours are used only for meaning: green for success, orange for warnings, coral for critical states and
sky blue for information. Charts use an 11-colour series palette tuned for both themes.

## Shape

Everything is rounded, to feel calm and modern:

| Element | Radius |
|---|---|
| Workspace panels (sidebar, header, content) | 28 px, floating with a gap and shadow |
| Cards and containers | 24 px |
| Dropdown lists, notification cards | 16 to 20 px |
| Inputs, buttons, navigation items | 14 px |
| Search box, header buttons, chips, badges | fully round |

All dropdowns use the same rounded, animated component. It has full keyboard support: arrow keys move, Enter selects,
Escape closes, and typing a letter jumps to the first matching option. The list is drawn above everything else so a
card never clips it.

## Motion

Motion explains what is happening; it is never decoration for its own sake.

| Where | What moves |
|---|---|
| Page change | The page fades in, slides up and comes into focus from a slight blur |
| Scrolling | Cards rise into view the first time they appear; a progress bar fills along the top |
| Hover | Cards lift, gain a sun edge and a soft light that follows the pointer; icons in the menu wiggle |
| Press | A ripple spreads from the point you clicked |
| Numbers | Indicators count up; headings type themselves out |
| Dropdowns, menus, modals | Spring open from where they were triggered; close buttons turn |
| Notifications | Slide in from the right; the icon pops; a bar shows the remaining time |
| Theme switch | The new theme grows as a circle from the switch |
| Globe | Turns slowly, eases to a station you pick, and pauses while you drag |

If the operating system asks for **reduced motion**, these effects are switched off or shortened.

## Light theme

The light theme swaps deep sea for warm sand backgrounds and keeps the sun accents, so it reads like the same product.

{{{{fig2:{S}overview_light.png|{S}predictions_light.png|The light theme: Overview (left) and Predictions (right). Warm sand replaces deep sea and the charts recolour to keep their contrast.}}}}



## Accessibility

- Text meets WCAG AA contrast in both themes; colour is never the only signal (badges also carry words).
- Every control has a visible focus ring and works from the keyboard; a **Skip to content** link comes first.
- Form fields have labels, errors are announced, and dialogs trap focus and close with Escape.
- Live regions announce notifications to screen readers.
"""),

# ------------------------------------------------------------------ 10
("System architecture",
 "The components of EarthScape, how they connect, and the technologies behind them.",
 f"""
## Overview

EarthScape has four layers. Browsers talk only to the **Apache HTTPS gateway**. The gateway balances requests and
WebSocket connections across two identical **FastAPI** instances. The instances share **MongoDB** for operational data
and coordinate through it. Large files and batch processing live in **Hadoop** (HDFS and YARN), and real-time events
flow through **Kafka**.

{{{{fig:{D}architecture.png|System architecture.|diagram}}}}

## Technology stack

| Layer | Technology | Why |
|---|---|---|
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, Framer Motion, TanStack Query, Recharts, Leaflet, d3-geo | Typed, fast, accessible single-page app with rich charts, maps and motion |
| Gateway | Apache HTTP Server 2.4 (mod_ssl, mod_proxy_balancer, mod_proxy_hcheck, mod_proxy_wstunnel) | TLS termination, load balancing with health checks, WebSocket balancing |
| API | Python 3.14, FastAPI, Pydantic, Motor | Asynchronous, validated, self-documenting API |
| Operational store | MongoDB 8.2 | Flexible documents for datasets, results and models; indexes for fast queries |
| Data lake | Hadoop 3.4.3 HDFS via WebHDFS | Durable partitioned storage at scale |
| Batch processing | YARN with Hadoop Streaming (Python mappers and reducers) | Parallel processing across containers |
| Streaming | Kafka 3.9.1 (KRaft), aiokafka | Ordered, durable event stream |
| Machine learning | scikit-learn, pandas, NumPy, statsmodels-style methods | Transparent, reproducible models, no paid AI service |
| Analysis tools | Jupyter notebook, R 4.6.2 | Independent analysis and cross-checking |
| Reports | ReportLab, openpyxl, pyarrow | PDF, Excel and Parquet output |

## Context

{{{{fig:{D}context.png|Context diagram: the platform, its users and the external systems it exchanges data with.|diagram}}}}

## Data flows

{{{{fig:{D}dfd1.png|Level-1 data-flow diagram: seven processes and the data stores they read and write.|diagram}}}}

## Use cases

{{{{fig:{D}use_cases.png|Use cases by role.|diagram}}}}

## Running more than one instance

Each API instance is stateless. Singleton work runs on one instance only:

- **Leader election.** Instances compete for a lease in the `cluster_locks` collection and renew it with a heartbeat.
  The leader runs the scheduler (backups, retention, model refresh) and the Kafka consumer. If it stops, another
  instance takes the lease within about 20 seconds.
- **Event relay.** Real-time events are written to a capped `event_bus` collection that every instance tails, so a
  notification raised on one instance reaches sockets connected to the other.
- **Forwarding.** Stream controls are forwarded to the leader, and followers report the leader's stream status.

Adding a third instance means starting it and adding one `BalancerMember` line to the gateway.
"""),

# ------------------------------------------------------------------ 11
("Data ingestion and storage",
 "How data enters EarthScape, how it is validated, and how it is laid out in HDFS and MongoDB.",
 f"""
{{{{fig:{D}ingestion.png|The ingestion pipeline, from upload to a ready dataset.|diagram}}}}

{include("DATA_PROCESSING_WORKFLOW.md", drop_sections=("3. Hadoop", "4. Streaming", "5. Serving"))}

## HDFS layout

```
/earthscape
├── raw/
│   ├── weather/original/<dataset_id>/<file>              original upload, checksum-verified
│   ├── weather/source=<slug>/region=<region>/year=<yyyy>/part-<dataset_id>.csv
│   ├── emissions/source=<slug>/data-<dataset_id>.csv
│   └── sensors/simulated|live/date=<yyyy-mm-dd>/events-<ts>.jsonl
├── secure/                                              restricted datasets, Fernet-encrypted (.enc)
├── processed/temperature|precipitation|emissions/<job>-<id>/part-NNNNN
├── analytics/trends|quality/<job>-<id>/part-NNNNN
├── models/<model_type>/<scope>/v<N>.joblib
└── predictions/  reports/  backups/<name>/  jobs/
```

The `source=/region=/year=` partitions let a job read only the years and regions it needs, and keep each file small
enough to process quickly. Small files are combined into 128 MB input splits when a job runs (chapter 14).
"""),

# ------------------------------------------------------------------ 12
("Big data processing and streaming",
 "Hadoop MapReduce on YARN for batch analytics, and Kafka for real-time sensor events.",
 f"""
## MapReduce on YARN

{{{{fig:{D}mapreduce.png|Running a MapReduce job, from the Processing page to the dashboards.|diagram}}}}

{include("DATA_PROCESSING_WORKFLOW.md", drop_sections=("1. Acquisition", "2. Ingestion", "4. Streaming", "5. Serving"))}

## Real-time streaming

{{{{fig:{D}streaming.png|The streaming pipeline. Only the leader instance consumes, so each event is processed once.|diagram}}}}

{include("DATA_PROCESSING_WORKFLOW.md", drop_sections=("1. Acquisition", "2. Ingestion", "3. Hadoop"))}
"""),

# ------------------------------------------------------------------ 13
("Machine learning",
 "Forecasting, anomaly detection, correlation and the impact indicator: methods, results and honest limits.",
 f"""
{{{{fig:{D}ml_lifecycle.png|The machine-learning lifecycle, including the scheduled champion/challenger refresh.|diagram}}}}

{include("MACHINE_LEARNING_DOCUMENTATION.md")}
"""),

# ------------------------------------------------------------------ 14
("Database design",
 "The MongoDB collections, how they relate, and why they are designed this way.",
 f"""
{{{{fig:{D}data_model.png|The main collections and their relationships.|diagram}}}}

{include("DATABASE_DESIGN.md", drop_sections=("Entity relationships",), drop_columns=("Docs",))}
"""),

# ------------------------------------------------------------------ 15
("Security and privacy",
 "Authentication, authorisation, data protection, HTTP hardening, audit and the residual risks.",
 f"""
{{{{fig:{D}auth.png|Sign-in and token refresh. Access tokens live only in memory; the refresh cookie rotates on every use.|diagram}}}}

{include("SECURITY_DOCUMENTATION.md")}
"""),

# ------------------------------------------------------------------ 16
("API reference",
 "How to call the EarthScape API, and the permission required by every route.",
 f"""
## Conventions

- **Base path:** `/api`. All requests and responses are JSON unless a file is uploaded or downloaded.
- **Authentication:** `Authorization: Bearer <access token>`, from `POST /api/auth/login` (15 minutes). The refresh
  token is an httpOnly cookie rotated by `POST /api/auth/refresh`.
- **Errors:** `{{"detail": "message", "errors": [{{"field": "...", "message": "..."}}]}}` with the usual status codes
  (400, 401, 403, 404, 409, 413, 422, 423, 429, 5xx).
- **WebSocket:** `GET /ws?token=<access token>`, with channels `stream`, `jobs`, `notifications` and `system`.
- **Interactive docs:** `/docs` on an instance in development; switched off in production unless enabled.

## Routes by group

The tables below are generated from the running application (125 operations). *public* routes need no token;
*authenticated* routes need any signed-in user (object-level checks may still apply).

<div class="api-cols" markdown="1">

{"## admin" + include("API_DOCUMENTATION.md", drop_columns=("Description",)).split("## admin", 1)[1]}

</div>
"""),

# ------------------------------------------------------------------ 17
("Installation, deployment and operations",
 "Setting EarthScape up on a development machine, running it behind the gateway, and keeping it healthy.",
 f"""
{include("INSTALLATION_GUIDE.md")}

{include("DEPLOYMENT_GUIDE.md", drop_sections=("2. Docker Compose",))}

## Routine operations

| Task | How |
|---|---|
| Restart the API instances | `powershell -ExecutionPolicy Bypass -File infra/apache/restart-backends.ps1` |
| Stop the gateway and instances | `infra/apache/start-gateway.ps1 -Stop` |
| Take a backup now | Settings → Backups → **Create backup** (scheduled every 24 h, 7 kept, encrypted) |
| Check a backup | **Verify** recomputes every checksum in the manifest |
| Announce maintenance | Settings → System → Maintenance (at least 24 h ahead) |
| Retrain models | Machine Learning → Training, or let the scheduled refresh do it |
| Investigate an error | System Monitoring → System events, then the server log |
| Regenerate the screenshots in this manual | `python -m scripts.capture_screens` in `backend` |
"""),

# ------------------------------------------------------------------ 18
("Testing and quality",
 "What was tested, how, and what the tests found.",
 f"""
{include("TESTING_REPORT.md")}
"""),

# ------------------------------------------------------------------ 19
("Requirements traceability",
 "Every requirement of the specification, how it is implemented and the evidence that it works.",
 f"""
{include("REQUIREMENTS_MATRIX.md")}
"""),

# ------------------------------------------------------------------ 20
("Assumptions and limitations",
 "The assumptions made while building EarthScape, and what follows from each.",
 f"""
{include("ASSUMPTIONS.md")}
"""),

# ------------------------------------------------------------------ A
("Appendix A: Frequently asked questions and tutorials",
 "Quick answers and step-by-step walkthroughs.",
 include("USER_GUIDE.md", drop_sections=("Getting started", "Intelligence", "Data platform", "Analytics", "Operations", "Administration"))),

# ------------------------------------------------------------------ B
("Appendix B: Glossary",
 "Terms used in this document.",
 """
| Term | Meaning |
|---|---|
| Anomaly | A day whose value is unusual for that station and time of year; a *candidate* for review |
| Backtest (rolling-origin) | Testing a model by forecasting from several past dates using only the data before each one |
| Baseline | A simple forecast a model must beat: *seasonal naive* repeats last year's month; *climatology* uses the 30-year average |
| Champion / challenger | The active model, and a newly trained one that replaces it only if it does better on the same test |
| Climatology | The average climate for a place and time of year, here over 1991–2020 |
| CombineTextInputFormat | A Hadoop input format that packs many small files into one split |
| CSRF | Cross-site request forgery: another website trying to act with your session; blocked by the origin check |
| Data lake | Storage that keeps raw files and processed outputs side by side, here HDFS |
| GHCN-Daily | NOAA's Global Historical Climatology Network daily station dataset |
| HDFS | Hadoop Distributed File System |
| Isolation Forest | A machine-learning method that isolates unusual points with random splits |
| JWT | JSON Web Token: the signed, short-lived access token |
| Kafka topic | A named, ordered stream of events; here `earthscape.sensors.raw` |
| KRaft | Kafka's built-in consensus mode (no ZooKeeper) |
| Leader | The API instance holding the lease that runs singleton work |
| MapReduce | Processing in two phases: *map* turns records into key/value pairs, *reduce* combines values per key |
| NetCDF | A scientific file format for gridded data |
| OWID | Our World in Data |
| Prediction interval | The range a future value is expected to fall in with a stated probability (95 %) |
| RBAC | Role-based access control |
| RMSE / MAE | Root-mean-square and mean absolute error |
| Simulated | Generated data, always labelled, excluded from analytics and training |
| TAVG / TMAX / TMIN / PRCP | Daily mean, maximum and minimum temperature, and precipitation |
| WebHDFS | The REST interface to HDFS |
| YARN | Hadoop's resource manager, which runs jobs in containers |
| z-score | How many standard deviations a value is from the expected value |
"""),
]


# ---- additional chapters, inserted in reading order
from content_extra import DATA_SOURCES, ROLES, WORKFLOWS  # noqa: E402


def _at(title):
    return next(i for i, ch in enumerate(CHAPTERS) if ch[0] == title)


CHAPTERS.insert(_at("Administration") + 1, WORKFLOWS)
CHAPTERS.insert(_at("Data ingestion and storage") + 1, DATA_SOURCES)
CHAPTERS.insert(_at("Security and privacy") + 1, ROLES)
