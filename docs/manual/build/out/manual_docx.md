
::: {custom-style="Front Title"}
About this document
:::

| Item | Detail |
|---|---|
| Document | EarthScape Climate Agency: Platform Documentation |
| Version | 1.0 |
| Date | 21 December 2026 |
| Covers | The complete platform as built: web application, API, Hadoop / HDFS / YARN processing, Kafka streaming, machine learning, security, operations and tests |
| Audience | Climate analysts and administrators (Part I), developers, operators and assessors (Part II) |
| Source | Written from the running system: screenshots were captured from the live platform and figures come from its database on the date above |

## How to read it

- **New users** read chapters 1 and 2, then Part I, the user guide (chapters 3 to 10).
- **Administrators** also read chapters 5 and 8 closely, and the security, installation and operations chapters in Part II.
- **Developers, operators and assessors** read Part II (chapters 11 to 23): architecture, data, processing, machine learning, database, security, API, installation, testing, requirements and assumptions.

## Conventions


::: {custom-style="Callout Note"}
[NOTE]{custom-style="Callout Label Note"}

Background or detail worth knowing.
:::




::: {custom-style="Callout Tip"}
[TIP]{custom-style="Callout Label Tip"}

A quicker way to do something.
:::




::: {custom-style="Callout Honest"}
[HONEST LIMITS]{custom-style="Callout Label Honest"}

Where a result has limits, the platform says so, and so does this document. Simulated data is always labelled, and nothing is presented as measured unless it was measured.
:::


Interface labels are in **bold**; file names, settings and code are in `monospace`. Every page shows its page number at the bottom right.

## Revision history

| Version | Date | Change |
|---|---|---|
| 1.0 | 21 Dec 2026 | First complete edition: rounded interface, themed notifications, security hardening, realistic globe |


```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```

::: {custom-style="Front Title"}
Contents
:::

[[TOC]]


```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```


::: {custom-style="Chapter Label"}
CHAPTER 1
:::

# Executive summary

::: {custom-style="Chapter Lead"}
What EarthScape is, what it does, and what is true about it today.
:::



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



::: {custom-style="Callout Honest"}
[HONEST LIMITS]{custom-style="Callout Label Honest"}

EarthScape never invents data. Missing values show as "—", unmeasured services show as *unavailable*,
anomalies are *candidates for review*, and the impact model does **not** claim to predict floods, droughts or other
hazards, because no labelled hazard data exists. Impala and Tableau Desktop are not installed: DDL templates and
Tableau-ready exports are provided instead.
:::





![**Figure 1.** The Overview page: live indicators, the sun-lit globe with the stations, and the navigation in its floating, rounded sidebar.](screens/overview.png){width=15cm}



## Who should read what

Part I (chapters 3 to 10) is the user guide, written for analysts and administrators, with a screenshot of every page.
Part II (chapters 11 to 23) is the technical reference: architecture, data, processing, machine learning, database,
security, API, installation, testing, requirements and assumptions.


```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```


::: {custom-style="Chapter Label"}
CHAPTER 2
:::

# Introduction and scope

::: {custom-style="Chapter Lead"}
The agency's problem, the objectives of the platform and the boundaries of this release.
:::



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


```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```

::: {custom-style="Part Band"}
![](C:/Users/muham/OneDrive/Desktop/Coding/Earth_Scape/docs/manual/build/docx_assets/band_part1.png){width=17cm}
:::

::: {custom-style="Part Title"}
User guide
:::

::: {custom-style="Part Blurb"}
How to use EarthScape, page by page, for analysts and administrators.
:::


::: {custom-style="Part Item"}
[03]{custom-style="Part Item Number"}	Getting started
:::


::: {custom-style="Part Item"}
[04]{custom-style="Part Item Number"}	Intelligence pages
:::


::: {custom-style="Part Item"}
[05]{custom-style="Part Item Number"}	Data platform
:::


::: {custom-style="Part Item"}
[06]{custom-style="Part Item Number"}	Analytics pages
:::


::: {custom-style="Part Item"}
[07]{custom-style="Part Item Number"}	Alerts, notifications, reports and support
:::


::: {custom-style="Part Item"}
[08]{custom-style="Part Item Number"}	Administration
:::


::: {custom-style="Part Item"}
[09]{custom-style="Part Item Number"}	End-to-end workflows
:::


::: {custom-style="Part Item"}
[10]{custom-style="Part Item Number"}	Interface design system
:::



```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```


::: {custom-style="Chapter Label"}
CHAPTER 3
:::

# Getting started

::: {custom-style="Chapter Lead"}
Signing in, finding your way around the interface, searching, switching theme and using EarthScape on a phone.
:::



## Signing in

Open the application in a browser. In development it is served at `http://localhost:5173`; behind the production
gateway at `https://localhost:8443`. The sign-in page shows the platform's purpose next to a live globe.



![**Figure 3.** Sign-in page. The globe on the left is rendered in the browser and lit by the real position of the sun.](screens/login.png){width=15cm}



1. Enter your **Email** and **Password**. The eye button shows the password while you type.
2. Tick **Keep me signed in** to stay signed in for 7 days; otherwise the session lasts one day.
3. Select **Sign in**.

After five wrong passwords in a row the account is locked for 15 minutes. The message is the same for an unknown email
and a wrong password, so nobody can use the form to discover who has an account.



::: {custom-style="Callout Tip"}
[TIP]{custom-style="Callout Label Tip"}

**Forgot password?** sends a single-use link that is valid for 30 minutes. Using it signs the account out
everywhere else. In development the email is written to `backend/var/outbox/` instead of being sent.
:::



## Registering as an analyst

**Register as an analyst** opens the registration form. A password needs at least 10 characters with an upper-case
letter, a lower-case letter, a digit and a symbol; the form checks this as you type and the server checks it again.
You must accept the **privacy notice** before the account is created, and the platform records which version you
accepted.



::: {custom-style="Figure Pair"}
![](screens/register.png){width=8.2cm} ![](screens/privacy.png){width=8.2cm}
:::

::: {custom-style="Image Caption"}
**Figure 2.** Registration (left): the privacy notice must be accepted. The notice itself (right) says what is collected, why, how long it is kept and your rights; it is public, so it can be read before signing up.
:::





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



![**Figure 4.** Global search: typing "Bei" finds the Beijing station.](screens/search.png){width=15cm}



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



![**Figure 5.** EarthScape on a phone: the Overview (left) and the slide-in navigation menu (right).](screens/mobile_pair.png){width=11cm}



## Staying signed in safely

If you leave EarthScape idle for 30 minutes (the administrator can change this), it signs you out to protect the data
on screen. One minute before, a notification warns you; moving the mouse or pressing a key keeps you signed in.
Activity in any EarthScape tab counts for all of them.


```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```


::: {custom-style="Chapter Label"}
CHAPTER 4
:::

# Intelligence pages

::: {custom-style="Chapter Lead"}
Overview, Climate Monitoring, Data Explorer and Geospatial Analytics: the pages analysts use every day.
:::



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



::: {custom-style="Figure Pair"}
![](screens/overview_charts.png){width=8.2cm} ![](screens/overview_more.png){width=8.2cm}
:::

::: {custom-style="Image Caption"}
**Figure 6.** Overview charts. Left: temperature anomaly by year, anomaly distribution, precipitation and regional comparison, each naming the job that produced it. Right: the monthly temperature heatmap and ingestion activity.
:::



The small **source** line under each chart names the job that produced it and where it ran: **Hadoop · YARN**, or
**Local runner · not distributed** if an administrator ran it without the cluster.



## Climate Monitoring

Climate Monitoring shows the live sensor feed. Readings travel from Kafka through the consumer and reach your browser
over the WebSocket within a second. The cards at the top show the event rate and the latest values; below are a live
chart per metric and the event table.



![**Figure 8.** Climate Monitoring with the stream idle. Administrators start the simulator from the control panel on the right.](screens/monitoring.png){width=15cm}



- **Pause** freezes the view without stopping the stream.
- Filter by sensor to follow one station.
- Administrators can **Start** or **Stop** the sensor simulator and choose its interval, and **Stop & flush** writes
  buffered events to HDFS immediately.



::: {custom-style="Callout Honest"}
[HONEST LIMITS]{custom-style="Callout Label Honest"}

Readings from sensors named `SIM-…` come from the simulator and are always labelled *(simulated sensor)*. They
are placed at real station coordinates and drawn around each station's real monthly climate, but they are not
observations, and they are excluded from analytics and model training.
:::



## Data Explorer

The Data Explorer answers questions such as "how has the yearly mean temperature changed at these stations?" without
writing code. The aggregation runs in MongoDB over every stored daily record.

1. Choose one or more **Stations** from the rounded multi-select. Each chosen station appears as a chip; the cross on
   a chip removes it, and the filter box at the top of the list narrows long lists.
2. Set **From** and **To** dates, a **Granularity** (day, month or year) and a **Metric**.
3. Switch between **Chart** and **Table**, and download the result with **CSV**.



::: {custom-style="Figure Pair"}
![](screens/explorer_stations.png){width=8.2cm} ![](screens/explorer.png){width=8.2cm}
:::

::: {custom-style="Image Caption"}
**Figure 7.** Data Explorer. Left: choosing stations; tick boxes show the selection and chips can be removed directly. Right: annual mean temperature for four stations, 2000 to 2026.
:::





## Geospatial Analytics

The map shows every station at the coordinates from its source data, coloured by the selected metric. Three layers can
be switched on and off: weather stations, high-severity anomalies, and simulated stream sensors. Filter by metric,
region and dates, and click a station to see its values. The list on the right ranks the stations.



![**Figure 9.** Geospatial Analytics: stations coloured by mean temperature on an interactive map.](screens/geo.png){width=15cm}





::: {custom-style="Callout Note"}
[NOTE]{custom-style="Callout Label Note"}

EarthScape never generates coordinates. Rows without valid coordinates are kept in the database but left off the
map, and the ingestion log counts them.
:::




```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```


::: {custom-style="Chapter Label"}
CHAPTER 5
:::

# Data platform

::: {custom-style="Chapter Lead"}
Loading datasets into the HDFS data lake and running Hadoop MapReduce jobs on YARN (administrators).
:::



## Data Ingestion

Data Ingestion is where data enters the platform. The banner at the top reports the storage backend
(**Hadoop Distributed File System via WebHDFS**), its health and its capacity. There are three tabs.



![**Figure 10.** Data Ingestion: the dataset catalogue with record counts, quality scores and status.](screens/ingestion.png){width=15cm}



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



::: {custom-style="Callout Tip"}
[TIP]{custom-style="Callout Label Tip"}

If an upload fails, open the dataset and read its ingestion log. The usual causes are a file whose content does
not match its extension, no date column, or no valid coordinates.
:::



### HDFS browser

Browse the `/earthscape` tree, download files and, with confirmation, delete them.

## Big Data Processing

This page runs the five MapReduce jobs. The **YARN** banner shows the ResourceManager state, active NodeManagers,
running applications and available memory.



![**Figure 11.** Big Data Processing: one card per MapReduce job, and the job history with engine, input size, duration and status.](screens/processing.png){width=15cm}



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


```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```


::: {custom-style="Chapter Label"}
CHAPTER 6
:::

# Analytics pages

::: {custom-style="Chapter Lead"}
Machine Learning, Predictions and Anomaly Detection: models, forecasts and candidate anomalies.
:::



## Machine Learning

The **Model registry** lists every model version with its type, scope, algorithm, key metrics and status.



::: {custom-style="Figure Pair"}
![](screens/ml.png){width=8.2cm} ![](screens/ml_autorefresh.png){width=8.2cm}
:::

::: {custom-style="Image Caption"}
**Figure 12.** Machine Learning. Left: the model registry, one temperature model per station plus the anomaly, correlation and impact models. Right: auto-refresh decisions, with why each challenger was promoted or the champion kept.
:::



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



::: {custom-style="Figure Pair"}
![](screens/predictions.png){width=8.2cm} ![](screens/predictions_more.png){width=8.2cm}
:::

::: {custom-style="Image Caption"}
**Figure 13.** Predictions. Left: a 24-month forecast for Moscow with its 95 % interval and the accuracy panel. Right: error by lead time and the forecast table.
:::







::: {custom-style="Callout Honest"}
[HONEST LIMITS]{custom-style="Callout Label Honest"}

Monthly temperature includes weather noise that no model can forecast months ahead. Expect errors of about 0.5
to 2.5 °C. Check the comparison with the baselines before using a forecast: for Los Angeles, New Delhi and São Paulo
the model is no better than the 30-year climatology, and the page says so.
:::



## Anomaly Detection

Three independent methods flag unusual days: a z-score against the day-of-year climate, extreme rainfall percentiles,
and an Isolation Forest. The page shows totals by severity, a chart by year and a filterable list.



![**Figure 14.** Anomaly Detection: 1,749 candidates by year and severity, and the stations with the most detections.](screens/anomalies.png){width=15cm}



Open an anomaly to read its plain-language explanation (for example, "daily mean temperature was 9.8 °C above the
15 July climatological mean") and set its review status: **new → investigating → confirmed** or **dismissed**, with a
note. There is no labelled ground truth, so detections are candidates for an analyst's judgement, not confirmed
events.


```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```


::: {custom-style="Chapter Label"}
CHAPTER 7
:::

# Alerts, notifications, reports and support

::: {custom-style="Chapter Lead"}
How EarthScape tells you what matters, and how you share results and get help.
:::



## Alerts

The **Alerts** tab lists alerts with their number, title, category, severity, status, occurrences and when they were
last seen. Filter by status (open, acknowledged, resolved, all), by severity, or search by title.



![**Figure 16.** Alerts. Simulated-sensor alerts carry a "from simulated data" tag.](screens/alerts.png){width=15cm}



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



::: {custom-style="Figure Pair"}
![](screens/alert_rules.png){width=8.2cm} ![](screens/alert_rule_form.png){width=8.2cm}
:::

::: {custom-style="Image Caption"}
**Figure 15.** Left: alert rules with their conditions, scope, severity and cooldown. Right: creating a rule; the rounded dropdown springs open and ticks the current choice.
:::





**Test** evaluates a rule against the latest real observation and tells you whether it would fire, without raising an
alert.

## Notifications

Every alert reaches the people entitled to it in two ways:

1. a **notification card** slides in at the **top right** of the screen, in the site's colours;
2. the **bell** in the header counts unread notifications and lists them.



![**Figure 17.** Notification cards, top right. Each severity has its own colour, label and icon; the bar at the bottom shows how long the card stays.](screens/toasts.png){width=15cm}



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



![**Figure 18.** The notification centre under the bell. Mark one or all as read, or open the alerts centre.](screens/notifications.png){width=15cm}





![**Figure 19.** How an alert reaches a user, and how errors are translated before display.](diagrams/notifications.png){width=16.8cm}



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



![**Figure 20.** Reports: the generator on the left and the archive on the right.](screens/reports.png){width=15cm}



Every report lists its data sources, methodology and limitations. Reports are kept in the archive (and in HDFS
`/earthscape/reports`) to download again or delete.

## Support Center

Raise a ticket with a subject, category (technical issue, data request, feature request, account, other), priority
and description, then follow the conversation. Staff can change status, priority and assignee, and add internal notes
that analysts never see. Analysts only see their own tickets.



![**Figure 21.** Support Center: ticket counts by status and the ticket list.](screens/support.png){width=15cm}




```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```


::: {custom-style="Chapter Label"}
CHAPTER 8
:::

# Administration

::: {custom-style="Chapter Lead"}
System Monitoring, User Management and Settings (administrators).
:::



## System Monitoring

System Monitoring shows the platform's health from measurements only. Anything that cannot be measured shows
*unavailable*, never an estimate.



![**Figure 24.** Service health: API, MongoDB, HDFS, YARN, Kafka and Impala (reported honestly as not installed), with CPU, memory, disk and process figures.](screens/system.png){width=15cm}



| Tab | What it shows |
|---|---|
| Service health | Status and response of each service, host CPU, memory and disk, HDFS and YARN details, MongoDB and streaming figures |
| Availability | Measured availability against the 99 % target, per day, with incidents and announced maintenance |
| Instances | Each backend instance, its heartbeat, and which one is the leader |
| Performance | Request rate, average and 95th-percentile latency, errors and the slowest routes |
| Job history | Every processing job with its engine and duration |
| System events | Captured warnings and errors |
| Audit log | Every change made by a signed-in user |



::: {custom-style="Figure Pair"}
![](screens/system_availability.png){width=8.2cm} ![](screens/system_instances.png){width=8.2cm}
:::

::: {custom-style="Image Caption"}
**Figure 22.** Left: availability computed from health snapshots written every minute by every instance, with announced maintenance excluded. Right: two backend instances behind the load balancer; the leader runs the scheduler and the Kafka consumer.
:::







::: {custom-style="Callout Honest"}
[HONEST LIMITS]{custom-style="Callout Label Honest"}

Availability is **measured**, not claimed. A few days of development operation are not evidence of long-term
99 % uptime, and the page shows only the period it has measured.
:::



## User Management

Create users with an invitation or a password, and search and filter the list. Open a user to change their role,
force a secure credential reset, revoke all their sessions, deactivate or reactivate them, **Erase personal data**,
and see their sign-ins and activity. The **Permissions** tab shows the role matrix.



![**Figure 25.** User Management.](screens/users.png){width=15cm}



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



![**Figure 26.** Settings: profile and appearance.](screens/settings.png){width=15cm}





::: {custom-style="Figure Pair"}
![](screens/settings_privacy.png){width=8.2cm} ![](screens/settings_system.png){width=8.2cm}
:::

::: {custom-style="Image Caption"}
**Figure 23.** Settings. Left: privacy, with the accepted notice, data export and account erasure. Right: system settings for processing, machine learning with the scheduled refresh, streaming and alerts.
:::





### Announcing maintenance

In **Settings → System → Maintenance**, schedule a window at least 24 hours ahead with a title and message. Every user
is notified, a banner appears in the app, a reminder goes out before it starts, and the window is excluded from the
availability figures. Cancelling it notifies everyone too.


```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```


::: {custom-style="Chapter Label"}
CHAPTER 9
:::

# End-to-end workflows

::: {custom-style="Chapter Lead"}
Six common tasks from start to finish, showing how the pages work together.
:::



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



::: {custom-style="Callout Tip"}
[TIP]{custom-style="Callout Label Tip"}

Run the jobs with the engine on **Auto**. If HDFS or YARN is down, the job fails with a clear message
instead of quietly running somewhere else, so you always know where a result came from.
:::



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



::: {custom-style="Callout Honest"}
[HONEST LIMITS]{custom-style="Callout Label Honest"}

A forecast is a range, not a number. Quote the interval ("between 24.1 and 26.9 °C"), not only the central
value.
:::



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



![**Figure 27.** Who does what: the use cases behind these workflows.](diagrams/use_cases.png){width=16.8cm}




```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```


::: {custom-style="Chapter Label"}
CHAPTER 10
:::

# Interface design system

::: {custom-style="Chapter Lead"}
The colours, shapes, motion and accessibility rules behind EarthScape's interface.
:::



## Colour: deep sea, sand and sun

The palette follows the **60-30-10 rule**. Deep-sea blues cover about 60 % of the screen (backgrounds and panels),
sand covers about 30 % (text, borders, secondary surfaces), and the sun colours mark the remaining 10 %: primary
buttons, the active page, highlights and focus.


| Colour | Hex | Role | Share |
|---|---|---|---|
| Deep sea | #041A2E | Background | 60 % |
| Surface | #0B2C4C | Cards and panels | 60 % |
| Sand | #E3CFA4 | Secondary text, borders | 30 % |
| Shell | #F5EFE3 | Body text | 30 % |
| Sun | #FFB72B | Primary action, active page | 10 % |
| Sunset | #FF8A4C | Highlights | 10 % |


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



::: {custom-style="Figure Pair"}
![](screens/overview_light.png){width=8.2cm} ![](screens/predictions_light.png){width=8.2cm}
:::

::: {custom-style="Image Caption"}
**Figure 28.** The light theme: Overview (left) and Predictions (right). Warm sand replaces deep sea and the charts recolour to keep their contrast.
:::





## Accessibility

- Text meets WCAG AA contrast in both themes; colour is never the only signal (badges also carry words).
- Every control has a visible focus ring and works from the keyboard; a **Skip to content** link comes first.
- Form fields have labels, errors are announced, and dialogs trap focus and close with Escape.
- Live regions announce notifications to screen readers.


```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```

::: {custom-style="Part Band"}
![](C:/Users/muham/OneDrive/Desktop/Coding/Earth_Scape/docs/manual/build/docx_assets/band_part2.png){width=17cm}
:::

::: {custom-style="Part Title"}
Technical reference
:::

::: {custom-style="Part Blurb"}
How EarthScape is built, secured, deployed and tested.
:::


::: {custom-style="Part Item"}
[11]{custom-style="Part Item Number"}	System architecture
:::


::: {custom-style="Part Item"}
[12]{custom-style="Part Item Number"}	Data ingestion and storage
:::


::: {custom-style="Part Item"}
[13]{custom-style="Part Item Number"}	Data sources and stations
:::


::: {custom-style="Part Item"}
[14]{custom-style="Part Item Number"}	Big data processing and streaming
:::


::: {custom-style="Part Item"}
[15]{custom-style="Part Item Number"}	Machine learning
:::


::: {custom-style="Part Item"}
[16]{custom-style="Part Item Number"}	Database design
:::


::: {custom-style="Part Item"}
[17]{custom-style="Part Item Number"}	Security and privacy
:::


::: {custom-style="Part Item"}
[18]{custom-style="Part Item Number"}	Roles and permissions
:::


::: {custom-style="Part Item"}
[19]{custom-style="Part Item Number"}	API reference
:::


::: {custom-style="Part Item"}
[20]{custom-style="Part Item Number"}	Installation, deployment and operations
:::


::: {custom-style="Part Item"}
[21]{custom-style="Part Item Number"}	Testing and quality
:::


::: {custom-style="Part Item"}
[22]{custom-style="Part Item Number"}	Requirements traceability
:::


::: {custom-style="Part Item"}
[23]{custom-style="Part Item Number"}	Assumptions and limitations
:::



```{=openxml}
<w:p><w:r><w:br w:type="page"/></w:r></w:p>
```


::: {custom-style="Chapter Label"}
CHAPTER 11
:::

# System architecture

::: {custom-style="Chapter Lead"}
The components of EarthScape, how they connect, and the technologies behind them.
:::



## Overview

EarthScape has four layers. Browsers talk only to the **Apache HTTPS gateway**. The gateway balances requests and
WebSocket connections across two identical **FastAPI** instances. The instances share **MongoDB** for operational data
and coordinate through it. Large files and batch processing live in **Hadoop** (HDFS and YARN), and real-time events
flow through **Kafka**.



![**Figure 29.** System architecture.](diagrams/architecture.png){width=16.8cm}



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



![**Figure 30.** Context diagram: the platform, its users and the external systems it exchanges data with.](diagrams/context.png){width=16.8cm}



## Data flows



![**Figure 31.** Level-1 data-flow diagram: seven processes and the data stores they read and write.](diagrams/dfd1.png){width=16.8cm}



## Use cases



![**Figure 32.** Use cases by role.](diagrams/use_cases.png){width=16.8cm}



## Running more than one instance

Each API instance is stateless. Singleton work runs on one instance only:

- **Leader election.** Instances compete for a lease in the `cluster_locks` collection and renew it with a heartbeat.
  The leader runs the scheduler (backups, retention, model refresh) and the Kafka consumer. If it stops, another
  instance takes the lease within about 20 seconds.
- **Event relay.** Real-time events are written to a capped `event_bus` collection that every instance tails, so a
  notification raised on one instance reaches sockets connected to the other.
- **Forwarding.** Stream controls are forwarded to the leader, and followers report the leader's stream status.

Adding a third instance means starting it and adding one `BalancerMember` line to the gateway.


::: {custom-style="Chapter Label"}
CHAPTER 12
:::

# Data ingestion and storage

::: {custom-style="Chapter Lead"}
How data enters EarthScape, how it is validated, and how it is laid out in HDFS and MongoDB.
:::





![**Figure 33.** The ingestion pipeline, from upload to a ready dataset.](diagrams/ingestion.png){width=16.8cm}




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


::: {custom-style="Chapter Label"}
CHAPTER 13
:::

# Data sources and stations

::: {custom-style="Chapter Lead"}
The real datasets in EarthScape, the stations they cover, and how data quality is scored.
:::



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



::: {custom-style="Callout Honest"}
[HONEST LIMITS]{custom-style="Callout Label Honest"}

Simulated readings are stored with `simulated: true`, labelled *(simulated sensor)* in every view, tagged on
any alert they cause, and excluded from analytics, model training and reports of observations. They exist to show the
pipeline working, not to describe the climate.
:::



## Attribution

- Menne, M. J. et al. *Global Historical Climatology Network – Daily (GHCN-Daily)*, NOAA National Centers for
  Environmental Information.
- Ritchie, H., Rosado, P. and Roser, M. *CO₂ and Greenhouse Gas Emissions*, Our World in Data.
- Coastlines and country outlines on the globe and maps: Natural Earth (public domain).


::: {custom-style="Chapter Label"}
CHAPTER 14
:::

# Big data processing and streaming

::: {custom-style="Chapter Lead"}
Hadoop MapReduce on YARN for batch analytics, and Kafka for real-time sensor events.
:::



## MapReduce on YARN



![**Figure 34.** Running a MapReduce job, from the Processing page to the dashboards.](diagrams/mapreduce.png){width=16.8cm}




Data passes through four stages: **acquisition → ingestion → distributed batch processing (Hadoop MapReduce) → serving**. Real-time sensor events flow through Kafka alongside the batch path. The diagrams are in `SYSTEM_ARCHITECTURE.md` §4, §8 and §9.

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



## Real-time streaming



![**Figure 35.** The streaming pipeline. Only the leader instance consumes, so each event is processed once.](diagrams/streaming.png){width=16.8cm}




Data passes through four stages: **acquisition → ingestion → distributed batch processing (Hadoop MapReduce) → serving**. Real-time sensor events flow through Kafka alongside the batch path. The diagrams are in `SYSTEM_ARCHITECTURE.md` §4, §8 and §9.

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



::: {custom-style="Chapter Label"}
CHAPTER 15
:::

# Machine learning

::: {custom-style="Chapter Lead"}
Forecasting, anomaly detection, correlation and the impact indicator: methods, results and honest limits.
:::





![**Figure 36.** The machine-learning lifecycle, including the scheduled champion/challenger refresh.](diagrams/ml_lifecycle.png){width=16.8cm}




All models are trained with **scikit-learn** on the ingested observations and MapReduce outputs, in `backend/app/services/ml.py`.

- No paid or external AI service is used.
- Rows flagged `simulated` are always excluded from training.
- Every run is stored in the `ml_models` registry with:
  - a version number and an `active`/`archived` status
  - the algorithm and parameters
  - the validation method and metrics
  - a baseline
  - limitations
- The fitted model artifact is saved to HDFS `/earthscape/models/`.

The figures below are from the development database on 2026-12-21. They come from training on 11 GHCN-Daily stations (1970–2026).

## 1. Temperature trend forecasting (`trend`, one model per station)

Forecasting engine v2 (`services/forecasting.py`). A monthly series is decomposed into **climatology + trend + anomaly**, the parts that are physically meaningful for temperature, instead of fitting generic regressors to raw values.

| Aspect | Detail |
|---|---|
| Target | Monthly mean temperature (°C), from quality-controlled daily data (months need ≥ 80 % daily coverage; isolated single-day spikes flagged by QC are excluded) |
| Candidates (8) | 30-year climatology (no trend); climatology + robust (Huber) linear trend over the full record, the last 30 years and the last 20 years, each with and without an **AR(3)** model of the remaining anomaly; climatology + recent 5-year level; climatology + recent level + damped 30-year trend |
| Validation | **Rolling-origin backtest**: 6 forecast origins, each forecasting the following **24 months** recursively from data before the origin (144 test months per station). Nothing after an origin is used to forecast it |
| Baselines | Seasonal naive (same month of the last observed year, held fixed over the horizon, as a fair recursive forecast) and 30-year climatology |
| Selection | Average of the **3 candidates with the lowest backtest RMSE** (an ensemble is more stable than the single winner); refit on all data |
| Prediction interval | Per-calendar-month residual spread, **calibrated** so 95 % intervals cover 95 % of backtest errors. Beyond the backtest horizon it widens with trend-slope uncertainty and disagreement between candidate models, so long-range forecasts are honestly less certain |
| Error by lead time | RMSE for each lead month 1–24 is stored and charted |
| Minimum data | 120 valid months, otherwise training is refused |
| Refresh | Scheduled champion/challenger retraining (§5) |

Active models (rolling-origin backtest, 144 test months each, development database 2026-12-21):

| Station | Ensemble members | RMSE °C | MAE °C | R² | Seasonal-naive RMSE °C | Skill vs naive | Skill vs climatology | 95 % interval coverage |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Jomo Kenyatta Intl (KE000063740) | trend (full record), trend (full) + AR(3), recent 5-y level | 0.54 | 0.42 | 0.82 | 0.91 | +40 % | +37 % | 94 % |
| Sydney (Observatory Hill) (ASN00066062) | trend (30 y) + AR(3), trend (20 y) + AR(3), damped 30-y trend | 0.82 | 0.65 | 0.95 | 1.02 | +20 % | +29 % | 95 % |
| Los Angeles Intl Ap (USW00023174) | 30-y climatology, trend (full) + AR(3), trend (full record) | 1.14 | 0.91 | 0.86 | 1.60 | +29 % | -1 % | 96 % |
| Beijing (CHM00054511) | trend (20 y) + AR(3), 30-y climatology, recent 5-y level | 1.16 | 0.92 | 0.99 | 1.39 | +16 % | +17 % | 94 % |
| Heathrow (UKM00003772) | trend (full record), trend (full) + AR(3), recent 5-y level | 1.18 | 0.97 | 0.94 | 1.72 | +31 % | +21 % | 95 % |
| Tokyo (JA000047662) | trend (full) + AR(3), trend (full record), trend (30 y) + AR(3) | 1.21 | 0.97 | 0.97 | 1.62 | +25 % | +15 % | 96 % |
| New Delhi/Safdarjun (IN022021900) | 30-y climatology, trend (full) + AR(3), trend (full record) | 1.27 | 1.01 | 0.97 | 1.75 | +27 % | +2 % | 95 % |
| Sao Paulo (Aeroport (BR00E3-0520) | trend (20 y) + AR(3), 30-y climatology, trend (30 y) + AR(3) | 1.32 | 1.08 | 0.66 | 1.80 | +27 % | +3 % | 98 % |
| Ny City Cntrl Park (USW00094728) | recent 5-y level, damped 30-y trend, trend (30 y) + AR(3) | 1.47 | 1.17 | 0.97 | 2.11 | +30 % | +11 % | 97 % |
| Potsdam (GM000003342) | trend (full) + AR(3), trend (30 y) + AR(3), recent 5-y level | 1.55 | 1.23 | 0.95 | 2.05 | +24 % | +26 % | 92 % |
| Moscow (RSM00027612) | trend (30 y) + AR(3), trend (full record), trend (full) + AR(3) | 2.45 | 1.94 | 0.93 | 3.25 | +24 % | +14 % | 98 % |

Skill = 1 − RMSE ÷ baseline RMSE. **All 11 models beat the seasonal-naive baseline, by 16–40 %.** Against the stronger 30-year climatology baseline, 10 of 11 are better, but Los Angeles (−1 %), New Delhi (+2 %) and São Paulo (+3 %) are effectively equal to it: their recent monthly means vary little beyond the seasonal cycle, so a trend term adds little. The Predictions page shows both comparisons rather than hiding this. Calibrated 95 % intervals contain 92–98 % of backtest outcomes.

High R² mostly reflects the seasonal cycle, so **RMSE compared with the baselines is the meaningful figure.** Monthly temperature contains weather noise that no model can forecast months ahead. An RMSE of about 0.5–2.5 °C is therefore the expected level of accuracy, and it is reported as is, never as "accurate prediction".

Moscow's series ends with gaps (last complete month 2021-08), so its forecast origin is older and its error larger. The chart shows the gap; it is not interpolated.

## 2. Anomaly detection (`anomaly`)

Three independent methods run on daily data:

| Method | Rule | Severity |
|---|---|---|
| z-score vs day-of-year climatology | Daily TAVG compared with a day-of-year mean and standard deviation per station, smoothed over a ±7-day window; flagged when \|z\| ≥ 3 | critical ≥ 4.5, high ≥ 3.5, otherwise medium |
| Percentile rainfall | Daily PRCP above the station's 99.5th percentile of wet-day totals | high above the 99.9th percentile, otherwise medium |
| Isolation Forest | 200 trees, contamination 0.5 %, per station (> 1,000 days) on temperature z-score, diurnal range and log rainfall | low |

Latest run: **1,743 detections** (z-score 878, Isolation Forest 623, percentile rainfall 242; 14 % of flagged days are flagged by more than one method).
- By method: z-score 881, isolation forest 623, percentile 242.
- By severity: critical 39, high 307, medium 777, low 623.
- Agreement between the z-score and Isolation Forest methods is 0.14. Low agreement is expected because the methods look for different things.

Each detection has a plain-language explanation. For example: "Daily mean temperature … was 9.8 °C above the 15 Jul climatological mean …"

**There is no labelled ground truth**, so detections are *candidates for analyst review* (status `new → investigating → confirmed/dismissed`), not confirmed events. New high-severity detections from the last 45 days raise alerts.

Verification: `test_ml.py` injects a +15 °C spike into synthetic data and checks that it is detected as a critical z-score anomaly.

## 3. Correlation analysis (`correlation`)

- Pearson and Spearman correlations, with p-values, between deseasonalised monthly anomalies of TAVG, TMAX, TMIN, PRCP and diurnal range, over **5,658 station-months**. Per-station temperature–precipitation results are also produced.
- **Annual mean temperature anomaly vs world CO₂ emissions** (OWID, 55 years from 1970): Pearson r = 0.89 (p ≈ 1e-19), Spearman ρ = 0.90.
- The UI and reports state that **correlation is not causation**: both series trend upward over time, and 11 stations are not a global temperature record.

## 4. Climate impact indicator (`impact`)

| Aspect | Detail |
|---|---|
| Question | Will next month be a "hot month" at a station? |
| Label | ≥ 20 % of days with TMAX above the station's 1981–2010 90th percentile for that calendar month. That is at least twice the baseline frequency. The label is **derived from observations**, not external hazard data |
| Features | previous month's anomaly and hot-day fraction, trailing 12-month anomaly, seasonality, year index, latitude |
| Split | Train before 2015, test 2015 onward (time-ordered) |
| Models | Logistic regression and random forest, both with balanced class weights; the better F1 wins |
| Test result | Precision 0.35, recall 0.81, F1 0.49, ROC-AUC 0.63, Brier 0.21 (n = 776 test months, decision threshold 0.2). This is weak and reported as weak |

The model is **weak**, which is expected given one month of lead time and these features, and it is reported as such.

The impact model **does not predict floods, droughts, wildfires or other hazards**. No labelled hazard data is available. The framework can take new labelled targets when they exist.

## 5. Registry and lifecycle

- A manual training run creates version *N+1* as `active` and archives the previous active model for the same scope. An admin can re-activate any version.
- **Scheduled refresh (champion/challenger).** The leader instance checks hourly (`services/scheduler.py`). A trend model is retrained when a newer month of observations exists or it is older than `ml_schedule.interval_days` (default 7). The retrained model is a *challenger*. It replaces the active *champion* only if it beats the seasonal-naive baseline **and** its backtest RMSE is at most `max_rmse_increase_pct` (default 10 %) worse. Otherwise it is stored as `rejected`. A retrain that is identical to the champion (no new complete month) keeps the champion. Anomaly, correlation and impact models are re-run when data was ingested after them or they are older than the interval. Every decision is recorded in `retrain_runs` and shown under **Machine Learning → Auto-refresh**; an admin can force a refresh (`POST /api/ml/schedule/run?force=true`).
- Forecasts (`POST /api/ml/predict`) use the stored artifact; they are stored in `predictions` and written to HDFS `predictions/`. Analysts may generate forecasts but cannot train models.
- Training runs as a background task with progress over WebSocket (`ml_task`). Failures are recorded with their error and shown in the UI.

## 6. Reproducing

```powershell
cd backend
.venv\Scripts\python -m scripts.load_demo_data --ml      # trains trend (all stations), anomalies, correlation, impact
.venv\Scripts\python -m pytest tests\test_ml.py -q        # ML unit + API tests on an isolated database
```



::: {custom-style="Chapter Label"}
CHAPTER 16
:::

# Database design

::: {custom-style="Chapter Lead"}
The MongoDB collections, how they relate, and why they are designed this way.
:::





![**Figure 37.** The main collections and their relationships.](diagrams/data_model.png){width=16.8cm}




EarthScape keeps operational and query data in **MongoDB 8.2**, database `earthscape`. Bulk raw and processed files live in **HDFS** (see `SYSTEM_ARCHITECTURE.md` §11).

`backend/app/core/db.py` creates the schema at startup with `ensure_schema()`:
- `$jsonSchema` validators (validation level *moderate*) on users, datasets, alerts, tickets and jobs.
- The indexes listed below.
- TTL indexes, which expire refresh/reset tokens, stream events (7 days) and metrics snapshots (7 days).

Document counts are from the development database on 2026-12-21.

## Collections

| Collection | Purpose | Key fields | Indexes |
|---|---|---|---|
| `users` | Accounts | email (unique), full_name, role `ADMIN`/`ANALYST`, password_hash (bcrypt), is_active, failed_logins, locked_until, preferences{theme, notifications} | email unique, role |
| `refresh_tokens` | Rotating refresh tokens (hash only) | token_hash, user_id, session_id, revoked, expires_at, remember, ip, user_agent | token_hash unique, expires_at TTL, user_id |
| `password_resets` | One-time reset tokens (hash only) | token_hash, user_id, expires_at, used | token_hash unique, TTL |
| `login_history` | Sign-in attempts | email, user_id, at, ip, user_agent, success, reason | (user_id, at↓) |
| `audit_logs` | Every mutating request | at, user_id, user_email, method, path, route, status, ip | at↓, user_id |
| `datasets` | Dataset catalogue + ingestion log | name, category, source, file_format, file_size, checksum_sha256, status, record_count, quality_score, profile, column_mapping, ingestion{stage, progress, log[], error}, storage{original_path, normalized_parts[]}, is_simulated | text(name, description, source), created_at↓, (category, status) |
| `observations` | Normalised station-day rows (query store) | station_id, date, latitude, longitude, region, country, tavg_c, tmax_c, tmin_c, prcp_mm, dataset_id, simulated | (station_id, date), dataset_id, date, (region, date) |
| `stations` | Station registry, coordinates from source data only | station_id unique, station_name, country, region, latitude, longitude, elevation_m, first_date, last_date, observation_count, dataset_ids | station_id unique |
| `jobs` | MapReduce job runs | job_type, status, engine `hadoop`/`local`, engine_reason, input_paths, output_path, hadoop_job_id, tracking_url, progress, counters, logs[], duration_seconds, error | created_at↓, (job_type, status) |
| `analytics_results` | Parsed reducer output | job_id, job_type, engine, record_type, key, values{} | (job_id, record_type), (job_type, record_type, key) |
| `stream_events` | Recent sensor events | sensor_id, station_id, observed_at, received_at, transport, simulated, tavg_c, humidity_pct, prcp_mm, wind_ms, pressure_hpa, quality_flags | received_at TTL 7 d, (sensor_id, observed_at↓) |
| `sensors` | Sensor registry and last values | sensor_id unique, simulated, latitude, longitude, last_seen_at, last_values, event_count | sensor_id unique |
| `ml_models` | Versioned model registry | model_type `trend`/`anomaly`/`correlation`/`impact`, scope, version, status `active`/`archived`, algorithm, features, metrics, candidates, baseline, validation, interval, limitations, artifact_path | (model_type, version↓) |
| `predictions` | Stored forecasts | model_id, model_version, scope, horizon, forecast[{date, predicted_c, lower_c, upper_c}], history[], storage_path | model_id, created_at↓ |
| `anomalies` | Detected anomalies | station_id, date, metric, method `zscore`/`isolation_forest`/`percentile`, value, expected, zscore, severity, explanation, status `new`/`investigating`/`confirmed`/`dismissed`, review note, run_id | (station_id, date↓), severity, run_id, (station_id, date, metric) unique |
| `alert_rules` | Threshold and event rules | name, metric, operator `gt`/`lt`/`gte`/`lte`/`outside`, threshold, threshold_high, station_id, region, severity, cooldown_minutes, scope `global`/`personal`, owner_id, enabled | enabled |
| `alerts` | Alert instances | number, title, category, severity, status `open`/`acknowledged`/`resolved`, dedupe_key, occurrences, last_seen_at, trigger_value, threshold, rule_id, simulated, admin_only | (dedupe_key, status), created_at↓ |
| `notifications` | Per-user in-app notifications | user_id, alert_id, title, message, severity, read | (user_id, read, created_at↓) |
| `reports` | Generated reports | title, report_type, format, parameters, summary, sources[], size_bytes, storage_path | created_at↓, created_by |
| `tickets` | Support tickets | number unique, subject, category, priority, status, created_by, assigned_to, messages[{author, body, internal}] | number unique, created_by, status |
| `metrics_snapshots` | 60-second performance samples | at, requests, failed_requests, avg_ms, p95_ms, cpu_percent, memory_percent, disk_percent, stream_events_per_minute | at TTL 7 d |
| `system_events` | Captured warnings/errors | at, level, logger, message, exception | at↓, level |
| `backups` | Backup catalogue | name, path, storage_copy, bytes, documents, collections, encrypted, trigger, status | created_at↓ |
| `settings` | Editable system settings | section documents | — |
| `counters` | Sequences for alert/ticket numbers | value | — |

## Design decisions

- **Two stores, each used for what it does best.** HDFS holds immutable raw files, partitioned for MapReduce and Impala. MongoDB holds the indexed query store for interactive dashboards: observations, parsed results, and the model registry.
- **Provenance on every derived record.** `analytics_results` carries `job_id` and `engine`. Reports list their `sources`. Anomalies carry `run_id` and `method`. The UI uses these for the "Hadoop · YARN" and "Local runner · not distributed" labels.
- **Simulated data is a flag, not a guess.** `simulated` lives on observations, stations, sensors, stream events and alerts. Analytics and ML queries filter on `simulated: false`, and HDFS keeps simulated stream batches under `raw/sensors/simulated/`.
- **Secrets are never stored in plain text.** Passwords are bcrypt hashes. Refresh and reset tokens are stored as SHA-256 hashes, so a database leak does not expose live sessions.
- **Bounded growth.** TTL indexes expire high-volume operational data, and backups keep the last `BACKUP_RETENTION` copies.



::: {custom-style="Chapter Label"}
CHAPTER 17
:::

# Security and privacy

::: {custom-style="Chapter Lead"}
Authentication, authorisation, data protection, HTTP hardening, audit and the residual risks.
:::





![**Figure 38.** Sign-in and token refresh. Access tokens live only in memory; the refresh cookie rotates on every use.](diagrams/auth.png){width=16.8cm}




## 1. Authentication

| Control | Implementation (`backend/app/core/security.py`, `routers/auth.py`) |
|---|---|
| Password storage | bcrypt with 12 rounds. Each password is SHA-256 pre-hashed so passphrases longer than 72 bytes keep their full entropy. |
| Password policy | At least 10 characters, with upper case, lower case, a digit and a symbol. Enforced on the server (`validate_password_strength`) and mirrored in the UI (`passwordSchema`). |
| Access token | JWT (HS256), 15 minutes, with claims `sub`, `role`, `type=access` and `iss=earthscape`. Kept **in memory** in the browser, never in localStorage. |
| Refresh token | 384-bit random opaque token (`secrets.token_urlsafe(48)`), stored only as a SHA-256 hash. Sent as an `httpOnly`, `SameSite=Lax` cookie limited to `/api/auth`; `Secure` when `COOKIE_SECURE=true`. Lasts 7 days with "keep me signed in", otherwise 1 day. |
| Rotation and theft detection | Every refresh revokes the presented token and issues a new one in the same session. Replaying a rotated token revokes **the whole session**. Covered by `test_refresh_rotation_and_reuse_detection`. |
| Brute force | 5 failed logins lock the account for 15 minutes. Auth endpoints are limited to 20 requests per minute per IP and path; everything else to 600 requests per minute per IP. Excess requests get HTTP 429 with `Retry-After`. |
| User enumeration | Login returns the same message for an unknown email and a wrong password. Forgot-password returns the same response whether or not the account exists. |
| Password reset | Single-use token stored as a hash, valid for 30 minutes. A successful reset revokes every session of that user. |
| Session management | Users see and revoke their sessions in **Settings → Security**. Admins can revoke all of a user's sessions, deactivate the user, or force a secure credential reset. |
| Login history | Every attempt is recorded with IP, user agent, success, and a reason (`bad_password`, `locked`, `inactive`). |

## 2. Authorisation (RBAC)

- Two roles: **ADMIN** (all permissions) and **ANALYST** (16 permissions). The catalogue is in `security.py` and visible at **User Management → Permissions**.
- Every protected endpoint declares `Depends(require("<permission>"))`. The check runs on the server for every request.
- Only seven routes are public: login, register, refresh, logout, forgot-password, reset-password and `/api/health`. `scripts/route_permissions.py` lists the permission of every route by introspecting the running application, and `docs/API_DOCUMENTATION.md` is generated from it.
- Object-level checks:
  - Analysts see only their own tickets (others return 404), and staff-internal ticket notes are hidden from them.
  - Personal alert rules are visible and editable only by their owner. Analysts cannot create global rules.
  - Admins cannot demote or deactivate themselves.
  - Admin-only alerts (job and ingestion failures) are not shown to analysts.
- The frontend hides navigation and routes a role cannot use. This is for usability only; `test_rbac.py` shows 17 admin operations returning **403** for an analyst token.

## 3. Input and file handling

- Every request body is a Pydantic model with types, lengths and enumerations. Validation errors return 422 with per-field messages.
- **Uploads:**
  - Size limit (`MAX_UPLOAD_MB`).
  - The client filename is reduced to its base name.
  - Extension allow-list, plus content sniffing (magic bytes) so renamed binaries are rejected.
  - Files are parsed by data libraries only; nothing uploaded is executed.
- Storage paths are relative to `HDFS_ROOT` or the local root, and `..` components are rejected (`path traversal is not allowed`).
- MongoDB queries are built from typed values. User text is never evaluated as a query operator. Free-text search uses the `$text` index or escaped regular expressions.
- MapReduce job submission uses fixed job definitions. Users choose a job type and dataset IDs; they cannot supply commands. Arguments are passed through `shlex.quote`.

## 4. Data protection

| Asset | Protection |
|---|---|
| Secrets | `backend/.env`, which git and the release ZIP both exclude. `.env.example` contains only placeholders and the development seed accounts. |
| Backups | gzip JSON-lines per collection, **Fernet-encrypted** (AES-128-CBC + HMAC-SHA256) when `BACKUP_ENCRYPTION_KEY` is set. A SHA-256 manifest is checked before restore. Restore requires an explicit `confirm: true` and an admin. |
| Dataset integrity | SHA-256 recorded at upload and re-checked against the stored copy (**Verify checksum**). |
| Tokens at rest | Refresh and reset tokens are stored only as SHA-256 hashes. |
| Restricted datasets | Uploads marked *restricted* are refused unless `DATA_ENCRYPTION_KEY` is set. The original file and every partition are **Fernet-encrypted** and stored with a `.enc` suffix in the HDFS `secure/` zone. Checksum verification decrypts and hashes the plaintext, so tampering shows as `authentication-failed`. Analysts cannot see restricted datasets, and MapReduce refuses them. |
| Data in transit | The Apache gateway (`infra/apache/`) accepts TLS 1.2/1.3 only (HIGH ciphers), redirects HTTP to HTTPS and sends HSTS and a Content-Security-Policy. The backend instances listen on 127.0.0.1 only, and the refresh cookie is `Secure` behind the gateway. |
| Personal data | Privacy notice (`GET /api/privacy`) with consent and its version recorded at registration. **Export**: `GET /api/auth/me/export` returns every record about the user (no hashes or tokens). **Erasure**: `POST /api/auth/me/erase` (password + typed confirmation) or an admin's `POST /api/users/{id}/erase`; the last administrator cannot be erased. **Retention**: sign-in history 365 days, audit log 730, system events 90, read notifications 180 (configurable), applied daily. |
| Simulated data | Flagged at every layer so it can't be mistaken for real observations (see `ASSUMPTIONS.md`). |

## 5. HTTP hardening

- Every response sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, a `Permissions-Policy` that turns off camera, microphone, geolocation, payment and USB, and `Cross-Origin-Opener-Policy` / `Cross-Origin-Resource-Policy: same-origin`. `Strict-Transport-Security` is added when secure cookies are on.
- API responses carry `Cache-Control: no-store` and `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'`, so personal and restricted data is never cached by the browser or rendered as a page.
- **Cross-site request blocking.** A state-changing request (POST, PUT, PATCH, DELETE) that carries an `Origin` header must come from the site itself or a configured front-end origin; anything else, including `Origin: null`, is refused with 403. This protects the cookie-based refresh endpoint against CSRF on top of `SameSite=Lax`.
- **Body size cap.** Non-upload request bodies are limited to `MAX_JSON_BODY_KB` (2 MB by default, 413 above it); file uploads keep their own `MAX_UPLOAD_MB` limit.
- **Interactive API docs** (`/docs`, `/redoc`, `/openapi.json`) are switched off in production unless `API_DOCS_ENABLED=true`. Behind the gateway they are not proxied in any case. The backends run with `--no-server-header`.
- **Idle sign-out.** A browser session ends after `SESSION_IDLE_MINUTES` (30 by default) without keyboard, mouse or touch activity, with a warning one minute before. Activity in any tab keeps all tabs signed in.
- **No technical errors in the interface.** Messages shown to users pass through one translator (`errorMessage` in `frontend/src/lib/api.ts`): server errors, validation internals, stack traces and anything resembling code become plain-language messages; uncaught browser errors produce a single friendly notification; the page error boundary never prints the exception. The production build contains no source maps and strips `console.log/info/debug`.
- **Real-time alert pushes are scoped.** Admin-only alerts are pushed only to administrators' sockets and personal-rule alerts only to their owner; internal fields (`dedupe_key`, `rule_id`, assignee) are removed from the pushed payload.
- CORS is limited to the configured frontend origins, with credentials.
- The Apache gateway (and the Vite dev server while developing) proxies `/api` and `/ws`, so the refresh cookie stays same-origin.
- The gateway access log records the path without the query string, so the WebSocket access token is never written to disk.
- Unhandled exceptions return a generic `Internal server error`. The details go to the server log and the `system_events` collection (System Monitoring → System events), never to the client.
- The WebSocket requires a valid access token in the connect URL. Stream data is sent only to users with `stream:read`.

## 6. Audit and monitoring

- Every successful state-changing request (POST, PUT, PATCH, DELETE) by a signed-in user is written to `audit_logs` (user, method, route, status, IP). Admins view it in **System Monitoring → Audit log**.
- Audit-write failures are logged and don't break the request. There is no API to disable or delete audit records.
- Warnings and errors are captured to `system_events`, and job or ingestion failures raise admin alerts.

## 7. Known limitations and residual risks

- The rate limiter is in-memory and per instance. With two instances behind the gateway the effective limit doubles; a shared store such as Redis would make it global.
- MongoDB Community has no at-rest encryption. Restricted rows loaded into MongoDB rely on access control; use an encrypted volume or MongoDB Enterprise/Atlas encryption in production.
- The gateway certificate is self-signed for `localhost`. Replace it with a CA-issued certificate in production.
- No multi-factor authentication. No CAPTCHA on registration; rely on rate limiting, or disable self-registration for closed deployments.
- The development WebHDFS, YARN and Kafka run without Kerberos or TLS and listen on localhost only. See `DEPLOYMENT_GUIDE.md` §3 for production hardening.
- The development seed passwords are public in `.env.example`. Change them in any shared deployment.
- The JWT secret is symmetric (HS256). Rotating it signs everyone out, which is acceptable for this scale.



::: {custom-style="Chapter Label"}
CHAPTER 18
:::

# Roles and permissions

::: {custom-style="Chapter Lead"}
Exactly what each role can do, and how the platform enforces it.
:::



## Two roles, 29 permissions

EarthScape has two roles. **Analysts** hold 16 permissions: everything needed to explore, analyse, forecast, report
and raise alerts for themselves. **Administrators** hold all 29: the analyst set plus 13 that change data, the
system or other people's accounts.

| Permission | Allows | Where it shows | Analyst | Admin |
|---|---|---|---|---|
| `datasets:read` | See the dataset catalogue, profiles and logs | Data Ingestion (read) | ✓ | ✓ |
| `data:explore` | Query observations by station, date and granularity | Data Explorer, Geospatial | ✓ | ✓ |
| `data:export` | Download data as CSV, Excel or Parquet | Explorer, dataset exports | ✓ | ✓ |
| `jobs:read` | See processing jobs and their results | Big Data Processing (read) | ✓ | ✓ |
| `analytics:run` | Use analytics results in dashboards | Overview, Monitoring | ✓ | ✓ |
| `ml:read` | See models, metrics and correlations | Machine Learning (read) | ✓ | ✓ |
| `predictions:run` | Generate forecasts | Predictions | ✓ | ✓ |
| `anomalies:read` | See detected anomalies | Anomaly Detection | ✓ | ✓ |
| `anomalies:investigate` | Change an anomaly's review status and add notes | Anomaly Detection | ✓ | ✓ |
| `reports:create` | Generate reports | Reports | ✓ | ✓ |
| `reports:read` | Download reports from the archive | Reports | ✓ | ✓ |
| `alerts:read` | See alerts and acknowledge them | Alerts & Notifications | ✓ | ✓ |
| `alerts:personal` | Create personal alert rules | Alert rules | ✓ | ✓ |
| `support:create` | Raise and follow own support tickets | Support Center | ✓ | ✓ |
| `stream:read` | Receive the live sensor stream | Climate Monitoring | ✓ | ✓ |
| `profile:manage` | Edit own profile, password, sessions, privacy | Settings | ✓ | ✓ |
| `users:manage` | Create, edit, deactivate and erase users | User Management |  | ✓ |
| `roles:manage` | Change a user's role | User Management |  | ✓ |
| `datasets:manage` | Upload, delete and re-process datasets; browse HDFS | Data Ingestion |  | ✓ |
| `ingestion:configure` | Change ingestion settings and mappings | Data Ingestion, Settings |  | ✓ |
| `jobs:execute` | Run, cancel and retry MapReduce jobs | Big Data Processing |  | ✓ |
| `ml:manage` | Train, activate and schedule models | Machine Learning |  | ✓ |
| `alerts:configure` | Create global alert rules; see system alerts | Alert rules |  | ✓ |
| `monitoring:read` | See service health, performance and availability | System Monitoring |  | ✓ |
| `settings:manage` | Change system settings; schedule maintenance | Settings → System |  | ✓ |
| `support:manage` | Handle all tickets; internal notes | Support Center |  | ✓ |
| `stream:control` | Start and stop the stream; flush to HDFS | Climate Monitoring |  | ✓ |
| `backups:manage` | Create, verify and restore backups | Settings → Backups |  | ✓ |
| `audit:read` | Read the audit log | System Monitoring |  | ✓ |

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



![**Figure 39.** Every request carries a short-lived access token; the server checks the token, the user's current role and the route's permission.](diagrams/auth.png){width=16.8cm}




::: {custom-style="Chapter Label"}
CHAPTER 19
:::

# API reference

::: {custom-style="Chapter Lead"}
How to call the EarthScape API, and the permission required by every route.
:::



## Conventions

- **Base path:** `/api`. All requests and responses are JSON unless a file is uploaded or downloaded.
- **Authentication:** `Authorization: Bearer <access token>`, from `POST /api/auth/login` (15 minutes). The refresh
  token is an httpOnly cookie rotated by `POST /api/auth/refresh`.
- **Errors:** `{"detail": "message", "errors": [{"field": "...", "message": "..."}]}` with the usual status codes
  (400, 401, 403, 404, 409, 413, 422, 423, 429, 5xx).
- **WebSocket:** `GET /ws?token=<access token>`, with channels `stream`, `jobs`, `notifications` and `system`.
- **Interactive docs:** `/docs` on an instance in development; switched off in production unless enabled.

## Routes by group

The tables below are generated from the running application (125 operations). *public* routes need no token;
*authenticated* routes need any signed-in user (object-level checks may still apply).



## admin

| Method | Path | Permission |
|---|---|---|
| GET | `/api/admin/audit` | audit:read |
| GET | `/api/admin/backups` | backups:manage |
| POST | `/api/admin/backups` | backups:manage |
| POST | `/api/admin/backups/{backup_id}/restore` | backups:manage |
| POST | `/api/admin/backups/{backup_id}/verify` | backups:manage |
| GET | `/api/admin/overview` | users:manage |
| GET | `/api/admin/permissions` | authenticated |
| GET | `/api/admin/settings` | settings:manage |
| PUT | `/api/admin/settings` | settings:manage |

## alerts

| Method | Path | Permission |
|---|---|---|
| GET | `/api/alerts` | alerts:read |
| GET | `/api/alerts/rules` | alerts:read |
| POST | `/api/alerts/rules` | alerts:personal |
| DELETE | `/api/alerts/rules/{rule_id}` | alerts:personal |
| PUT | `/api/alerts/rules/{rule_id}` | alerts:personal |
| POST | `/api/alerts/rules/{rule_id}/test` | alerts:personal |
| POST | `/api/alerts/{alert_id}/action` | alerts:read |

## analytics

| Method | Path | Permission |
|---|---|---|
| GET | `/api/analytics/emissions` | data:explore |
| GET | `/api/analytics/explore` | data:explore |
| GET | `/api/analytics/explore/summary` | data:explore |
| GET | `/api/analytics/exports/tableau` | data:export |
| GET | `/api/analytics/exports/tableau/{view}` | data:export |
| GET | `/api/analytics/geo` | data:explore |
| GET | `/api/analytics/ingestion-activity` | data:explore |
| GET | `/api/analytics/monthly-heatmap` | data:explore |
| GET | `/api/analytics/overview` | data:explore |
| GET | `/api/analytics/precipitation` | data:explore |
| GET | `/api/analytics/quality` | data:explore |
| GET | `/api/analytics/regional` | data:explore |
| GET | `/api/analytics/search` | authenticated |
| GET | `/api/analytics/temperature-trend` | data:explore |

## auth

| Method | Path | Permission |
|---|---|---|
| POST | `/api/auth/change-password` | authenticated |
| POST | `/api/auth/forgot-password` | public |
| POST | `/api/auth/login` | public |
| GET | `/api/auth/login-history` | authenticated |
| POST | `/api/auth/logout` | public |
| GET | `/api/auth/me` | authenticated |
| PATCH | `/api/auth/me` | authenticated |
| POST | `/api/auth/me/erase` | authenticated |
| GET | `/api/auth/me/export` | authenticated |
| POST | `/api/auth/refresh` | public |
| POST | `/api/auth/register` | public |
| POST | `/api/auth/reset-password` | public |
| GET | `/api/auth/sessions` | authenticated |

## compliance

| Method | Path | Permission |
|---|---|---|
| GET | `/api/admin/retention` | settings:manage |
| POST | `/api/admin/retention/run` | settings:manage |
| GET | `/api/maintenance` | public |
| POST | `/api/maintenance` | settings:manage |
| DELETE | `/api/maintenance/{window_id}` | settings:manage |
| GET | `/api/monitoring/availability` | monitoring:read |
| GET | `/api/monitoring/instances` | monitoring:read |
| GET | `/api/privacy` | public |
| POST | `/api/users/{user_id}/erase` | users:manage |

## datasets

| Method | Path | Permission |
|---|---|---|
| GET | `/api/datasets` | datasets:read |
| POST | `/api/datasets/upload` | datasets:manage |
| DELETE | `/api/datasets/{dataset_id}` | datasets:manage |
| GET | `/api/datasets/{dataset_id}` | datasets:read |
| POST | `/api/datasets/{dataset_id}/commit` | datasets:manage |
| GET | `/api/datasets/{dataset_id}/export` | data:export |
| GET | `/api/datasets/{dataset_id}/preview` | datasets:read |
| POST | `/api/datasets/{dataset_id}/verify` | datasets:manage |

## health

| Method | Path | Permission |
|---|---|---|
| GET | `/api/health` | public |

## machine-learning

| Method | Path | Permission |
|---|---|---|
| GET | `/api/ml/anomalies` | anomalies:read |
| POST | `/api/ml/anomalies/run` | ml:manage |
| GET | `/api/ml/anomalies/summary` | anomalies:read |
| PATCH | `/api/ml/anomalies/{anomaly_id}` | anomalies:investigate |
| POST | `/api/ml/correlation/run` | analytics:run |
| GET | `/api/ml/latest/{model_type}` | ml:read |
| GET | `/api/ml/models` | ml:read |
| GET | `/api/ml/models/{model_id}` | ml:read |
| POST | `/api/ml/models/{model_id}/activate` | ml:manage |
| POST | `/api/ml/predict` | predictions:run |
| GET | `/api/ml/predictions` | ml:read |
| GET | `/api/ml/predictions/{prediction_id}` | ml:read |
| GET | `/api/ml/schedule` | ml:read |
| POST | `/api/ml/schedule/run` | ml:manage |
| GET | `/api/ml/tasks` | ml:read |
| POST | `/api/ml/train/impact` | ml:manage |
| POST | `/api/ml/train/trend` | ml:manage |

## monitoring

| Method | Path | Permission |
|---|---|---|
| GET | `/api/monitoring/events` | monitoring:read |
| GET | `/api/monitoring/health` | monitoring:read |
| GET | `/api/monitoring/history` | monitoring:read |
| GET | `/api/monitoring/jobs` | monitoring:read |
| GET | `/api/monitoring/metrics` | monitoring:read |

## notifications

| Method | Path | Permission |
|---|---|---|
| GET | `/api/notifications` | authenticated |
| POST | `/api/notifications/read-all` | authenticated |
| POST | `/api/notifications/{notification_id}/read` | authenticated |

## processing

| Method | Path | Permission |
|---|---|---|
| GET | `/api/jobs` | jobs:read |
| POST | `/api/jobs` | jobs:execute |
| GET | `/api/jobs/cluster` | jobs:read |
| GET | `/api/jobs/definitions` | jobs:read |
| GET | `/api/jobs/{job_id}` | jobs:read |
| POST | `/api/jobs/{job_id}/cancel` | jobs:execute |
| GET | `/api/jobs/{job_id}/results` | jobs:read |
| POST | `/api/jobs/{job_id}/retry` | jobs:execute |

## reports

| Method | Path | Permission |
|---|---|---|
| GET | `/api/reports` | reports:read |
| POST | `/api/reports` | reports:create |
| GET | `/api/reports/types` | reports:read |
| DELETE | `/api/reports/{report_id}` | reports:create |
| GET | `/api/reports/{report_id}/download` | reports:read |

## storage

| Method | Path | Permission |
|---|---|---|
| DELETE | `/api/storage` | datasets:manage |
| GET | `/api/storage/browse` | datasets:manage |
| GET | `/api/storage/download` | datasets:manage |
| GET | `/api/storage/stations` | authenticated |
| GET | `/api/storage/status` | datasets:read |

## streaming

| Method | Path | Permission |
|---|---|---|
| GET | `/api/stream/events` | stream:read |
| POST | `/api/stream/events` | stream:control |
| POST | `/api/stream/flush` | stream:control |
| POST | `/api/stream/pause` | stream:read |
| GET | `/api/stream/sensors` | stream:read |
| POST | `/api/stream/simulator/start` | stream:control |
| POST | `/api/stream/simulator/stop` | stream:control |
| GET | `/api/stream/status` | stream:read |
| GET | `/api/stream/throughput` | stream:read |

## support

| Method | Path | Permission |
|---|---|---|
| GET | `/api/support/tickets` | support:create |
| POST | `/api/support/tickets` | support:create |
| GET | `/api/support/tickets/{ticket_id}` | support:create |
| PATCH | `/api/support/tickets/{ticket_id}` | support:create |
| POST | `/api/support/tickets/{ticket_id}/messages` | support:create |

## users

| Method | Path | Permission |
|---|---|---|
| GET | `/api/users` | users:manage |
| POST | `/api/users` | users:manage |
| GET | `/api/users/{user_id}` | users:manage |
| PATCH | `/api/users/{user_id}` | users:manage |
| GET | `/api/users/{user_id}/datasets-access` | users:manage |
| POST | `/api/users/{user_id}/reset-credentials` | users:manage |
| POST | `/api/users/{user_id}/revoke-sessions` | users:manage |





::: {custom-style="Chapter Label"}
CHAPTER 20
:::

# Installation, deployment and operations

::: {custom-style="Chapter Lead"}
Setting EarthScape up on a development machine, running it behind the gateway, and keeping it healthy.
:::




The verified setup is **Windows 10/11 64-bit + WSL 2 (Ubuntu)** on a 16 GB RAM machine. Linux and macOS work too: run the big-data services natively and set `HADOOP_SHELL_PREFIX="bash -lc"` and `PATH_TRANSLATION=none`.

Choose a profile:

| | Lightweight | Full (big-data) |
|---|---|---|
| Services | MongoDB, FastAPI backend, React frontend | + HDFS, YARN (MapReduce), Kafka in WSL |
| RAM used | ~1.5 GB | ~6 GB |
| Storage | `backend/var/storage` (local) | HDFS via WebHDFS |
| MapReduce | the same mapper/reducer scripts on the local runner, labelled *not distributed* | Hadoop Streaming on YARN |
| Streaming | in-process bus, labelled as such | Kafka |
| Setup time | ~10 min | ~30 min plus ~1.3 GB of downloads |

## 1. Prerequisites (both profiles)

| Software | Version used | Notes |
|---|---|---|
| Python | 3.12+ (developed on 3.14) | `python --version` |
| Node.js | 22+ (developed on 24) | `node --version` |
| MongoDB Community | 8.x | Running as a service on `127.0.0.1:27017` |
| Git Bash or PowerShell | — | Commands below are PowerShell unless marked `bash` |

## 2. Backend

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env`:
- `JWT_SECRET`: generate one with `python -c "import secrets;print(secrets.token_urlsafe(48))"`.
- `BACKUP_ENCRYPTION_KEY`: generate one with `python -c "from cryptography.fernet import Fernet;print(Fernet.generate_key().decode())"`.
- **Lightweight profile**: set `STORAGE_BACKEND=local`, `MAPREDUCE_ENGINE=local`, `KAFKA_ENABLED=false`.

Create the demo accounts and the default alert rules. The credentials are listed in `.env.example`; change them for any shared deployment.

```powershell
.venv\Scripts\python -m scripts.seed
```

## 3. Frontend

```powershell
cd frontend
npm ci
```

## 4. Big-data services in WSL (full profile only)

1. Install WSL with Ubuntu (`wsl --install -d Ubuntu`) and give WSL enough memory. Create or edit `%UserProfile%\.wslconfig`:

   ```ini
   [wsl2]
   memory=8GB
   processors=4
   ```

2. Download these into `~/earthscape-infra/dl/` inside WSL (bash) and check the published SHA-512 checksums:
   - Temurin JDK 11 (Linux x64) → `jdk11.tar.gz`
   - Hadoop 3.4.3 → `hadoop-3.4.3.tar.gz` (https://downloads.apache.org/hadoop/common/hadoop-3.4.3/)
   - Kafka 3.9.1 (Scala 2.13) → `kafka_2.13-3.9.1.tgz` (https://downloads.apache.org/kafka/3.9.1/)

3. Install Python 3 in WSL for the streaming mappers (`sudo apt install -y python3`), then run the one-time setup:

   ```bash
   bash /mnt/c/<path-to>/Earth_Scape/infra/scripts/setup-wsl.sh
   ```

   This unpacks everything, copies `infra/hadoop/etc/*.xml` (single node; YARN capped at 3 GB / 4 vcores, 512 MB containers), formats the NameNode and formats Kafka KRaft storage.

4. Start, check and stop the services:

   ```bash
   bash infra/scripts/start-wsl.sh            # all; or: hdfs | yarn | kafka
   bash infra/scripts/status-wsl.sh
   bash infra/scripts/stop-wsl.sh             # all; or one service
   ```

   `start-wsl.sh` creates the HDFS layout `/earthscape/{raw,processed,analytics,predictions,reports,models,jobs,backups}` and the Kafka topic `earthscape.sensors.raw` (3 partitions). UIs: NameNode http://localhost:9870 · YARN http://localhost:8088.

5. Leave `HADOOP_ENV_SCRIPT` empty in `backend/.env`; the backend derives the WSL path of `infra/scripts/env.sh` itself.

## 5. Run

```powershell
cd backend; .venv\Scripts\python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
cd frontend; npm run dev
```

Open http://localhost:5173 and sign in. Interactive API docs are at http://127.0.0.1:8000/docs.

## 6. Load the real climate data (optional, recommended)

The loader talks to the running backend API, so start the backend first (section 5).

```powershell
python scripts\fetch_climate_data.py                       # NOAA GHCN-Daily (11 stations) + OWID CO2 → data/raw/
cd backend
.venv\Scripts\python -m scripts.load_demo_data              # ingest both datasets through the normal pipeline
.venv\Scripts\python -m scripts.load_demo_data --jobs       # run the 5 MapReduce jobs (Hadoop if available)
.venv\Scripts\python -m scripts.load_demo_data --ml         # train trend, anomaly, correlation and impact models
```

Without internet access, upload the files in `data/samples/` from **Data Ingestion → Upload & validate** instead.

## 7. Verify

```powershell
cd backend; .venv\Scripts\python -m pytest -q     # 69 tests, isolated database
cd frontend; npm test; npm run build             # 15 tests + type-check/build
```

**System Monitoring → Service health** should show API, MongoDB, HDFS, YARN and Kafka as *Up* in the full profile. Impala shows *Not installed* unless you deploy it (`infra/impala/`).

## 8. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| Backend exits with `[WinError 10048]` | Port 8000 is in use: `Get-NetTCPConnection -LocalPort 8000` and stop that process. |
| Kafka shows *in-process* transport | Broker unreachable from Windows. Check `KAFKA_OPTS=-Djava.net.preferIPv4Stack=true` in `env.sh`, restart with `stop-wsl.sh kafka; start-wsl.sh kafka`, and test with `Test-NetConnection 127.0.0.1 -Port 9092`. |
| HDFS *unavailable* / uploads fail | `bash infra/scripts/status-wsl.sh`. NameNode may still be in safe mode for ~30 s after start. Use `127.0.0.1`, not `localhost`, in `HDFS_URL`. |
| Hadoop job fails with `PipeMapRed … subprocess failed` | Python 3 missing in WSL, or a mapper error. Open the job's **Logs** tab or the YARN UI at http://localhost:8088. |
| A job stays *running* after the backend was killed | The next backend start kills the orphaned YARN application and marks the job failed (use **Retry**). |
| `wsl` commands from Git Bash mangle paths | Prefix with `MSYS_NO_PATHCONV=1`. |
| NetCDF4 upload: "No module named h5py" | `pip install -r requirements.txt` again (`h5py` is required). |
| Map shows no tiles | The basemap needs internet access to `tile.openstreetmap.org`. |
| Password-reset email not received | No SMTP in development: emails are written to `backend/var/outbox/*.eml`. |



This guide covers running EarthScape beyond a single developer machine. **Run and verified:** the Windows + WSL single-node deployment in `INSTALLATION_GUIDE.md`, and the Apache HTTPS gateway with two load-balanced backend instances (§6). The Docker Compose template (§2) and multi-node Hadoop (§4) have not been run here; treat them as starting points that still need testing.

## 1. Resource budget on a 16 GB machine

All services together fit in about 6 GB. They are capped so that ML training and the browser keep headroom.

| Component | Limit | Where it is set |
|---|---|---|
| HDFS NameNode / DataNode, YARN RM / NM daemons | 768 MB heap each | `infra/scripts/env.sh` (`HADOOP_HEAPSIZE_MAX`) |
| YARN containers in total | 3,072 MB, 4 vcores | `infra/hadoop/etc/yarn-site.xml` |
| Map / reduce / AM container | 512 MB (JVM `-Xmx384m`) | `infra/hadoop/etc/mapred-site.xml` |
| Kafka broker | 512 MB heap | `env.sh` (`KAFKA_HEAP_OPTS`) |
| MongoDB WiredTiger cache | default (50 % of RAM−1 GB); set `--wiredTigerCacheSizeGB 0.5` on small hosts | `mongod.cfg` / Compose |
| Backend | ~300 MB idle; ML training peaks around 1 GB (random forest, `n_jobs=-1`) | — |
| WSL VM | 8 GB, 4 processors | `%UserProfile%\.wslconfig` |

Avoid running ML training, all five MapReduce jobs and the simulator at the same time on 16 GB. The UI does not block this, but jobs will queue in YARN.

## 3. Production hardening checklist

| Area | Action |
|---|---|
| TLS | Terminate HTTPS at the Apache gateway (§6) or another load balancer, with a CA-issued certificate. Set `COOKIE_SECURE=true` so the refresh cookie is only sent over HTTPS. |
| Secrets | Generate a fresh `JWT_SECRET` (≥ 32 chars) and Fernet `BACKUP_ENCRYPTION_KEY`. Keep them in a secret store, never in the repository. Back up the Fernet key separately: encrypted backups cannot be restored without it. |
| Seed accounts | Change or remove the development seed accounts after first sign-in (`SEED_*` variables). |
| CORS | Set `CORS_ORIGINS` to the real frontend origin only. |
| MongoDB | Enable authentication (`MONGO_URI` with a user that has readWrite on `earthscape`), bind to a private interface, and use a replica set for durability. |
| Hadoop | Enable Kerberos and HDFS permissions for multi-user clusters. WebHDFS here uses simple auth (`user.name=earthscape`). |
| Kafka | Add SASL/TLS listeners. The development broker is PLAINTEXT on localhost. |
| Mail | Replace the `.eml` outbox (`services/mailer.py`) with an SMTP relay. |
| Processes | Run each uvicorn instance under a supervisor (systemd, NSSM, or the Compose `restart:` policy) with `--workers 1 --proxy-headers --forwarded-allow-ips <gateway IP>`, and give each a unique `INSTANCE_NAME` and its own `INSTANCE_URL`. Singleton services (Kafka consumer, simulator, backups, model refresh, retention) run on the elected leader only; other instances take over within the lease time (20 s) if it stops. |
| Monitoring | Point an external probe at `GET /api/health`. It returns 200 with `status: ok` when MongoDB is reachable and 503 otherwise. |
| Backups | Scheduled every `BACKUP_INTERVAL_HOURS` (default 24), retention `BACKUP_RETENTION` (default 7), copied to HDFS `backups/`. Test a restore regularly on a non-production database. |

## 4. Scaling out (multi-node Hadoop)

1. Point `HDFS_URL` and `YARN_URL` at the cluster's NameNode and ResourceManager, and install the Hadoop 3.4 client plus Python 3 on the backend host.
2. Set `HADOOP_SHELL_PREFIX="bash -lc"` and `PATH_TRANSLATION=none` on Linux, and `HADOOP_ENV_SCRIPT` to a script that exports `HADOOP_HOME` and `PATH`.
3. Raise `dfs.replication` (currently 1) and `mapreduce.job.reduces` (currently 2) to suit the cluster.
4. Deploy Impala against the same HDFS and run `infra/impala/earthscape_ddl.sql` for SQL access and Tableau live connections.

No code changes are needed: jobs use Hadoop Streaming, and all paths are relative to `HDFS_ROOT`.

## 5. Upgrades and rollback

- Database schema changes are additive. `ensure_schema()` creates collections, validators and indexes at startup without dropping anything.
- Take a backup (**Settings → Backups → Create backup**) before upgrading. Roll back by deploying the previous build and restoring that backup.
- Model versions are never deleted. Re-activate an earlier version from **Machine Learning → Model registry** if a new model performs worse.

## 6. Apache HTTPS gateway and load balancer (run and verified on the development machine)

`infra/apache/earthscape-gateway.conf` runs Apache HTTP Server 2.4 as a stand-alone process. It does not change XAMPP's own configuration.

| Port | Role |
|---|---|
| `https://localhost:8443` | TLS 1.2/1.3, HSTS, CSP; serves `frontend/dist`; `/api` → `balancer://earthscape_api`, `/ws` → `balancer://earthscape_ws` |
| `http://localhost:8080` | 301 redirect to HTTPS |
| `127.0.0.1:8000`, `:8001` | Backend instances `api-1`, `api-2` (`--proxy-headers`) |
| `https://localhost:8443/balancer-manager` | Balancer status, local access only |

```powershell
cd frontend; npm run build; cd ..
powershell -ExecutionPolicy Bypass -File infra\apache\start-gateway.ps1      # creates the cert, starts api-1, api-2 and Apache
powershell -ExecutionPolicy Bypass -File infra\apache\restart-backends.ps1   # after a backend code change
powershell -ExecutionPolicy Bypass -File infra\apache\start-gateway.ps1 -Stop
```

- **Balancing**: `byrequests`, with an active health check of `GET /api/health` every 5 s (2 failures take a member out). Every response carries `X-Served-By`, and the access log records `backend=` and `served_by=`.
- **Leader election**: a lease document in `cluster_locks`, renewed every 5 s. The leader runs the singleton services. Followers forward `/api/stream/*` requests to it and show its Kafka state.
- **WebSocket fan-out**: each broadcast is written to the capped `event_bus` collection and relayed by the other instances, so a client connected to any instance receives every event.
- **Verified on 2026-12-21**: 10 requests were split 5/5. After the leader was killed, 36 of 36 requests succeeded and api-2 took over in 19 s with the Kafka consumer. An ML task event published on api-2 reached a socket connected to api-1. Sign-in cookies were `Secure`.
- **Scaling out**: start another instance with its own `INSTANCE_NAME`, `INSTANCE_URL` and port, and add a `BalancerMember` line to both balancers.
- The certificate is self-signed for `localhost` (`infra/apache/certs/`, git-ignored). Browsers warn until it is trusted. Use a CA-issued certificate in production.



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


::: {custom-style="Chapter Label"}
CHAPTER 21
:::

# Testing and quality

::: {custom-style="Chapter Lead"}
What was tested, how, and what the tests found.
:::




_Run date: 2026-12-21 · Windows 11 Pro, Python 3.14, Node 24, MongoDB 8.2, Hadoop 3.4.3 + Kafka 3.9.1 in WSL 2 Ubuntu_

## 1. Summary

| Suite | Command | Result |
|---|---|---|
| Backend unit + API integration (pytest) | `cd backend; .venv\Scripts\python -m pytest -q` | **100 passed** in ~37 s |
| Frontend unit + component (Vitest + Testing Library) | `cd frontend; npm test` | **23 passed** |
| Frontend type-check + production build | `npm run build` (`tsc -b && vite build`) | passed, no type errors |
| Hadoop/YARN end-to-end | 5 jobs submitted from the UI/API on the real cluster | 5/5 succeeded (details in §4) |
| Kafka streaming end-to-end | simulator → Kafka → consumer → WebSocket/HDFS | passed (§4) |
| Browser walkthrough | all 15 pages loaded as an administrator in the in-app browser | no render errors (§5) |

## 2. Test isolation

`backend/tests/conftest.py` gives each pytest run:
- its own MongoDB database (`earthscape_test_<random>`), dropped before and after the run;
- local storage in a temporary directory;
- Kafka and the background loops disabled;
- the local MapReduce engine;
- a fresh JWT secret and Fernet key.

After a run, the development database was confirmed unchanged (218,704 observations, 7 rules, 2 users), and no test databases or temporary folders were left behind.

Test data is a **synthetic** 3-station daily series: a seasonal cycle, a +0.3 °C/decade trend, noise, and one injected +15 °C spike. It is generated inside the test run, so expected values are known exactly. It exists only in the throw-away database. The **real** sample files in `data/samples/` are used for the multi-format parser tests.

## 3. Backend tests (100)

| File | Tests | What is verified |
|---|---:|---|
| `test_auth.py` | 9 | Public health probe. Login returns user + httpOnly refresh cookie. Wrong password and unknown user give the *same* generic 401. `/me` rejects missing or garbage tokens. **Refresh rotation and reuse detection:** replaying a rotated token revokes the session. Logout revokes access and refresh. Registration creates an ANALYST, normalises the email, enforces password policy and rejects duplicates. **Lockout** after 5 failures. **Password reset** through the email outbox: same response for unknown accounts, token single-use, new password works. |
| `test_rbac.py` | 35 | 24 admin-only operations (including maintenance scheduling, availability, user erasure, retention and forced model refresh) (users, admin, settings, backups, monitoring, job submission, model training, anomaly runs, simulator, sensor ingest, HDFS browse/delete) return **403 for analysts**. 6 return **401 without a token**. Analysts are refused uploads but can use 8 analytical endpoints. Analysts cannot create *global* alert rules (personal rules allowed). Admins cannot demote themselves. Analysts cannot see others' tickets (404). |
| `test_ingestion.py` | 17 | Format detection and content sniffing (renamed or garbage files rejected). Mapping suggestions. Profiling counts duplicates, invalid coordinates, invalid timestamps and outliers. GeoJSON coordinates preserved. **Full upload → profile → commit → ready pipeline**: record counts, region/year partitions, original stored, stations registered. Checksum verification. CSV export round-trip. Empty or invalid uploads rejected. **Simulated datasets excluded from analytics** and fully removed on delete. **7 real sample files** (CSV, JSON, Parquet, Excel, GeoJSON, NetCDF4, NetCDF3) parse and map date, coordinates and temperature. **GeoTIFF**: a synthetic georeferenced raster maps pixel centres to the right lat/lon, drops nodata and reads its date; a projected CRS is refused. |
| `test_mapreduce.py` | 6 | The real mapper/reducer scripts, run as map → sort → reduce, match independent pandas aggregates: temperature means/maxima, precipitation totals, quality row counts. Four jobs run through the API on the local engine and are labelled `engine=local`. The trend job recovers the injected +0.3 °C/decade (±0.25). Requesting `engine=hadoop` without a cluster is **refused (422), not silently substituted**. |
| `test_ml.py` | 8 | The trend ensemble beats the seasonal-naive baseline in a rolling-origin backtest on a seasonal series. Intervals are calibrated and widen beyond the backtest horizon. QC flags isolated spikes. Training is refused on fewer than 120 months. **Anomaly detection finds the injected spike** as a critical z-score anomaly, and the model records the "no ground truth" note. Retraining versions models (v1 archived, v2 active) and stores predictions. Analysts can predict but not train. |
| `test_alerts_backup_reports.py` | 7 | **Scoped real-time push:** an admin-only alert is pushed only to administrators and a personal-rule alert only to its owner, without internal fields. **Alert de-duplication:** two triggers give one alert with 2 occurrences. A below-threshold value changes nothing. **Cooldown:** a re-trigger after resolve is suppressed. Admins are notified and the simulated flag is kept. Invalid stream events are rejected and counted. **Encrypted backup → verify → delete data → restore**, with explicit confirmation required. Reports in PDF, CSV, JSON, Excel and Parquet are generated from MapReduce results and cite their source job. Operational reports are refused to analysts. |
| `test_compliance.py` | 13 | **Privacy**: registration without consent is refused; the notice is public. **Export** contains the user's records and no password hash or token hash. **Erasure** anonymises and disables the account, and the last admin cannot be erased. **Maintenance**: analysts get 403, under-24-hour notice is refused, announcing notifies every active user. **Availability**: synthetic snapshots with a 20-minute gap give the expected percentage, and excluding a maintenance window raises it. **Retention** deletes only expired records. **Champion/challenger**: promotion rule; a scheduled refresh leaves exactly one active model, keeps the champion when the retrain is identical, and does not retrain without newer data. **Cluster**: only one instance holds the leader lease until it expires; events are written to the bus; a follower reports the leader's Kafka state. **Restricted dataset**: stored encrypted (`.enc` in `secure/`), previews and verifies through decryption, hidden from analysts, refused by MapReduce. |
| `test_security.py` | 5 | **Cross-site requests blocked**: a state change from another website (or `Origin: null`) gets 403, the site itself and the configured front-end origin are allowed. Oversized JSON bodies get 413. API responses carry `no-store`, a CSP with `frame-ancestors 'none'`, `X-Frame-Options`, `Permissions-Policy` and COOP. 404s never leak tracebacks. The idle sign-out limit reaches the client. |

### Defects found by these tests and fixed

| Defect | Fix |
|---|---|
| Climate-trends **PDF report crashed** (`ValueError: truth value of an empty array`) when a table cell held a list. The reports router turned *every* `ValueError` into a 422, which hid the bug. | Added a type-safe cell formatter and a dedicated `ReportUnavailable` exception; only genuine "not available yet" cases return 422 now. |
| **NetCDF4 uploads could not be parsed**: `h5netcdf` needs `h5py`, which was missing. NetCDF3 worked. | Added `h5py` to `requirements.txt`; both NetCDF variants are now covered by tests. |

## 4. Integration on the real infrastructure

| Check | Evidence |
|---|---|
| HDFS via WebHDFS | Health: NameNode active, 1 live DataNode; `/earthscape` 98 MB in 434 files at screenshot time. Dataset originals pass SHA-256 re-verification. |
| MapReduce on YARN | Temperature 32.2 s (8,140 records), Precipitation 34.2 s (7,969), Climate Trends 28.1 s (639), Data Quality 26.1 s (48), GHG 28.1 s (137,576). Input: 219,037 map records from the HDFS raw zone. YARN: 13 apps completed, 0 failed for the final runs. |
| Kafka streaming | Simulator started from the UI: 11 simulated sensors. Events carry `transport: kafka` and `simulated: true` and reached the browser over WebSocket. **Stop & flush** wrote JSON lines to `/earthscape/raw/sensors/simulated/date=2026-12-21/`: 11 files, 1,531,577 bytes, read back directly with WebHDFS `LISTSTATUS`. |
| Stream alerts | 5 threshold alerts from thousands of events: de-duplicated, each titled "(simulated sensor)". |
| Machine learning | 11 trend models, anomaly detection (1,746), correlation and impact trained on 218,704 real observations (see `MACHINE_LEARNING_DOCUMENTATION.md`). |
| Reports | PDFs for anomalies, predictions, emissions and climate trends (45–206 KB); Excel temperature report (33 KB). |
| Backup | Manual encrypted backup: 375,056 documents, 7.2 MB, copied to HDFS `/earthscape/backups/backup-20261221T064024Z`. |
| Restart resilience | A Data Quality job was submitted to YARN (`application_1797831749008_0017`, RUNNING) and the backend process was force-killed, so the shutdown hook could not cancel it. YARN still showed the app RUNNING. On restart the backend killed it (YARN: `KILLED … killed by user astra`) and marked the job "Interrupted by backend restart; use Retry to run again". Log: `marked 1 interrupted job(s) as failed`. |

## 5. Browser verification

In the in-app browser, signed in as the administrator:
- **All 15 pages** loaded with no error-boundary activations: Overview, Climate Monitoring, Data Explorer, Geospatial Analytics, Data Ingestion, Big Data Processing, Machine Learning, Predictions, Anomaly Detection, Alerts & Notifications, Reports, Support Center, System Monitoring, User Management and Settings.
- The session survived a page reload through the refresh cookie.

Screenshots are in `docs/screenshots/`. Defects found and fixed during this pass:
- A blank page after login, caused by sorting frozen query data. Fixed by sorting copies and adding per-page error boundaries.
- Map tiles that needed an API key. Switched to OpenStreetMap with a dark CSS filter.
- A search icon overlapping the placeholder.
- A KPI value ("1005 hPa") truncated in narrow cards. Values now shrink using container queries.

## 6. Frontend tests (23)

| File | Tests | What is verified |
|---|---:|---|
| `format.test.ts` | 3 | Missing values render "—" and are never invented. Byte and duration formatting. Temperature colour scale. |
| `api.test.ts` | 4 | Query building. Bearer token attached and errors normalised. **401 → single refresh → retry** with the new token. Session dropped when refresh fails. |
| `auth.test.tsx` | 6 | Password policy (length, upper, lower, digit, symbol). Login form validates before calling the API, shows the server error, and signs in then navigates. **Registration requires ticking the privacy-notice consent** (no API call otherwise) and sends `accept_privacy: true`. |
| `rbac.test.tsx` | 4 | Analysts don't see the admin nav sections (User Management, System Monitoring). Admins see all 15. Analysts navigating directly to `/users` get "Access restricted". Signed-out visitors are redirected to sign-in. |
| `errors.test.ts` | 6 | **Users never see technical text**: friendly server messages pass through; 5xx, tracebacks, exception names and raw JavaScript errors become plain language; network, permission and rate-limit failures are explained; field errors become a readable sentence. |

## 7. Not tested and known limitations

- **Impala**, **Tableau Desktop** and **Docker** are not installed on the development machine. Their artifacts (DDL, export views, Compose template) were written against the real data layout but **not executed**. The **R** script was executed with R 4.6.2, and its results match pandas (`notebooks/climate_analysis_R_output.txt`).
- No load or performance testing beyond single-user use. Uptime is **measured** (System Monitoring → Availability) over the short period the platform has run; that is not evidence of long-term 99 % availability.
- The two-instance gateway was verified on one host (§8), not across machines.
- Analyst RBAC in the browser is covered by automated component tests (`rbac.test.tsx`) and backend 403 tests. A manual analyst browser session was not repeated in this pass.
- SMTP is not configured; emails are written to `backend/var/outbox/*.eml`.
- The single-node Hadoop cluster demonstrates real distributed execution semantics (YARN containers, HDFS blocks) but not multi-node scaling.

## 8. Gateway, load balancing and failover (2026-12-21)

Run through Apache 2.4.58 (`infra/apache/`) with two backend instances:

| Check | Result |
|---|---|
| HTTP → HTTPS | `http://localhost:8080/ml` → 301 `https://localhost:8443/ml` |
| TLS and headers | TLS accepted; `Strict-Transport-Security` and `Content-Security-Policy` present; refresh cookie has `Secure` |
| Distribution | 10 × `GET /api/health` → 5 `api-1`, 5 `api-2` (`X-Served-By`) |
| Leader-only forwarding | `GET /api/stream/status` answered correctly through either instance |
| Cross-instance WebSocket | An ML task run on `api-2` reached sockets on both `api-1` and `api-2` |
| Failover | Leader `api-1` killed: 36 of 36 requests succeeded; `api-2` became leader after 19 s and resumed the Kafka consumer |
| Token hygiene | No access token in the gateway access log |

### Defects found during this pass and fixed

| Defect | Fix |
|---|---|
| The event-bus tail loop crashed on start (`max_await_time_ms` is a cursor method, not a `find()` argument), so instances never relayed events. | Call `.max_await_time_ms()` on the cursor; cross-instance delivery verified. |
| The gateway access log recorded `?token=` from WebSocket URLs. | Log format records the path without the query string. |
| A partial month of live data made the scheduler retrain the same models every hour and publish identical "new" versions. | Track `checked_through`; keep the champion when the retrain is identical (tests added). |
| A follower instance showed Kafka as "degraded", reporting its own idle consumer. | The leader publishes its stream status with its heartbeat; followers report it (test added). |
| Toggle switches overlapped their labels (absolute knob without `left`). | Knob anchored, switch no longer shrinks. |




::: {custom-style="Chapter Label"}
CHAPTER 22
:::

# Requirements traceability

::: {custom-style="Chapter Lead"}
Every requirement of the specification, how it is implemented and the evidence that it works.
:::





Status key:
- **Done**: implemented and verified as described in the Evidence column.
- **Partial**: implemented with a stated gap.
- **Template**: artifact written but not executed in this environment.

## Functional requirements (Aptech specification)

| # | Requirement | Implementation | Status | Evidence |
|---|---|---|---|---|
| F1 | Secure authentication with roles | bcrypt, 15-min JWT, rotating httpOnly refresh cookie with reuse detection, lockout, password reset, login history, sessions | Done | `test_auth.py` (9); browser sign-in and reload |
| F2 | Role-based access control | 29-permission catalogue, `require()` on 116 of 125 routes (the 9 public routes are the auth flow, health, the privacy notice and the maintenance schedule), object-level checks, UI nav/route guards | Done | `test_rbac.py` (35); `rbac.test.tsx` (4); `scripts/route_permissions.py` |
| F3 | Ingest diverse climate datasets | CSV, JSON, GeoJSON, Excel, Parquet, NetCDF3/4, GeoTIFF; upload → profile → map → commit | Done | `test_ingestion.py` (17, including 7 real sample formats); 2 real datasets (274,973 rows) |
| F3a | Satellite imagery | Gridded NetCDF and single-band **GeoTIFF rasters** (float/int, geographic WGS 84). Georeferencing from tie-point + pixel scale or model transform, nodata removed, block-averaged to ≤ 250,000 cells, date from the TIFF tag or filename. Projected CRSs and rotated grids are refused, never guessed; multispectral scene processing is out of scope | Done | `test_ingestion.py` GeoTIFF tests (pixel → lat/lon, nodata, CRS refusal); `services/raster.py` |
| F4 | Historical and real-time sources | Batch upload + Kafka stream (simulator and `POST /api/stream/events`) | Done | Kafka transport verified end to end |
| F5 | Compatibility with climate formats | NetCDF via xarray, unit conversion °F/K → °C, flexible column mapping | Done | gridded NetCDF flattened (time × lat × lon) |
| F6 | HDFS storage | WebHDFS client; layout `/earthscape/raw, processed, analytics, predictions, reports, models, backups` | Done | NameNode health; files read back via WebHDFS |
| F7 | Partitioning strategy | `raw/<category>/source=/region=/year=` partitions; `CombineTextInputFormat` for small files | Done | HDFS browser; job input paths |
| F8 | Hadoop MapReduce for parallel processing | 5 Hadoop Streaming jobs on YARN (temperature, precipitation, trends, quality, GHG) | Done | YARN apps _0012–_0016 succeeded; `test_mapreduce.py` (6) |
| F9 | Patterns, anomalies, correlations | Trend job (OLS °C/decade), 3-method anomaly detection, Pearson/Spearman correlation | Done | 1,746 anomalies; correlation over 5,658 station-months |
| F10 | Handle missing or incomplete data | TAVG derivation, invalid rows excluded and counted, coverage threshold (80 %) for trends, Data Quality job, gaps shown not interpolated | Done | Data Quality job output; ingestion logs |
| F11 | Real-time streaming integrated with batch | Kafka consumer → alerts/WebSocket + 60 s JSONL batches into the HDFS raw zone (processable by the Quality job) | Done | 11 batch files, 1.53 MB, on HDFS |
| F12 | ML: predictive trends and impacts | Per-station decomposition ensemble (8 candidates, top-3 average), rolling-origin backtests, calibrated intervals; impact indicator classifier | Done | 11 trend models, all beat seasonal naive by 16–40 %, 95 % intervals cover 92–98 %; impact F1 0.49 (reported as weak) |
| F13 | ML: anomaly detection, trend prediction, correlation | As F9 and F12 | Done | `test_ml.py` (8) |
| F14 | Regularly update and refine models | Scheduled champion/challenger refresh on the leader instance (hourly check; retrain on new data or age); challenger promoted only if it beats the baseline and is within 10 % of the champion's RMSE; every decision recorded; manual retrain, activate and roll back | Done | `test_compliance.py` (promotion rule, scheduled refresh); ML → Auto-refresh (24 recorded decisions) |
| F15 | Interactive dashboards | 15 pages: KPIs, charts, explorer, filters, live feed | Done | browser walkthrough; screenshots |
| F16 | Visualise patterns, anomalies, predictions | Trend and heatmap charts, anomaly charts, forecast with interval, Leaflet map with real coordinates | Done | screenshots 01–09 |
| F17 | Customisable, user-friendly UI | Station/date/metric filters, dark/light theme, collapsible sidebar, global search, saved preferences | Done | browser |
| F18 | Automated threshold alerts | Rule engine for stream events, anomalies, job and ingestion failures | Done | 5 stream alerts generated |
| F19 | Configurable, real-time notifications | Global and personal rules, severity, cooldown, de-duplication, WebSocket notifications, per-user minimum severity | Done | `test_alerts_backup_reports.py` |
| F20 | Feedback and support | Tickets with categories, priorities, staff workflow, internal notes, assignment | Done | `test_rbac.py` ticket visibility |

## Non-functional requirements

| # | Requirement | Implementation | Status | Evidence |
|---|---|---|---|---|
| N1 | Performance monitoring | Request metrics (avg/p95 per route), CPU/memory/disk, job durations, 60-s snapshots per instance (35-day history) | Done | System Monitoring |
| N2 | Optimisation strategies | Indexes, CombineTextInputFormat, 2 reducers, query caching, code-split bundles, container limits | Done | `DESIGN_SPECIFICATIONS.md` §6 |
| N3 | Encryption at rest and in transit | **In transit:** Apache gateway with TLS 1.2/1.3, HSTS, HTTP→HTTPS redirect, secure cookies, `wss://`. **At rest:** restricted datasets Fernet-encrypted in the HDFS `secure/` zone; encrypted backups; hashed passwords and tokens. MongoDB Community has no at-rest encryption, so restricted rows loaded into MongoDB are protected by access control only | Done (with the stated MongoDB limit) | `test_compliance.py` (encrypted dataset); TLS check through the gateway; `SECURITY_DOCUMENTATION.md` |
| N4 | Data-protection compliance | Privacy notice and recorded consent at registration; right of access (JSON export of all personal data); right to erasure (self-service and admin, last admin protected); retention policy applied daily; least-privilege RBAC; audit trail. A formal legal review was not performed | Done (technical controls) | `test_compliance.py` (consent, export, erasure, retention); Settings → Privacy |
| N5 | 99 % uptime | Measured availability against the 99 % target (5-minute periods from every instance's health snapshots, announced maintenance excluded, incidents listed); maintenance windows announced ≥ 24 h ahead with notifications and a reminder; redundant instances with leader failover. **Only measured figures are shown; a few days of development operation are not evidence of long-term 99 %** | Done (measured, not claimed) | `test_compliance.py` (availability, maintenance); System Monitoring → Availability; failover test (0 failed requests) |
| N6 | Automated backups | Scheduled (24 h), retention 7, encrypted, SHA-256 manifest, HDFS copy, verified restore | Done | backup/verify/restore test; 375,056-document backup |
| N7 | Horizontal scaling | Stateless API instances (add a `BalancerMember`), MongoDB-backed leader election for singleton services, WebSocket events relayed between instances, ML tasks and jobs stored in MongoDB; Hadoop/Kafka scale by configuration | Done (2 instances verified on one host) | `infra/apache/`; System Monitoring → Instances; `test_compliance.py` (lease, event bus) |
| N8 | Load balancing | Apache `mod_proxy_balancer` (by requests) with active health checks (`mod_proxy_hcheck`) and WebSocket balancing (`mod_proxy_wstunnel`) | Done | 10 requests → 5 per instance; leader killed: 36/36 requests succeeded, leadership moved in 19 s; event published on api-2 delivered to a socket on api-1 |
| N9 | Environmental data standards | NetCDF/CF coordinates, GeoJSON, GHCN element semantics, WMO-style 1991–2020 normals | Done | — |
| N10 | User documentation, FAQ, tutorials | `USER_GUIDE.md` (with FAQ), walkthrough video, `VIDEO_DEMONSTRATION_SCRIPT.md` | Done | — |
| N11 | Developer documentation | Architecture, data processing, ML, database, API (generated), developer guide | Done | `docs/` |
| N12 | Video | 2 min 24 s captioned walkthrough recorded from the running platform (1440×900, H.264); reproducible with `scripts/record_walkthrough.py`. It has captions but no voice narration | Done | `docs/video/earthscape_walkthrough.mp4` |

## Specified software

| Software | Status |
|---|---|
| Hadoop, HDFS | Done: 3.4.3 single node in WSL, used for storage and all MapReduce jobs |
| MongoDB (Compass and Shell) | Done: 8.2, operational store |
| Jupyter notebook | Done: `notebooks/climate_exploration.ipynb` (cells executed) |
| RStudio | Done (R): `notebooks/climate_analysis.R` executed with R 4.6.2; output in `notebooks/climate_analysis_R_output.txt`, cross-checked against pandas. It opens and runs as is in RStudio; the RStudio IDE itself was not installed |
| Tableau | Partial: extracts and guide; Tableau not installed |
| Impala | Template: DDL in `infra/impala/`; not installed (reported honestly in monitoring) |
| Apache server | Done: Apache HTTP Server 2.4.58 as HTTPS gateway and load balancer (`infra/apache/`), serving the production build |
| Kafka (added) | Done: 3.9.1 KRaft |

## Deliverables

| Deliverable | Location |
|---|---|
| Problem definition | `docs/PROBLEM_DEFINITION.md` |
| Design specifications | `docs/DESIGN_SPECIFICATIONS.md` |
| Diagrams (architecture, context, DFD L1/L2, use case, sequence, activity, ER, ML lifecycle) | `docs/SYSTEM_ARCHITECTURE.md`, `docs/DATABASE_DESIGN.md` |
| Source code | `backend/`, `frontend/`, `infra/`, `scripts/` |
| Test data | `data/samples/` (real subsets in 7 files) + synthetic generator in `backend/tests/conftest.py` |
| Installation instructions | `docs/INSTALLATION_GUIDE.md`, `README.md` |
| ReadMe with assumptions | `ReadMe.docx`, `docs/ASSUMPTIONS.md` |
| Video | `docs/video/earthscape_walkthrough.mp4` |



::: {custom-style="Chapter Label"}
CHAPTER 23
:::

# Assumptions and limitations

::: {custom-style="Chapter Lead"}
The assumptions made while building EarthScape, and what follows from each.
:::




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



::: {custom-style="Chapter Label"}
APPENDIX A
:::

# Frequently asked questions and tutorials

::: {custom-style="Chapter Lead"}
Quick answers and step-by-step walkthroughs.
:::



EarthScape turns climate datasets and sensor streams into dashboards, maps, forecasts, anomaly reviews and reports. There are two roles:

- **Analyst**: explores data, generates forecasts and reports, reviews anomalies, manages their own alert rules and raises support tickets.
- **Administrator**: does everything an analyst does, and also uploads data, runs Hadoop jobs, trains models, runs the sensor simulator, and manages users, settings and backups.

Pages your role can't use are hidden. If you open one by link, you see **Access restricted**.

Screenshots: `docs/screenshots/`.

## Data honesty

- Simulated readings and datasets are always labelled; they are excluded from analytics and model training.
- Map coordinates come only from source data.
- Forecasts show their uncertainty and their baseline comparison.
- The impact indicator does **not** predict floods, droughts or other hazards.
- System Monitoring does not claim uptime that hasn't been measured.

## FAQ

**Why does a chart say "Local runner · not distributed"?**
That result came from the local engine, which runs the same mapper and reducer scripts outside Hadoop. Results from YARN say **Hadoop · YARN**. An administrator can rerun the job with engine *Hadoop* when the cluster is up.

**Why is a KPI or panel showing "—" or "unavailable"?**
The underlying data or service doesn't exist yet. For example, no job has run, or Kafka is stopped. EarthScape never fills gaps with estimates. Run the relevant job or start the service.

**Are the live sensor readings real?**
Readings from sensors named `SIM-…` are simulated and labelled "(simulated sensor)". They're excluded from analytics and model training.

**Why is there a gap in a station's forecast history (e.g. Moscow)?**
The source data has missing months. Gaps are shown, not interpolated, and the forecast starts from the last observed month.

**Can the platform predict floods or droughts?**
No. There's no labelled hazard data. The impact indicator estimates the chance of an unusually hot month, and its accuracy is shown on the Machine Learning page.

**I keep getting the same alert.**
Repeated triggers of one condition update a single alert, increasing its *occurrences* count. After you resolve it, the rule's cooldown suppresses new alerts. Raise the threshold or the cooldown in **Alerts → Rules** if it's too sensitive.

**My upload failed.**
Open the dataset from **Data Ingestion** and read the ingestion log. Common causes: wrong file extension for the content, no date column, or no valid coordinates. Fix the mapping and upload again.

**How do I get data into Tableau, R or Excel?**
Use **Reports** (Excel, CSV or Parquet), the dataset **Export** button, or the Tableau views described in `TABLEAU_GUIDE.md`.

## Tutorials

1. **Compare two stations' warming.** Data Explorer → select Heathrow and New Delhi → granularity *Year*, metric *Mean temp* → Chart. Then open Overview → Temperature trend for the anomaly view.
2. **Forecast next year at a station.** Predictions → choose the station model → horizon 12 → Generate forecast. Check the accuracy panel against the baseline before using the numbers.
3. **Get told about heat at a station.** Alerts & Notifications → Rules → New rule: metric *tavg_c*, operator *greater than*, threshold 35, station, severity high → Save → Test.
4. **Share a monthly briefing.** Reports → Climate trends → PDF → Generate → Download. The PDF lists its sources and limitations.


::: {custom-style="Chapter Label"}
APPENDIX B
:::

# Glossary

::: {custom-style="Chapter Lead"}
Terms used in this document.
:::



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
