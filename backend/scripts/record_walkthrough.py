"""Record a real walkthrough video of the running platform (SRS: video demonstration).

Drives Microsoft Edge (or Chrome) headless over the Chrome DevTools Protocol, signs in with the seeded
administrator from .env, visits every module, captures the screen with Page.startScreencast and encodes the
frames with ffmpeg into an H.264 MP4. Nothing is mocked: the video shows whatever the live backend returns.

    python -m scripts.record_walkthrough [--base http://localhost:5173] [--out ../docs/video/earthscape_walkthrough.mp4]

Requires: the backend and frontend running, Edge/Chrome, ffmpeg on PATH.
"""
from __future__ import annotations

import argparse
import asyncio
import base64
import json
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

import websockets

from app.core.config import get_settings

BROWSERS = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
W, H = 1440, 900
PORT = 9333

# (path, caption, seconds, optional JS run after load, e.g. to open a tab or scroll)
SCENES: list[tuple[str, str, float, str | None]] = [
    ("/", "Overview: live KPIs from MongoDB, the interactive globe and the latest stream events", 9, None),
    ("/", "Overview: temperature trends and regional summaries computed from ingested observations", 5, "document.querySelector('main').scrollBy({top: 700, behavior: 'smooth'})"),
    ("/monitoring", "Real-time monitoring: sensor events consumed from Kafka and pushed over WebSockets", 7, None),
    ("/explorer", "Data explorer: filter, aggregate and chart station observations", 6, None),
    ("/geo", "Geospatial view: stations on a Leaflet map with their real coordinates", 6, None),
    ("/ingestion", "Ingestion: CSV, JSON, Excel, Parquet, NetCDF and GeoTIFF with validation and HDFS storage", 6, None),
    ("/processing", "Processing: Hadoop MapReduce jobs on YARN, with progress and outputs", 6, None),
    ("/ml", "Machine learning: versioned models with backtest metrics and limitations", 6, None),
    ("/ml", "Auto-refresh: champion/challenger retraining, promoted only if it beats the baseline", 6, "[...document.querySelectorAll('[role=tab]')].find(t => t.textContent.includes('Auto-refresh'))?.click()"),
    ("/predictions", "Predictions: ensemble forecasts with calibrated intervals from rolling-origin backtests", 8, None),
    ("/anomalies", "Anomalies: z-score and Isolation Forest detections, reviewed by analysts", 6, None),
    ("/alerts", "Alerts: threshold rules with cooldowns and in-app notifications", 5, None),
    ("/reports", "Reports: generated PDF/CSV/Excel reports from live data", 5, None),
    ("/system", "System monitoring: service health measured, never estimated", 5, None),
    ("/system", "Availability: measured uptime against the 99 % target, maintenance excluded", 6, "[...document.querySelectorAll('[role=tab]')].find(t => t.textContent.trim() === 'Availability')?.click()"),
    ("/system", "Instances: two backend instances behind the Apache load balancer, with leader election", 5, "[...document.querySelectorAll('[role=tab]')].find(t => t.textContent.trim() === 'Instances')?.click()"),
    ("/users", "User management: role-based access (Administrator / Analyst), audit and erasure", 5, None),
    ("/settings", "Privacy: notice, data export and right to erasure for every user", 6, "[...document.querySelectorAll('[role=tab]')].find(t => t.textContent.trim() === 'Privacy')?.click()"),
]

CAPTION_JS = """(text) => {
  let el = document.getElementById('__walkthrough_caption');
  if (!el) {
    el = document.createElement('div'); el.id = '__walkthrough_caption';
    Object.assign(el.style, {position: 'fixed', left: '50%', bottom: '28px', transform: 'translateX(-50%)', zIndex: 2147483647,
      padding: '10px 18px', borderRadius: '12px', font: '600 15px system-ui, sans-serif', color: '#F5EFE3',
      background: 'rgba(4,26,46,.88)', border: '1px solid rgba(255,183,43,.6)', boxShadow: '0 8px 30px rgba(0,0,0,.4)',
      maxWidth: '80%', textAlign: 'center', pointerEvents: 'none'});
    document.body.appendChild(el);
  }
  el.textContent = text;
}"""


class CDP:
    def __init__(self, ws):
        self.ws, self.n, self.pending, self.handlers = ws, 0, {}, {}

    async def run(self):
        async for raw in self.ws:
            msg = json.loads(raw)
            if "id" in msg and msg["id"] in self.pending:
                self.pending.pop(msg["id"]).set_result(msg.get("result", {}))
            elif msg.get("method") in self.handlers:
                await self.handlers[msg["method"]](msg["params"])

    async def send(self, method, **params):
        self.n += 1
        fut = asyncio.get_running_loop().create_future()
        self.pending[self.n] = fut
        await self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        return await asyncio.wait_for(fut, 30)

    async def notify(self, method, **params):
        """Send without waiting for the reply (safe to call from inside an event handler)."""
        self.n += 1
        await self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))

    async def js(self, expr):
        r = await self.send("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        return r.get("result", {}).get("value")


async def record(base: str, out: Path) -> None:
    browser = next((b for b in BROWSERS if Path(b).exists()), None)
    if not browser:
        raise SystemExit("Edge or Chrome not found")
    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg not found on PATH")
    s = get_settings()
    profile = tempfile.mkdtemp(prefix="es-rec-")
    frames_dir = Path(tempfile.mkdtemp(prefix="es-frames-"))
    proc = subprocess.Popen([browser, "--headless=new", f"--remote-debugging-port={PORT}", f"--user-data-dir={profile}",
                             f"--window-size={W},{H}", "--hide-scrollbars", "--no-first-run", "--mute-audio", "about:blank"])
    try:
        for _ in range(50):
            try:
                targets = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/list").read())
                page = next(t for t in targets if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.2)
        async with websockets.connect(page["webSocketDebuggerUrl"], max_size=64 * 1024 * 1024) as ws:
            cdp = CDP(ws)
            reader = asyncio.create_task(cdp.run())
            frames: list[tuple[float, Path]] = []
            recording = {"on": False}

            async def on_frame(p):
                await cdp.notify("Page.screencastFrameAck", sessionId=p["sessionId"])
                if recording["on"]:
                    f = frames_dir / f"{len(frames):05d}.jpg"
                    f.write_bytes(base64.b64decode(p["data"]))
                    frames.append((p["metadata"]["timestamp"], f))
            cdp.handlers["Page.screencastFrame"] = on_frame

            await cdp.send("Page.enable")
            await cdp.send("Emulation.setDeviceMetricsOverride", width=W, height=H, deviceScaleFactor=1, mobile=False)

            async def goto(path, wait=2.5):
                await cdp.send("Page.navigate", url=base + path)
                await asyncio.sleep(wait)

            # Sign in (seeded administrator from .env; never printed).
            await goto("/login", 3)
            for sel, val in (("#email", s.seed_admin_email), ("#password", s.seed_admin_password)):
                await cdp.js(f"document.querySelector('{sel}').focus()")
                await cdp.send("Input.insertText", text=val)
            await cdp.js("document.querySelector('button[type=submit]').click()")
            await asyncio.sleep(3)
            if "/login" in (await cdp.js("location.pathname") or "/login"):
                raise SystemExit("Sign-in failed; check SEED_ADMIN_EMAIL / SEED_ADMIN_PASSWORD")

            await cdp.send("Page.startScreencast", format="jpeg", quality=82, maxWidth=W, maxHeight=H, everyNthFrame=1)
            last_path = None
            for path, caption, secs, action in SCENES:
                if path != last_path:
                    recording["on"] = False  # do not film the loading state
                    await goto(path, 0.3)
                    last_path = path
                if action:
                    await cdp.js(action)
                for _ in range(40):  # wait (max ~10 s) until the page's data has loaded
                    await asyncio.sleep(0.25)
                    if await cdp.js("document.querySelectorAll('.skeleton, [aria-busy=true]').length === 0"):
                        break
                await asyncio.sleep(0.4)
                recording["on"] = True
                await cdp.js(f"({CAPTION_JS})({json.dumps(caption)})")
                await asyncio.sleep(secs)
                print(f"  recorded {path:<13} {caption[:70]}")
            recording["on"] = False
            await cdp.send("Page.stopScreencast")
            reader.cancel()

        if len(frames) < 2:
            raise SystemExit("No frames captured")
        # Frames arrive only when the screen changes: give each frame its real on-screen duration.
        lines = []
        for (t, f), (t2, _) in zip(frames, frames[1:]):
            lines += [f"file '{f.as_posix()}'", f"duration {max(t2 - t, 0.001):.4f}"]
        lines += [f"file '{frames[-1][1].as_posix()}'", "duration 2", f"file '{frames[-1][1].as_posix()}'"]
        concat = frames_dir / "frames.txt"
        concat.write_text("\n".join(lines), encoding="utf-8")
        out.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat),
                        "-vf", f"fps=30,scale={W}:{H}:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-preset", "slow",
                        "-crf", "26", "-movflags", "+faststart", str(out)], check=True)
        print(f"Wrote {out} ({out.stat().st_size / 1e6:.1f} MB, {len(frames)} captured frames, "
              f"{frames[-1][0] - frames[0][0]:.0f} s)")
    finally:
        proc.terminate()
        shutil.rmtree(frames_dir, ignore_errors=True)
        shutil.rmtree(profile, ignore_errors=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:5173")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "docs" / "video" / "earthscape_walkthrough.mp4"))
    a = ap.parse_args()
    asyncio.run(record(a.base.rstrip("/"), Path(a.out)))


if __name__ == "__main__":
    main()
