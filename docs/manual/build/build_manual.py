"""Build the EarthScape platform manual (PDF) from the chapters in content.py.

    python docs/manual/build/build_manual.py            # -> docs/manual/EarthScape_Platform_Documentation.pdf

1. Chapters (markdown) are converted to HTML with a themed print stylesheet: a full-bleed cover, a coloured
   corner on every page and "Page X of Y" in every footer (CSS paged media, printed by Edge).
2. The PDF is printed through the DevTools protocol, the page of every heading is read back from the PDF
   text, the contents page is filled in, and the PDF is printed again.
3. Every page is rendered to PNG (pypdfium2) in build/pages/ for checking.
"""
from __future__ import annotations

import asyncio
import base64
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import markdown
import pypdfium2 as pdfium
import websockets

HERE = Path(__file__).resolve().parent
MANUAL = HERE.parent
DOCS = MANUAL.parent
sys.path.insert(0, str(HERE))
from content import CHAPTERS, COVER  # noqa: E402
from includes import include  # noqa: E402,F401

EDGE = next(p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe") if Path(p).exists())
OUT_PDF = MANUAL / "EarthScape_Platform_Documentation.pdf"


# ---------------------------------------------------------------- markdown helpers
FIG2 = re.compile(r"\{\{fig2:([^|}]+)\|([^|}]+)\|([^}]+)\}\}")
FIG = re.compile(r"\{\{fig:([^|}]+)\|([^|}]+)(?:\|(\w+))?\}\}")
CALLOUT = re.compile(r"\{\{(note|tip|honest|warn):(.+?)\}\}", re.S)
SWATCH = re.compile(r"\{\{swatches\}\}")


class Counter:
    fig = 0


def md_to_html(text: str) -> str:
    def fig(m):
        Counter.fig += 1
        src, cap, size = m.group(1).strip(), m.group(2).strip(), (m.group(3) or "full")
        return (f'\n<figure class="fig {size}"><img src="{(MANUAL / src).as_uri()}" alt="{html.escape(cap)}"/>'
                f'<figcaption><b>Figure {Counter.fig}.</b> {html.escape(cap)}</figcaption></figure>\n')

    def call(m):
        kind, body = m.group(1), m.group(2).strip()
        title = {"note": "Note", "tip": "Tip", "honest": "Honest limits", "warn": "Important"}[kind]
        inner = markdown.markdown(body, extensions=["tables"])
        return f'\n<div class="callout {kind}"><div class="ct">{title}</div>{inner}</div>\n'

    def fig2(m):
        Counter.fig += 1
        a, b, cap = (x.strip() for x in m.groups())
        return (f'\n<figure class="fig two"><div class="pair"><img src="{(MANUAL / a).as_uri()}" alt=""/>'
                f'<img src="{(MANUAL / b).as_uri()}" alt=""/></div>'
                f'<figcaption><b>Figure {Counter.fig}.</b> {html.escape(cap)}</figcaption></figure>\n')

    text = FIG2.sub(fig2, text)
    text = FIG.sub(fig, text)
    text = CALLOUT.sub(call, text)
    text = SWATCH.sub(lambda m: SWATCHES, text)
    return markdown.markdown(text, extensions=["tables", "fenced_code", "sane_lists", "md_in_html"])


SWATCHES = """<div class="swatches">
<div class="sw" style="background:#041A2E;color:#F5EFE3"><b>Deep sea</b><span>#041A2E · background</span><em>60 %</em></div>
<div class="sw" style="background:#0B2C4C;color:#F5EFE3"><b>Surface</b><span>#0B2C4C · cards</span><em>60 %</em></div>
<div class="sw" style="background:#E3CFA4;color:#041A2E"><b>Sand</b><span>#E3CFA4 · text, borders</span><em>30 %</em></div>
<div class="sw" style="background:#F5EFE3;color:#041A2E"><b>Shell</b><span>#F5EFE3 · body text</span><em>30 %</em></div>
<div class="sw" style="background:#FFB72B;color:#041A2E"><b>Sun</b><span>#FFB72B · primary action</span><em>10 %</em></div>
<div class="sw" style="background:#FF8A4C;color:#041A2E"><b>Sunset</b><span>#FF8A4C · highlights</span><em>10 %</em></div>
</div>"""


# ---------------------------------------------------------------- document
CSS = (HERE / "manual.css").read_text(encoding="utf-8")


def marker(n: int) -> str:
    """Invisible, unique text token used to find the page a heading landed on."""
    return f'<span class="mk">QXH{n:03d}QX</span>'


def slug(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")


def build_html(toc_pages: dict[str, int] | None) -> tuple[str, list[tuple[int, str, str]]]:
    Counter.fig = 0
    heads: list[tuple[int, str, str]] = []
    body = []
    part2 = False
    for n, (title, intro, md) in enumerate(CHAPTERS, 1):
        if title == "System architecture":
            part2 = True
        if title in PARTS:
            no, name_, blurb = PARTS[title]
            members = [t for t, *_ in CHAPTERS[n - 1:]]
            members = members[:members.index(PARTS_END[title])] if PARTS_END[title] in members else members
            items = "".join(f"<li><span>{n + k:02d}</span>{html.escape(t)}</li>" for k, t in enumerate(members))
            body.append(f'''<section class="part"><div class="part-band"><img src="{(HERE / 'globe.png').as_uri()}" alt=""><span>{no}</span></div><div class="part-no">{no}</div><h1 class="part-title">{name_}</h1>
<p class="part-blurb">{blurb}</p><ol class="part-list">{items}</ol></section>''')
        is_app = title.startswith("Appendix")
        label = title.split(":")[0] if is_app else f"Chapter {n}"
        name = title.split(": ", 1)[1] if is_app else title
        cid = slug(name)
        heads.append((1, name, cid))
        mk1 = marker(len(heads) - 1)
        h = md_to_html(md)

        def h2(m):
            t = re.sub("<[^>]+>", "", m.group(2))
            i = slug(name + "-" + t)
            heads.append((int(m.group(1)), t, i))
            return f'<h{m.group(1)} id="{i}">{marker(len(heads) - 1)}{m.group(2)}</h{m.group(1)}>'
        h = re.sub(r"<h([23])>(.*?)</h\1>", h2, h)
        body.append(f'''<section class="chapter ch-{cid}{' flow' if part2 and title != 'System architecture' else ''}">
  <div class="chap-head" id="{cid}"><div class="chap-no">{html.escape(label)}</div>
  <h1>{mk1}{html.escape(name)}</h1><p class="lead">{html.escape(intro)}</p></div>
  {h}
</section>''')

    toc = ['<section class="toc"><h1 class="toc-title">Contents</h1><ol class="toc-list">']
    for lvl, t, i in heads:
        if lvl == 3:
            continue
        pg = (toc_pages or {}).get(i, "")
        toc.append(f'<li class="l{lvl}"><a href="#{i}"><span class="t">{html.escape(t)}</span>'
                   f'<span class="dots"></span><span class="p">{pg}</span></a></li>')
    toc.append("</ol></section>")

    doc = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>EarthScape Climate Agency · Platform Documentation</title><style>{CSS}</style></head><body>
{COVER}
{CONTROL}
{''.join(toc)}
{''.join(body)}
</body></html>"""
    return doc, heads


PARTS = {
    "Getting started": ("Part I", "User guide",
                        "How to use EarthScape, page by page, for analysts and administrators."),
    "System architecture": ("Part II", "Technical reference",
                            "How EarthScape is built, secured, deployed and tested."),
}
PARTS_END = {"Getting started": "System architecture", "System architecture": "Appendix A: Frequently asked questions and tutorials"}

CONTROL = """<section class="control">
<h1 class="toc-title">About this document</h1>
<table class="kv">
<tr><th>Document</th><td>EarthScape Climate Agency: Platform Documentation</td></tr>
<tr><th>Version</th><td>1.0</td></tr>
<tr><th>Date</th><td>21 December 2026</td></tr>
<tr><th>Covers</th><td>The complete platform as built: web application, API, Hadoop / HDFS / YARN processing, Kafka streaming, machine learning, security, operations and tests</td></tr>
<tr><th>Audience</th><td>Climate analysts and administrators (Part I), developers and operators (Part II), assessors (requirements and testing)</td></tr>
<tr><th>Source</th><td>Written from the running system: screenshots were captured from the live platform and figures come from its database on the date above</td></tr>
</table>
<h2>How to read it</h2>
<ul>
<li><b>New users</b> read chapters 1 and 2, then Part I, the user guide (chapters 3 to 10).</li>
<li><b>Administrators</b> also read chapters 5 and 8 closely, and the security, installation and operations chapters in Part II.</li>
<li><b>Developers, operators and assessors</b> read Part II (chapters 11 to 23): architecture, data, processing, machine learning, database, security, API, installation, testing, requirements and assumptions.</li>
</ul>
<h2>Conventions</h2>
<div class="callout note"><div class="ct">Note</div><p>Background or detail worth knowing.</p></div>
<div class="callout tip"><div class="ct">Tip</div><p>A quicker way to do something.</p></div>
<div class="callout honest"><div class="ct">Honest limits</div><p>Where a result has limits, the platform says so, and so does this document. Simulated data is always labelled, and nothing is presented as measured unless it was measured.</p></div>
<p>Interface labels are in <b>bold</b>; file names, settings and code are in <code>monospace</code>. Every page shows its page number at the bottom right.</p>
<h2>Revision history</h2>
<table><thead><tr><th>Version</th><th>Date</th><th>Change</th></tr></thead>
<tbody><tr><td>1.0</td><td>21 Dec 2026</td><td>First complete edition: rounded interface, themed notifications, security hardening, realistic globe</td></tr></tbody></table>
</section>"""


# ---------------------------------------------------------------- printing
class CDP:
    def __init__(self, ws):
        self.ws, self.n, self.pending = ws, 0, {}

    async def run(self):
        async for raw in self.ws:
            m = json.loads(raw)
            if "id" in m and m["id"] in self.pending:
                self.pending.pop(m["id"]).set_result(m.get("result", m.get("error")))

    async def send(self, method, **params):
        self.n += 1
        fut = asyncio.get_running_loop().create_future()
        self.pending[self.n] = fut
        await self.ws.send(json.dumps({"id": self.n, "method": method, "params": params}))
        return await asyncio.wait_for(fut, 180)


async def print_pdf(html_path: Path, pdf_path: Path):
    prof = tempfile.mkdtemp(prefix="es-pdf-")
    proc = subprocess.Popen([EDGE, "--headless=new", "--remote-debugging-port=9336", f"--user-data-dir={prof}",
                             "--allow-file-access-from-files", "about:blank"])
    try:
        for _ in range(60):
            try:
                page = next(t for t in json.loads(urllib.request.urlopen("http://127.0.0.1:9336/json/list").read())
                            if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.2)
        async with websockets.connect(page["webSocketDebuggerUrl"], max_size=2**30) as ws:
            c = CDP(ws)
            reader = asyncio.create_task(c.run())
            await c.send("Page.enable")
            await c.send("Page.navigate", url=html_path.as_uri())
            await asyncio.sleep(4)
            r = await c.send("Page.printToPDF", printBackground=True, preferCSSPageSize=True,
                             displayHeaderFooter=False, generateDocumentOutline=True)
            pdf_path.write_bytes(base64.b64decode(r["data"]))
            reader.cancel()
    finally:
        proc.terminate()
        shutil.rmtree(prof, ignore_errors=True)


def heading_pages(pdf_path: Path, heads) -> dict[str, int]:
    """Page of every heading, from the invisible markers in the PDF text."""
    pdf = pdfium.PdfDocument(str(pdf_path))
    pages = {}
    for p in range(len(pdf)):
        for n in re.findall(r"QXH(\d{3})QX", pdf[p].get_textpage().get_text_range()):
            pages.setdefault(heads[int(n)][2], p + 1)
    return pages


def render_pages(pdf_path: Path, out: Path, scale=0.9):
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    pdf = pdfium.PdfDocument(str(pdf_path))
    for i in range(len(pdf)):
        pdf[i].render(scale=scale).to_pil().save(out / f"p{i + 1:03d}.png")
    return len(pdf)


def main():
    build = HERE / "out"
    build.mkdir(exist_ok=True)
    html1, heads = build_html(None)
    hp = build / "manual.html"
    hp.write_text(html1, encoding="utf-8")
    tmp = build / "pass1.pdf"
    asyncio.run(print_pdf(hp, tmp))
    pages = heading_pages(tmp, heads)
    html2, _ = build_html(pages)
    hp.write_text(html2, encoding="utf-8")
    asyncio.run(print_pdf(hp, OUT_PDF))
    pages2 = heading_pages(OUT_PDF, heads)
    moved = {k: (pages[k], pages2.get(k)) for k in pages if pages2.get(k) != pages[k]}
    n = render_pages(OUT_PDF, HERE / "pages")
    missing = [t for lvl, t, i in heads if lvl != 3 and i not in pages2]
    print(f"{OUT_PDF.name}: {n} pages, {Counter.fig} figures, {len(pages2)} headings located"
          + (f", MISSING {missing}" if missing else "") + (f", MOVED {moved}" if moved else ""))


if __name__ == "__main__":
    main()
