"""Themed diagrams for the EarthScape manual (deep-sea navy, sand and sun on a light page).

Drawn with Pillow so the manual needs no external renderer. Output: docs/manual/diagrams/<name>.png
    python docs/manual/build/diagrams.py
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parents[1] / "diagrams"
FONTS = Path("C:/Windows/Fonts")
NAVY, NAVY2, SEA, SAND, SAND_L, SUN, SUN2, INK, MUTED = (
    "#041A2E", "#0B2C4C", "#2F86C8", "#E3CFA4", "#F7EEDB", "#FFB72B", "#FF8A4C", "#10263D", "#5B6B7A")
BOX_FILL, BOX_LINE = "#EAF2FA", "#2F5F8A"


def font(size: int, bold: bool = False):
    for name in (("segoeuib.ttf" if bold else "segoeui.ttf"), ("arialbd.ttf" if bold else "arial.ttf")):
        p = FONTS / name
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


def wrap(d: ImageDraw.ImageDraw, text: str, f, width: int) -> list[str]:
    lines: list[str] = []
    for para in text.split("\n"):
        cur = ""
        for word in para.split(" "):
            trial = (cur + " " + word).strip()
            if d.textlength(trial, font=f) <= width or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = word
        lines.append(cur)
    return lines


class Diagram:
    def __init__(self, w: int, h: int, title: str | None = None):
        self.img = Image.new("RGB", (w, h), "white")
        self.d = ImageDraw.Draw(self.img)
        self.nodes: dict[str, tuple[int, int, int, int]] = {}
        self.top = 0
        if title:
            self.d.text((40, 26), title, font=font(34, True), fill=NAVY)
            self.d.rounded_rectangle((40, 74, 140, 80), 3, fill=SUN)
            self.top = 100

    def text_block(self, box, text, size=24, color=INK, bold=False, align="center"):
        x0, y0, x1, y1 = box
        f = font(size, bold)
        lines = wrap(self.d, text, f, x1 - x0 - 24)
        lh = int(size * 1.28)
        y = (y0 + y1) / 2 - lh * len(lines) / 2
        for ln in lines:
            tw = self.d.textlength(ln, font=f)
            x = (x0 + x1 - tw) / 2 if align == "center" else x0 + 14
            self.d.text((x, y), ln, font=f, fill=color)
            y += lh

    def group(self, x, y, w, h, title, tint="#F4F8FC", line="#9DB7CF"):
        self.d.rounded_rectangle((x, y, x + w, y + h), 26, fill=tint, outline=line, width=3)
        f = font(22, True)
        tw = self.d.textlength(title, font=f)
        self.d.rounded_rectangle((x + 22, y - 18, x + 46 + tw, y + 18), 18, fill=NAVY2)
        self.d.text((x + 34, y - 14), title, font=f, fill="#F5EFE3")

    def node(self, nid, x, y, w, h, text, kind="box", size=24):
        b = (x, y, x + w, y + h)
        self.nodes[nid] = b
        d = self.d
        if kind == "box":
            d.rounded_rectangle(b, 18, fill=BOX_FILL, outline=BOX_LINE, width=3)
            self.text_block(b, text, size)
        elif kind == "accent":
            d.rounded_rectangle(b, 18, fill=SUN, outline="#C98A0E", width=3)
            self.text_block(b, text, size, NAVY, True)
        elif kind == "dark":
            d.rounded_rectangle(b, 18, fill=NAVY2, outline=NAVY, width=3)
            self.text_block(b, text, size, "#F5EFE3")
        elif kind == "actor":
            d.rounded_rectangle(b, h // 2, fill=NAVY, outline=NAVY, width=3)
            self.text_block(b, text, size, "#FFD27A", True)
        elif kind == "store":
            e = 22
            d.rectangle((x, y + e // 2, x + w, y + h - e // 2), fill=SAND_L)
            d.ellipse((x, y + h - e, x + w, y + h), fill=SAND_L, outline="#B8975A", width=3)
            d.rectangle((x + 2, y + e // 2, x + w - 2, y + h - e // 2), fill=SAND_L)
            d.line((x, y + e // 2, x, y + h - e // 2), fill="#B8975A", width=3)
            d.line((x + w, y + e // 2, x + w, y + h - e // 2), fill="#B8975A", width=3)
            d.ellipse((x, y, x + w, y + e), fill="#EAD9B4", outline="#B8975A", width=3)
            self.text_block((x, y + e, x + w, y + h - 6), text, size)
        elif kind == "ext":
            d.rounded_rectangle(b, 18, fill="#FFF7E6", outline=SUN2, width=3)
            for i in range(x + 10, x + w - 10, 26):  # dashed inner edge to read as "outside the system"
                d.line((i, y + 6, i + 12, y + 6), fill=SUN2, width=2)
            self.text_block(b, text, size)
        elif kind == "off":
            d.rounded_rectangle(b, 18, fill="#F3F4F6", outline="#9AA4AE", width=2)
            self.text_block(b, text, size, MUTED)
        elif kind == "decision":
            cx, cy = x + w / 2, y + h / 2
            d.polygon([(cx, y), (x + w, cy), (cx, y + h), (x, cy)], fill="#FFF1CC", outline="#C98A0E")
            d.line([(cx, y), (x + w, cy), (cx, y + h), (x, cy), (cx, y)], fill="#C98A0E", width=3)
            self.text_block((x + w * 0.18, y, x + w * 0.82, y + h), text, size - 2)
        return b

    def _anchor(self, nid, side):
        x0, y0, x1, y1 = self.nodes[nid]
        return {"l": (x0, (y0 + y1) / 2), "r": (x1, (y0 + y1) / 2), "t": ((x0 + x1) / 2, y0), "b": ((x0 + x1) / 2, y1)}[side]

    def _sides(self, a, b):
        ax0, ay0, ax1, ay1 = self.nodes[a]
        bx0, by0, bx1, by1 = self.nodes[b]
        if bx0 >= ax1:
            return "r", "l"
        if bx1 <= ax0:
            return "l", "r"
        return ("b", "t") if by0 >= ay1 else ("t", "b")

    def arrowhead(self, p, q, color):
        import math
        ang = math.atan2(q[1] - p[1], q[0] - p[0])
        L = 18
        pts = [q, (q[0] - L * math.cos(ang - 0.42), q[1] - L * math.sin(ang - 0.42)),
               (q[0] - L * math.cos(ang + 0.42), q[1] - L * math.sin(ang + 0.42))]
        self.d.polygon(pts, fill=color)

    def _seg(self, p, q, color, dashed, width=4):
        if not dashed:
            self.d.line((p, q), fill=color, width=width)
            return
        import math
        L = math.dist(p, q)
        n = max(1, int(L // 22))
        for i in range(n):
            if i % 2 == 0:
                t0, t1 = i / n, min(1, (i + 1) / n)
                self.d.line(((p[0] + (q[0] - p[0]) * t0, p[1] + (q[1] - p[1]) * t0),
                             (p[0] + (q[0] - p[0]) * t1, p[1] + (q[1] - p[1]) * t1)), fill=color, width=width)

    def edge(self, a, b, label=None, sa=None, sb=None, dashed=False, both=False, color=NAVY2, lpos=0.5, size=20):
        if not sa or not sb:
            sa2, sb2 = self._sides(a, b)
            sa, sb = sa or sa2, sb or sb2
        p, q = self._anchor(a, sa), self._anchor(b, sb)
        if sa in "lr" and sb in "lr":
            mx = (p[0] + q[0]) / 2
            pts = [p, (mx, p[1]), (mx, q[1]), q] if abs(p[1] - q[1]) > 2 else [p, q]
        elif sa in "tb" and sb in "tb":
            my = (p[1] + q[1]) / 2
            pts = [p, (p[0], my), (q[0], my), q] if abs(p[0] - q[0]) > 2 else [p, q]
        elif sa in "lr":
            pts = [p, (q[0], p[1]), q]
        else:
            pts = [p, (p[0], q[1]), q]
        for s, t in zip(pts, pts[1:]):
            self._seg(s, t, color, dashed)
        self.arrowhead(pts[-2], pts[-1], color)
        if both:
            self.arrowhead(pts[1], pts[0], color)
        if label:
            import math
            segs = list(zip(pts, pts[1:]))
            s, t = max(segs, key=lambda st: math.dist(*st))
            cx, cy = s[0] + (t[0] - s[0]) * lpos, s[1] + (t[1] - s[1]) * lpos
            f = font(size)
            lines = wrap(self.d, label, f, 300)
            lh = int(size * 1.25)
            tw = max(self.d.textlength(ln, font=f) for ln in lines)
            h = lh * len(lines)
            self.d.rounded_rectangle((cx - tw / 2 - 10, cy - h / 2 - 6, cx + tw / 2 + 10, cy + h / 2 + 6), 12, fill="white", outline="#D7E2EC", width=2)
            y = cy - h / 2
            for ln in lines:
                self.d.text((cx - self.d.textlength(ln, font=f) / 2, y), ln, font=f, fill=MUTED)
                y += lh

    def path(self, pts, label=None, at=None, dashed=False, both=False, color=NAVY2, size=20, head=True):
        for a, b in zip(pts, pts[1:]):
            self._seg(a, b, color, dashed)
        if head:
            self.arrowhead(pts[-2], pts[-1], color)
        if both:
            self.arrowhead(pts[1], pts[0], color)
        if label:
            self.label(at or pts[len(pts) // 2], label, size)

    def label(self, at, text, size=20):
        f = font(size)
        lines = wrap(self.d, text, f, 320)
        lh = int(size * 1.25)
        tw = max(self.d.textlength(ln, font=f) for ln in lines)
        h = lh * len(lines)
        cx, cy = at
        self.d.rounded_rectangle((cx - tw / 2 - 10, cy - h / 2 - 6, cx + tw / 2 + 10, cy + h / 2 + 6), 12, fill="white", outline="#D7E2EC", width=2)
        y = cy - h / 2
        for ln in lines:
            self.d.text((cx - self.d.textlength(ln, font=f) / 2, y), ln, font=f, fill=MUTED)
            y += lh

    def save(self, name):
        OUT.mkdir(parents=True, exist_ok=True)
        self.img.save(OUT / f"{name}.png", optimize=True)
        print(" ", name)


def sequence(name, title, parts, msgs, w=2000):
    """parts: [(id, label)], msgs: [(from, to, text, dashed)] or ('note', text) or ('group', text)."""
    rows = len(msgs)
    h = 230 + rows * 74 + 60
    D = Diagram(w, h, title)
    n = len(parts)
    gap = (w - 120) / n
    xs = {}
    for i, (pid, label) in enumerate(parts):
        cx = 60 + gap * (i + 0.5)
        xs[pid] = cx
        D.node(pid, int(cx - gap * 0.42), D.top + 10, int(gap * 0.84), 76, label, "dark", 22)
        D._seg((cx, D.top + 86), (cx, h - 30), "#9DB7CF", True, 3)
    y = D.top + 130
    k = 1
    for m in msgs:
        if m[0] == "note":
            D.d.rounded_rectangle((90, y - 22, w - 90, y + 30), 14, fill="#FFF7E6", outline=SUN, width=2)
            D.text_block((90, y - 22, w - 90, y + 30), m[1], 20, INK)
        elif m[0] == "group":
            D.d.text((80, y - 12), m[1], font=font(20, True), fill=SUN2)
            D.d.line((80, y + 18, w - 80, y + 18), fill="#F3C88E", width=2)
        else:
            a, b, text, dashed = m
            x0, x1 = xs[a], xs[b]
            if a == b:
                D.d.line(((x0, y), (x0 + 60, y), (x0 + 60, y + 26), (x0 + 6, y + 26)), fill=NAVY2, width=3)
                D.arrowhead((x0 + 60, y + 26), (x0 + 4, y + 26), NAVY2)
                D.d.text((x0 + 72, y - 6), f"{k}. {text}", font=font(20), fill=INK)
            else:
                D._seg((x0, y + 12), (x1, y + 12), SEA if dashed else NAVY2, dashed, 3)
                D.arrowhead((x0, y + 12), (x1 + (-4 if x1 > x0 else 4), y + 12), SEA if dashed else NAVY2)
                f = font(20)
                label = f"{k}. {text}"
                lines = wrap(D.d, label, f, int(abs(x1 - x0)) - 20 if abs(x1 - x0) > 260 else 520)
                ty = y + 4 - 24 * len(lines)
                for ln in lines:
                    D.d.text(((x0 + x1) / 2 - D.d.textlength(ln, font=f) / 2, ty), ln, font=f, fill=INK)
                    ty += 24
            k += 1
        y += 74
    D.save(name)


def build():
    # 1. System architecture (layered, top to bottom)
    D = Diagram(2000, 1420, "EarthScape system architecture")
    D.node("an", 60, 140, 300, 80, "Climate Analyst", "actor")
    D.node("ad", 60, 250, 300, 80, "Administrator", "actor")
    D.node("ui", 600, 140, 800, 190, "Browser app: React 19 · Vite · TypeScript\n15 role-guarded pages · charts · maps · globe", "box", 24)
    D.node("src", 1640, 140, 320, 110, "Public data\nNOAA GHCN-Daily · OWID", "ext", 21)
    D.node("tab", 1640, 265, 320, 100, "Tableau · R", "ext", 21)
    D.node("gw", 600, 420, 800, 130, "Apache 2.4 HTTPS gateway: TLS 1.2/1.3 · HSTS · CSP · load balancer with health checks", "accent", 23)
    D.group(140, 640, 1720, 300, "Application tier (two identical FastAPI instances)")
    D.node("a1", 200, 700, 330, 120, "api-1 :8000", "dark", 24)
    D.node("a2", 570, 700, 330, 120, "api-2 :8001", "dark", 24)
    D.node("mw", 940, 690, 440, 140, "Middleware: auth · RBAC · rate limits · CSRF origin check · audit", "box", 21)
    D.node("ws", 1420, 690, 400, 140, "WebSocket hub · leader-only scheduler and Kafka consumer", "box", 21)
    D.d.text((200, 860), "Every request is answered by either instance; the leader (elected through a MongoDB lease) also runs the scheduled jobs.", font=font(20), fill=MUTED)
    D.group(60, 1040, 820, 330, "Operational store")
    D.node("mongo", 100, 1100, 380, 230, "MongoDB 8.2\nusers · datasets · observations · jobs · models · alerts · audit", "store", 21)
    D.node("bus", 520, 1100, 320, 230, "event_bus · cluster_locks · instances", "store", 21)
    D.group(940, 1040, 1000, 330, "Big-data services (WSL 2 Ubuntu)")
    D.node("hdfs", 980, 1100, 300, 230, "HDFS\nNameNode :9870\nDataNode", "box", 22)
    D.node("yarn", 1310, 1100, 300, 230, "YARN :8088\nHadoop Streaming (Python)", "box", 22)
    D.node("k", 1640, 1100, 270, 230, "Kafka 3.9\nKRaft :9092", "box", 22)
    D.path([(360, 180), (600, 180)])
    D.path([(360, 290), (600, 290)])
    D.path([(1000, 330), (1000, 420)], "HTTPS /api · /ws", (1000, 375))
    D.path([(800, 550), (800, 600), (365, 600), (365, 700)])
    D.path([(800, 600), (735, 600), (735, 700)])
    D.path([(1640, 195), (1400, 195)], "uploads", (1520, 195), dashed=True)
    D.path([(1400, 315), (1640, 315)], "exports", (1520, 315), dashed=True)
    for x, lbl in ((290, "Motor"), (680, None), (1130, "WebHDFS"), (1460, "hadoop jar"), (1775, "aiokafka")):
        D.path([(x, 940), (x, 1100 if x > 900 else 1100)], lbl, (x, 990))
    D.save("architecture")

    # 2. Context diagram
    D = Diagram(2000, 900, "Context diagram (DFD level 0)")
    D.node("p", 760, 300, 480, 280, "EarthScape Climate Intelligence Platform", "accent", 30)
    D.node("ad", 60, 200, 360, 100, "Administrator", "actor", 26)
    D.node("an", 60, 580, 360, 100, "Climate Analyst", "actor", 26)
    D.node("src", 1560, 130, 400, 130, "Public data sources\nNOAA GHCN-Daily · OWID CO₂", "ext", 22)
    D.node("sen", 1560, 320, 400, 130, "Sensors / simulator\n(simulated events labelled)", "ext", 22)
    D.node("tab", 1560, 510, 400, 110, "Tableau / R / notebooks", "ext", 22)
    D.node("mail", 1560, 680, 400, 110, "Mail (password reset)", "ext", 22)
    D.path([(420, 230), (590, 230), (590, 340), (760, 340)], "datasets, jobs, models, users, backups", (590, 285))
    D.path([(760, 400), (500, 400), (500, 300)], "health, audit, alerts", (630, 400))
    D.path([(420, 650), (590, 650), (590, 540), (760, 540)], "queries, forecasts, reports, tickets", (590, 595))
    D.path([(760, 480), (500, 480), (500, 580)], "dashboards, maps, notifications", (630, 480))
    D.path([(1560, 195), (1400, 195), (1400, 360), (1240, 360)], "CSV files", (1400, 280))
    D.path([(1560, 385), (1450, 385), (1450, 420), (1240, 420)], "JSON via Kafka", (1340, 420))
    D.path([(1240, 500), (1450, 500), (1450, 565), (1560, 565)], "extracts", (1345, 500))
    D.path([(1240, 550), (1400, 550), (1400, 735), (1560, 735)], "reset links", (1400, 650))
    D.save("context")

    # 3. DFD level 1
    D = Diagram(2000, 1300, "Data-flow diagram, level 1")
    D.node("u", 60, 150, 260, 90, "Users", "actor")
    D.node("p1", 420, 140, 380, 110, "1.0 Authenticate & authorise", "box")
    D.node("d1", 900, 130, 460, 130, "D1 users · refresh_tokens · login_history · audit_logs", "store", 21)
    D.node("p2", 420, 330, 380, 110, "2.0 Ingest & validate", "box")
    D.node("d2", 900, 330, 460, 110, "D2 HDFS /earthscape/raw", "store", 21)
    D.node("d3", 1460, 330, 480, 110, "D3 datasets · observations · stations", "store", 21)
    D.node("p3", 900, 520, 460, 110, "3.0 MapReduce processing (YARN)", "box")
    D.node("d4", 1460, 510, 480, 130, "D4 HDFS processed · analytics; D5 jobs · results", "store", 21)
    D.node("k", 60, 720, 260, 100, "Kafka topic", "ext")
    D.node("p4", 420, 715, 380, 110, "4.0 Stream processing", "box")
    D.node("d6", 420, 900, 380, 110, "D6 stream_events · sensors", "store", 21)
    D.node("p5", 1460, 715, 480, 110, "5.0 Machine learning", "box")
    D.node("d7", 1460, 900, 480, 120, "D7 models · predictions · anomalies", "store", 21)
    D.node("p6", 900, 715, 460, 110, "6.0 Alerting", "box")
    D.node("d8", 900, 900, 460, 110, "D8 alert_rules · alerts · notifications", "store", 21)
    D.node("p7", 1460, 1110, 480, 110, "7.0 Analytics, reports & exports", "accent")
    D.edge("u", "p1", None, "r", "l")
    D.edge("p1", "d1", None, "r", "l", both=True)
    D.path([(190, 240), (190, 385), (420, 385)], "file upload", (300, 385))
    D.edge("p2", "d2", None, "r", "l")
    D.edge("d2", "d3", None, "r", "l", dashed=True)
    D.edge("d2", "p3", None, "b", "t")
    D.edge("p3", "d4", None, "r", "l")
    D.edge("k", "p4", None, "r", "l")
    D.edge("p4", "d6", None, "b", "t")
    D.path([(610, 715), (610, 480), (1000, 480), (1000, 440)], "60 s batches", (800, 480))
    D.edge("p4", "p6", "events", "r", "l")
    D.edge("d4", "p5", None, "b", "t")
    D.edge("p5", "d7", None, "b", "t")
    D.edge("p5", "p6", "anomalies", "l", "r")
    D.edge("p6", "d8", None, "b", "t")
    D.edge("d7", "p7", None, "b", "t")
    D.path([(1460, 1165), (100, 1165), (100, 240)], "dashboards, reports, notifications", (800, 1165))
    D.save("dfd1")

    # 4. Ingestion pipeline
    D = Diagram(2000, 820, "Ingestion pipeline (process 2.0)")
    steps = [("f", "Uploaded file", "ext"), ("s1", "2.1 Stream to staging\nsize limit · SHA-256", "box"),
             ("s2", "2.2 Detect format\nextension + magic bytes", "box"), ("s3", "2.3 Parse\nCSV · JSON · Excel · Parquet · NetCDF · GeoTIFF", "box"),
             ("s4", "2.4 Profile\nnulls, duplicates, outliers, quality score", "box")]
    x = 40
    for sid, txt, kind in steps:
        D.node(sid, x, 170, 350, 160, txt, kind, 22)
        x += 390
    for a, b in zip([s[0] for s in steps], [s[0] for s in steps][1:]):
        D.edge(a, b)
    D.node("rev", 1600, 400, 330, 200, "2.5 Review preview + column mapping", "decision", 22)
    D.edge("s4", "rev", None, "b", "t")
    D.node("s6", 1150, 430, 380, 140, "2.6 Normalise\nunits, TAVG, dedupe, drop invalid", "box", 22)
    D.node("s7", 650, 430, 420, 140, "2.7 Store original + partitions\nraw/<cat>/source=/region=/year=/", "box", 21)
    D.node("s8", 650, 630, 420, 120, "2.8 Verify checksum (re-read from HDFS)", "box", 21)
    D.node("s9", 1150, 630, 380, 120, "2.9 Load observations + stations (real coordinates only)", "box", 21)
    D.node("ok", 120, 520, 420, 140, "datasets: status ready\n+ ingestion log", "store", 22)
    D.edge("rev", "s6", "commit", "l", "r")
    D.edge("s6", "s7", None, "l", "r")
    D.edge("s7", "s8", None, "b", "t")
    D.edge("s6", "s9", None, "b", "t")
    D.edge("s8", "ok", None, "l", "r")
    D.save("ingestion")

    # 5. Authentication sequence
    sequence("auth", "Sign-in and token refresh", [("b", "Browser"), ("a", "FastAPI /api/auth"), ("db", "MongoDB")], [
        ("b", "a", "POST /login {email, password}", False),
        ("a", "db", "find user, check lockout (5 failures → 15 min)", False),
        ("a", "a", "bcrypt verify (12 rounds)", False),
        ("group", "Valid credentials"),
        ("a", "db", "store SHA-256(refresh token), session, login_history", False),
        ("a", "b", "access token (JWT, 15 min) + httpOnly refresh cookie", True),
        ("note", "The access token lives only in memory; the refresh cookie is httpOnly, SameSite=Lax, path /api/auth"),
        ("b", "a", "GET /api/... with Bearer token", False),
        ("a", "b", "401 when expired", True),
        ("b", "a", "POST /refresh (cookie, same-site origin only)", False),
        ("a", "db", "rotate: revoke old token, issue new one", False),
        ("note", "A replayed old token revokes the whole session (theft detection)"),
        ("a", "b", "new access token + new cookie", True),
    ])

    # 6. MapReduce sequence
    sequence("mapreduce", "Running a Hadoop MapReduce job", [("ui", "Processing page"), ("api", "Jobs service"), ("y", "YARN"), ("h", "HDFS"), ("db", "MongoDB")], [
        ("ui", "api", "POST /api/jobs {job_type, datasets}", False),
        ("api", "db", "job queued", False),
        ("api", "y", "hadoop jar hadoop-streaming.jar …", False),
        ("y", "h", "read partitions, run Python mappers / reducers", False),
        ("group", "every ~2 seconds"),
        ("api", "ui", "WebSocket job_progress (map % / reduce %)", True),
        ("y", "h", "part-00000 … + _SUCCESS", False),
        ("api", "h", "read output", False),
        ("api", "db", "analytics_results + counters, job succeeded", False),
        ("api", "ui", "job_status succeeded → dashboards refresh", True),
    ])

    # 7. Streaming
    D = Diagram(2000, 820, "Real-time streaming pipeline")
    D.node("sim", 40, 160, 360, 140, "Simulator\nSIM-<station> sensors, simulated = true", "ext", 21)
    D.node("ext", 40, 360, 360, 140, "POST /api/stream/events\nreal readings, simulated = false", "ext", 21)
    D.node("p", 470, 260, 280, 140, "aiokafka producer", "box")
    D.node("t", 820, 250, 320, 160, "Kafka topic\nearthscape.sensors.raw (3 partitions)", "accent", 21)
    D.node("c", 1210, 250, 320, 160, "Consumer (leader instance)\nvalidate ranges + coordinates", "dark", 21)
    D.node("m", 1610, 130, 350, 120, "stream_events (TTL 7 d) · sensors", "store", 21)
    D.node("al", 1610, 280, 350, 110, "Alert engine: rules · dedupe · cooldown", "box", 21)
    D.node("ws", 1610, 420, 350, 100, "WebSocket 'stream' channel", "box", 21)
    D.node("hd", 1110, 620, 850, 120, "HDFS raw/sensors/simulated|live/date=YYYY-MM-DD/*.jsonl (60 s batches)", "store", 21)
    D.node("x", 600, 620, 380, 100, "rejected counter", "off", 21)
    D.edge("sim", "p", None, "r", "l")
    D.edge("ext", "p", None, "r", "l")
    D.edge("p", "t", None)
    D.edge("t", "c", None)
    D.path([(1530, 290), (1570, 290), (1570, 190), (1610, 190)])
    D.path([(1530, 330), (1610, 335)])
    D.path([(1530, 370), (1570, 370), (1570, 470), (1610, 470)])
    D.path([(1440, 410), (1440, 620)], "buffer", (1440, 515))
    D.path([(1300, 410), (1300, 560), (790, 560), (790, 620)], "invalid", (1040, 560), dashed=True)
    D.save("streaming")

    # 8. ML lifecycle
    D = Diagram(2000, 900, "Machine-learning lifecycle")
    D.node("d", 40, 170, 330, 140, "observations\n(simulated excluded)", "store", 22)
    D.node("f", 430, 170, 340, 140, "Features: monthly means, lags, rolling means, seasonality", "box", 21)
    D.node("sp", 830, 170, 340, 140, "Rolling-origin backtest folds (time-ordered)", "box", 21)
    D.node("tr", 1230, 170, 340, 140, "Train ensemble members + baselines", "box", 21)
    D.node("ev", 1630, 170, 330, 140, "Evaluate vs seasonal naive and climatology", "box", 21)
    D.node("cal", 1630, 400, 330, 140, "Calibrate 95 % interval from backtest residuals", "box", 21)
    D.node("reg", 1150, 400, 400, 160, "ml_models vN (active)\nprevious → archived\nartifact in HDFS /models", "store", 21)
    D.node("pr", 650, 400, 420, 140, "Forecast: recursive, with interval", "accent", 22)
    D.node("pd", 160, 400, 400, 140, "predictions", "store", 22)
    D.node("sch", 650, 640, 900, 170, "Scheduled refresh (leader only): retrain as a challenger when new complete months arrive; promote only if it beats the champion on the same backtest, otherwise keep the champion", "dark", 21)
    for a, b in (("d", "f"), ("f", "sp"), ("sp", "tr"), ("tr", "ev")):
        D.edge(a, b)
    D.edge("ev", "cal", None, "b", "t")
    D.edge("cal", "reg", None, "l", "r")
    D.edge("reg", "pr", None, "l", "r")
    D.edge("pr", "pd", None, "l", "r")
    D.path([(1350, 640), (1350, 560)], dashed=True)
    D.save("ml_lifecycle")

    # 9. Data model
    D = Diagram(2000, 1080, "Data model (MongoDB collections)")
    pos = {"users": (780, 140), "refresh_tokens": (80, 140), "login_history": (80, 300), "audit_logs": (80, 460),
           "datasets": (780, 460), "observations": (780, 760), "stations": (1450, 760), "jobs": (1450, 460),
           "analytics_results": (1450, 140), "tickets": (80, 620), "notifications": (420, 800),
           "alert_rules": (80, 960), "alerts": (780, 940), "ml_models": (1450, 940)}
    for k, (x, y) in pos.items():
        kind = "accent" if k == "users" else ("dark" if k in ("datasets", "ml_models", "alerts") else "box")
        D.node(k, x, y, 300 if k in ("alert_rules", "notifications") else 400, 100, k, kind, 24)
    for a, b, lbl in (("users", "refresh_tokens", "sessions"), ("users", "login_history", "signs in"), ("users", "audit_logs", "performs"),
                      ("users", "datasets", "uploads"), ("datasets", "observations", "rows"), ("observations", "stations", "at"),
                      ("datasets", "jobs", "input to"), ("jobs", "analytics_results", "produces"), ("users", "tickets", "raises"),
                      ("alerts", "notifications", "fan-out"), ("alert_rules", "alerts", "triggers"), ("ml_models", "alerts", "anomalies")):
        D.edge(a, b, lbl, size=19)
    D.save("data_model")

    # 10. Use cases
    D = Diagram(2000, 1030, "Use cases by role")
    D.node("an", 60, 300, 300, 100, "Climate Analyst", "actor")
    D.node("ad", 60, 640, 300, 100, "Administrator", "actor")
    D.group(470, 140, 1490, 780, "EarthScape")
    shared = ["Sign in / reset password", "Explore & compare data", "Maps & dashboards", "Generate forecasts",
              "Review anomalies", "Reports & Tableau exports", "Personal alert rules", "Support tickets"]
    admin = ["Upload & validate datasets", "Run MapReduce jobs", "Train / activate models", "Simulator & sensor events",
             "Manage users & roles", "Global alert rules", "Monitor system, audit log", "Settings, backups, privacy"]
    for i, t in enumerate(shared):
        D.node(f"s{i}", 540, 190 + i * 92, 600, 74, t, "box", 21)
    for i, t in enumerate(admin):
        D.node(f"a{i}", 1290, 190 + i * 92, 600, 74, t, "dark", 21)
    D.path([(360, 350), (500, 350), (500, 227), (540, 227)], head=True)
    D.path([(500, 350), (500, 871), (540, 871)])
    D.path([(360, 690), (440, 690), (440, 1000 - 50), (1230, 950), (1230, 227), (1290, 227)])
    D.path([(1230, 871), (1290, 871)])
    D.path([(440, 690), (440, 600), (540, 600)])
    D.d.text((560, 975), "Analysts use the left column; administrators use both columns.", font=font(21), fill=MUTED)
    D.save("use_cases")

    # 11. Notifications flow (new)
    D = Diagram(2000, 760, "How an alert reaches a user")
    D.node("src", 40, 170, 340, 150, "Trigger: stream event, anomaly run, job or ingestion failure", "ext", 21)
    D.node("eng", 450, 170, 340, 150, "Alert engine\ndedupe key · cooldown", "box", 22)
    D.node("db", 860, 140, 340, 210, "alerts + notifications (per entitled user)", "store", 22)
    D.node("scope", 1270, 140, 340, 210, "Scoped push\nadmin-only → admins\npersonal → owner\nglobal → everyone", "dark", 21)
    D.node("toast", 1660, 140, 300, 120, "Top-right alert card (colour by severity)", "accent", 20)
    D.node("bell", 1660, 300, 300, 110, "Notification centre (bell)", "box", 21)
    D.node("err", 450, 480, 1160, 170, "Errors are translated before display: server failures, validation details and anything that looks like code become plain-language messages; the developer console keeps details in development builds only", "box", 21)
    D.edge("src", "eng")
    D.edge("eng", "db")
    D.edge("db", "scope")
    D.edge("scope", "toast", None, "r", "l")
    D.edge("scope", "bell", None, "r", "l")
    D.save("notifications")


if __name__ == "__main__":
    build()
