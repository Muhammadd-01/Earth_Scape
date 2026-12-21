"""Capture screenshots of every module of the running platform for the user manual.

Same approach as record_walkthrough.py (headless Edge over CDP, seeded administrator from .env, never printed).
Screens show whatever the live backend returns. Output: docs/manual/screens/<name>.png

    python -m scripts.capture_screens [--base http://localhost:5173]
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
from scripts.record_walkthrough import BROWSERS, CDP

PORT = 9334
OUT = Path(__file__).resolve().parents[2] / "docs" / "manual" / "screens"

TAB = "[...document.querySelectorAll('[role=tab]')].find(t => t.textContent.trim().startsWith({!r}))?.click()"
CLICK_LABEL = "document.querySelector('[aria-label^=\"{}\"]')?.click()"

# (file name, path, JS to run after the page has loaded, extra wait seconds, scroll px)
SHOTS: list[tuple[str, str, str | None, float, int]] = [
    ("overview", "/", None, 2.5, 0),
    ("overview_charts", "/", None, 1.0, 760),
    ("overview_more", "/", None, 1.0, 1500),
    ("monitoring", "/monitoring", None, 2.0, 0),
    ("explorer", "/explorer", None, 1.5, 0),
    ("geo", "/geo", None, 2.5, 0),
    ("ingestion", "/ingestion", None, 1.0, 0),
    ("processing", "/processing", None, 1.0, 0),
    ("ml", "/ml", None, 1.0, 0),
    ("ml_autorefresh", "/ml", TAB.format("Auto-refresh"), 1.5, 0),
    ("predictions", "/predictions", None, 2.0, 0),
    ("predictions_more", "/predictions", None, 1.0, 760),
    ("anomalies", "/anomalies", None, 1.5, 0),
    ("alerts", "/alerts", None, 1.0, 0),
    ("alert_rules", "/alerts", TAB.format("Alert rules"), 1.0, 0),
    ("alert_rule_form", "/alerts", TAB.format("Alert rules") + ";setTimeout(()=>[...document.querySelectorAll('button')].find(b=>b.textContent.trim()==='New rule')?.click(),600);setTimeout(()=>document.getElementById('r-metric')?.click(),1300)", 2.2, 0),
    ("notifications", "/", CLICK_LABEL.format("Notifications"), 1.2, 0),
    ("reports", "/reports", None, 1.0, 0),
    ("support", "/support", None, 1.0, 0),
    ("system", "/system", None, 1.5, 0),
    ("system_availability", "/system", TAB.format("Availability"), 1.5, 0),
    ("system_instances", "/system", TAB.format("Instances"), 1.5, 0),
    ("users", "/users", None, 1.0, 0),
    ("settings", "/settings", None, 1.0, 0),
    ("settings_privacy", "/settings", TAB.format("Privacy"), 1.0, 0),
    ("settings_system", "/settings", TAB.format("System"), 1.0, 0),
    ("search", "/", "SEARCH", 1.5, 0),
    ("explorer_stations", "/explorer", "document.getElementById('ex-st')?.click()", 1.0, 0),
]


async def capture(base: str) -> None:
    browser = next((b for b in BROWSERS if Path(b).exists()), None)
    if not browser:
        raise SystemExit("Edge or Chrome not found")
    s = get_settings()
    OUT.mkdir(parents=True, exist_ok=True)
    profile = tempfile.mkdtemp(prefix="es-shot-")
    proc = subprocess.Popen([browser, "--headless=new", f"--remote-debugging-port={PORT}", f"--user-data-dir={profile}",
                             "--window-size=1440,900", "--hide-scrollbars", "--no-first-run", "--mute-audio", "about:blank"])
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
            await cdp.send("Page.enable")

            async def size(w, h, mobile=False):
                await cdp.send("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=mobile)

            async def shot(name):
                r = await cdp.send("Page.captureScreenshot", format="png")
                (OUT / f"{name}.png").write_bytes(base64.b64decode(r["data"]))
                print(f"  {name}.png")

            async def settle():
                for _ in range(48):
                    await asyncio.sleep(0.25)
                    if await cdp.js("document.querySelectorAll('.skeleton, [aria-busy=true]').length === 0"):
                        break

            async def goto(path, wait=1.0):
                await cdp.send("Page.navigate", url=base + path)
                await asyncio.sleep(wait)
                await settle()

            await size(1440, 900)
            await goto("/login", 3.5)
            await shot("login")
            await goto("/register", 2)
            await shot("register")
            await goto("/privacy", 1.5)
            await shot("privacy")
            await goto("/login", 2)
            for sel, val in (("#email", s.seed_admin_email), ("#password", s.seed_admin_password)):
                await cdp.js(f"document.querySelector('{sel}').focus()")
                await cdp.send("Input.insertText", text=val)
            await cdp.js("document.querySelector('button[type=submit]').click()")
            await asyncio.sleep(3.5)
            if "/login" in (await cdp.js("location.pathname") or "/login"):
                raise SystemExit("Sign-in failed")
            theme = await cdp.js("document.documentElement.dataset.theme")
            if theme != "dark":
                await cdp.js("document.querySelector('[aria-label^=\"Switch to\"]').click()")
                await asyncio.sleep(1.5)

            for name, path, action, extra, scroll in SHOTS:
                await goto(path, 1.2)
                if action == "SEARCH":
                    await cdp.js("document.querySelector('[aria-label=\"Global search\"]').focus()")
                    await cdp.send("Input.insertText", text="Bei")
                elif action:
                    await cdp.js(action)
                    await asyncio.sleep(0.6)
                    await settle()
                if scroll:
                    await cdp.js(f"document.querySelector('main').scrollTo({{top: {scroll}}})")
                    await asyncio.sleep(1.2)
                await asyncio.sleep(extra)
                await shot(name)

            # Notification cards: sample messages rendered by the same component live alerts use.
            await goto("/alerts", 1.2)
            await cdp.js("""import('/src/components/ui/toast.tsx').then(m => {
              m.notify({tone:'critical', title:'Critical alert (sample)', message:'How a critical alert appears.', meta:'threshold · station · just now', duration: 60000});
              m.notify({tone:'high', title:'High alert (sample)', message:'How a high-severity alert appears.', duration: 60000});
              m.notify({tone:'medium', title:'Medium alert (sample)', message:'How a medium-severity alert appears.', duration: 60000});
              m.notify({tone:'success', title:'Action completed (sample)', message:'Confirmation after saving or generating something.', duration: 60000});
            })""")
            await asyncio.sleep(1.5)
            await shot("toasts")

            # Light theme (restored to dark afterwards so the account preference is unchanged).
            await goto("/", 1.2)
            await cdp.js("document.querySelector('[aria-label^=\"Switch to\"]').click()")
            await asyncio.sleep(2.5)
            await shot("overview_light")
            await goto("/predictions", 1.5)
            await asyncio.sleep(1.5)
            await shot("predictions_light")
            await cdp.js("document.querySelector('[aria-label^=\"Switch to\"]').click()")
            await asyncio.sleep(1.5)

            # Phone layout.
            await size(390, 844, mobile=True)
            await goto("/", 2.5)
            await asyncio.sleep(1.5)
            await shot("mobile_overview")
            await cdp.js("document.querySelector('[aria-label=\"Open menu\"]').click()")
            await asyncio.sleep(1.2)
            await shot("mobile_menu")
            reader.cancel()
    finally:
        proc.terminate()
        shutil.rmtree(profile, ignore_errors=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:5173")
    asyncio.run(capture(ap.parse_args().base.rstrip("/")))


if __name__ == "__main__":
    main()
