# Design Specifications — EarthScape Climate Agency

## 1. Technology stack

| Layer | Choice | Reason |
|---|---|---|
| Frontend | React 19, TypeScript, Vite 8, Tailwind CSS 4, React Router, TanStack Query, React Hook Form + Zod, Recharts, Leaflet, Framer Motion, lucide icons | Typed, fast builds, server-state caching, accessible forms, open-source maps (OpenStreetMap) |
| Backend | FastAPI, Pydantic 2, Motor (async MongoDB), aiokafka, httpx (WebHDFS), pandas, pyarrow, xarray, scikit-learn, ReportLab, matplotlib | Async I/O for streaming and WebSockets; mature scientific Python stack |
| Operational store | MongoDB 8.2 | Flexible documents for profiles, results and model metadata; aggregation pipelines for dashboards |
| Data lake | HDFS 3.4.3 (WebHDFS) | Required by the specification; fault-tolerant, partitioned storage |
| Batch processing | Hadoop MapReduce (Streaming) on YARN | Required by the specification; Python mappers and reducers are easy to test |
| Streaming | Apache Kafka 3.9.1 (KRaft) | Durable, partitioned event log; no ZooKeeper |
| SQL on Hadoop | Impala DDL (`infra/impala/`) | Specification; for Tableau live connections (not deployed in development) |
| BI | Tableau-ready CSV/Parquet/Excel exports | Specification |

## 2. Architectural decisions

| Decision | Rationale | Trade-off |
|---|---|---|
| Hadoop Streaming with stdlib-only Python | Same scripts run on YARN and in tests; no Python packages needed on cluster nodes | Slightly slower than Java MapReduce |
| `CombineTextInputFormat` (128 MB splits) | Partitioned uploads create many small files; combining avoids one container per file | — |
| MongoDB as the query store next to HDFS | Interactive dashboards need indexed sub-second queries; HDFS is for bulk and batch | Normalised observations are kept in two places (HDFS partitions as the source of truth, MongoDB for serving) |
| Engine abstraction with explicit labelling | The lightweight profile can still run jobs (same scripts, local runner) without ever pretending to be Hadoop | — |
| Kafka with a visible in-process fallback | Demos keep working when the broker is down, and the UI shows the transport | Fallback events are not durable |
| In-memory access token + httpOnly rotating refresh cookie | Mitigates XSS token theft; supports theft detection | Needs the same-origin proxy (Vite/nginx) |
| Background tasks inside the API process | Simple single-node deployment | Scale-out would need a separate worker (see `DEPLOYMENT_GUIDE.md`) |
| Time-ordered validation and baselines for ML | Avoids look-ahead leakage; shows whether a model adds value | Smaller training sets |

## 3. UI design system

**Palette**

"Deep Ocean" palette, sampled from the EarthScape reference boards (21 Dec 2026; replaces the original green-slate palette), applied with the **60 · 30 · 10 rule**:

| Share | Role | Dark | Light | Used for |
|---|---|---|---|---|
| 60 % | Dominant | `#031527` / `#061E36` | `#EDF3F7` / `#E2EBF1` | Page canvas, sidebar, header |
| 30 % | Secondary | `#0A2A45` / `#0F3655`, ocean `#3FA9E0`, text `#E8F3FA` / `#93B3C7` | `#FFFFFF` / `#F3F7FA`, `#1A72A6`, `#06223A` / `#4A6579` | Cards, inputs, borders, secondary text, ocean-blue data series |
| 10 % | Accent | emerald `#00C48C`, aqua `#3EE0B5` | `#00875F`, `#00734F` | Primary actions, active navigation, focus rings, key figures, live indicators |
| — | Semantic | warning `#F5B948`, critical `#F2665F`, success `#2FCB86` | `#9A6100`, `#C93A33`, `#1A7D4F` | Meaning only (alerts, status) |

All dark-theme text/background pairs measure ≥ 4.5 : 1 (WCAG AA). White on emerald is only 2.3 : 1, so primary buttons use navy text (`--es-on-primary`, 8.2 : 1) in the dark theme. Tokens live in `frontend/src/index.css`.

**Signature elements**
- **Interactive globe** (`components/globe/Globe.tsx`): canvas orthographic projection (d3-geo) of Natural Earth land outlines. It supports drag-to-rotate with inertia, auto-rotation that pauses on interaction, zoom buttons, arrow and +/− keys, and click-to-select with an animated fly-to. Station markers use real GHCN coordinates and are coloured by each station's real mean temperature. Selecting a station on the Overview globe filters every chart on the page. The login page shows the same globe without data.
- **Motion**: page transitions, scroll-revealed cards, staggered KPI cards with count-up numbers, card hover lift with an accent glow, button shine and press feedback, a spring-animated navigation indicator, and pulsing live indicators. All of it is disabled under `prefers-reduced-motion`.

**Layout**
- Collapsible grouped sidebar (Intelligence, Data platform, Analytics, Operations, Administration), which becomes a drawer on mobile.
- Top bar with global search (Ctrl K), notifications, live-connection status, theme toggle and user menu.
- Breadcrumbs and a skip link.

**Components** (`components/ui`)
- Button, Card, PageHeader, Badge (severity, status, engine), Field, Input, Select, Textarea, Toggle.
- Modal and ConfirmDialog (focus-trapped, Esc to close), Table, Pagination, Tabs, ProgressBar, Kpi, SourceNote.
- Every data view has loading (skeleton), empty and error states.

**Accessibility**
- Labelled form controls, `role="alert"` errors, visible focus rings, keyboard-operable dialogs.
- WCAG AA contrast for text on the palette surfaces.
- Charts include tooltips and legends; key numbers are also available as tables.

**Responsiveness**: grid layouts collapse from 4 → 2 → 1 columns. KPI values scale with container queries.

## 4. Navigation and permissions

| Section | Route | Permission | Analyst |
|---|---|---|:-:|
| Overview | `/` | data:explore | ✓ |
| Climate Monitoring | `/monitoring` | stream:read | ✓ |
| Data Explorer | `/explorer` | data:explore | ✓ |
| Geospatial Analytics | `/geo` | data:explore | ✓ |
| Data Ingestion | `/ingestion` | datasets:read (upload: datasets:manage) | view |
| Big Data Processing | `/processing` | jobs:read (run: jobs:execute) | view |
| Machine Learning | `/ml` | ml:read (train: ml:manage) | view |
| Predictions | `/predictions` | ml:read, predictions:run | ✓ |
| Anomaly Detection | `/anomalies` | anomalies:read | ✓ |
| Alerts & Notifications | `/alerts` | alerts:read (global rules: alerts:configure) | personal rules |
| Reports | `/reports` | reports:read | ✓ (no operational reports) |
| Support Center | `/support` | support:create (staff actions: support:manage) | own tickets |
| System Monitoring | `/system` | monitoring:read | ✗ |
| User Management | `/users` | users:manage | ✗ |
| Settings | `/settings` | profile:manage (system: settings:manage, backups: backups:manage) | profile, security, notifications |

## 5. Interfaces

- **REST API**: 112 operations under `/api`, documented in `API_DOCUMENTATION.md` and interactively at `/docs`.
- **WebSocket** `/ws?token=`: channels `stream`, `jobs`, `notifications` and `system`.
- **HDFS**: WebHDFS REST on port 9870. **YARN**: REST on port 8088 plus the `hadoop jar` CLI. **Kafka**: topic `earthscape.sensors.raw`.
- **Exports**:
  - Datasets (CSV, Parquet, Excel).
  - Tableau views: monthly station climate, annual trends, anomalies, predictions, world emissions.
  - Reports (PDF, Excel, CSV, JSON, Parquet).

## 6. Non-functional design

| Requirement | Design |
|---|---|
| Performance | Indexed MongoDB aggregations; TanStack Query caching (30 s stale time); lazy-loaded pages and code-split chart/map/motion bundles; request metrics (avg/p95 per route) recorded and shown in System Monitoring |
| Security | See `SECURITY_DOCUMENTATION.md` |
| Reliability | Automated encrypted backups with retention and verified restore; job recovery after restart; health endpoint for probes. Uptime is **measured, not claimed** |
| Scalability | HDFS/YARN scale horizontally without code changes (see `DEPLOYMENT_GUIDE.md` §4); Kafka partitions keyed by sensor; nginx template for load balancing |
| Maintainability | Thin routers and services; typed models; 69 + 15 automated tests; generated API documentation |
