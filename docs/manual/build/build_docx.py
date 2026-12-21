"""Build the Word edition of the EarthScape manual from the same chapters as the PDF.

    python docs/manual/build/build_docx.py      # -> docs/manual/EarthScape_Platform_Documentation.docx

1. The chapters (content.py) are written out as pandoc markdown: figures, two-up figures, callouts, palette table.
2. pandoc converts it using a themed reference document (fonts, colours, heading and callout styles).
3. python-docx then adds what pandoc cannot: a full-bleed cover section, the header, a footer with
   "Page X of Y" fields, a coloured corner on every page, styled tables and a table of contents field.
Run build_manual.py first: the cover and part bands are taken from the PDF (build/docx_assets/).
"""
from __future__ import annotations

import copy
import re
import subprocess
import sys
import zipfile
from pathlib import Path

from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Emu, Pt, RGBColor

HERE = Path(__file__).resolve().parent
MANUAL = HERE.parent
ASSETS = HERE / "docx_assets"
OUT = MANUAL / "EarthScape_Platform_Documentation.docx"
sys.path.insert(0, str(HERE))
from build_manual import FIG, FIG2, CALLOUT, PARTS, PARTS_END  # noqa: E402
from content import CHAPTERS  # noqa: E402

PAGE_W, PAGE_H = Cm(21), Cm(29.7)
M_LEFT, M_RIGHT, M_TOP, M_BOTTOM = Cm(2.0), Cm(1.9), Cm(2.3), Cm(2.3)
TEXT_W = PAGE_W - M_LEFT - M_RIGHT
NAVY, SURFACE, SAND, SUN, INK = "041A2E", "0B2C4C", "E3CFA4", "FFB72B", "18283A"
FONT, MONO = "Segoe UI", "Consolas"
PAGEBREAK = '\n```{=openxml}\n<w:p><w:r><w:br w:type="page"/></w:r></w:p>\n```\n'


# =============================================================== markdown
def callout(kind: str, body: str) -> str:
    label = {"note": "Note", "tip": "Tip", "honest": "Honest limits", "warn": "Important"}[kind]
    cap = kind.capitalize()
    return (f'\n\n::: {{custom-style="Callout {cap}"}}\n[{label.upper()}]{{custom-style="Callout Label {cap}"}}\n\n'
            f'{body.strip()}\n:::\n\n')


SWATCH_MD = """
| Colour | Hex | Role | Share |
|---|---|---|---|
| Deep sea | #041A2E | Background | 60 % |
| Surface | #0B2C4C | Cards and panels | 60 % |
| Sand | #E3CFA4 | Secondary text, borders | 30 % |
| Shell | #F5EFE3 | Body text | 30 % |
| Sun | #FFB72B | Primary action, active page | 10 % |
| Sunset | #FF8A4C | Highlights | 10 % |
"""


class Fig:
    n = 0


def convert(md: str) -> str:
    md = re.sub(r'</?div[^>]*>', "", md)

    def fig2(m):
        Fig.n += 1
        a, b, cap = (x.strip() for x in m.groups())
        return (f'\n\n::: {{custom-style="Figure Pair"}}\n![]({a}){{width=8.2cm}} ![]({b}){{width=8.2cm}}\n:::\n\n'
                f'::: {{custom-style="Image Caption"}}\n**Figure {Fig.n}.** {cap}\n:::\n\n')

    def fig(m):
        Fig.n += 1
        src, cap, size = m.group(1).strip(), m.group(2).strip(), (m.group(3) or "full")
        w = {"full": "15cm", "half": "10cm", "phone": "11cm", "diagram": "16.8cm"}[size]
        return f"\n\n![**Figure {Fig.n}.** {cap}]({src}){{width={w}}}\n\n"

    md = FIG2.sub(fig2, md)
    md = FIG.sub(fig, md)
    md = CALLOUT.sub(lambda m: callout(m.group(1), m.group(2)), md)
    md = md.replace("{{swatches}}", SWATCH_MD)
    return md


ABOUT = f"""
::: {{custom-style="Front Title"}}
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
{callout("note", "Background or detail worth knowing.")}
{callout("tip", "A quicker way to do something.")}
{callout("honest", "Where a result has limits, the platform says so, and so does this document. Simulated data is always labelled, and nothing is presented as measured unless it was measured.")}
Interface labels are in **bold**; file names, settings and code are in `monospace`. Every page shows its page number at the bottom right.

## Revision history

| Version | Date | Change |
|---|---|---|
| 1.0 | 21 Dec 2026 | First complete edition: rounded interface, themed notifications, security hardening, realistic globe |
"""


def build_markdown() -> str:
    Fig.n = 0
    out = [ABOUT, PAGEBREAK, '::: {custom-style="Front Title"}\nContents\n:::\n\n[[TOC]]\n', PAGEBREAK]
    part2 = False
    for n, (title, intro, md) in enumerate(CHAPTERS, 1):
        if title == "System architecture":
            part2 = True
        if title in PARTS:
            no, name, blurb = PARTS[title]
            members = [t for t, *_ in CHAPTERS[n - 1:]]
            if PARTS_END[title] in members:
                members = members[:members.index(PARTS_END[title])]
            band = "band_part1.png" if no == "Part I" else "band_part2.png"
            if n > 1 and not out[-1] == PAGEBREAK:
                out.append(PAGEBREAK)
            out.append(f'::: {{custom-style="Part Band"}}\n![]({(ASSETS / band).as_posix()}){{width=17cm}}\n:::\n\n'
                       f'::: {{custom-style="Part Title"}}\n{name}\n:::\n\n'
                       f'::: {{custom-style="Part Blurb"}}\n{blurb}\n:::\n\n')
            for k, t in enumerate(members):
                out.append(f'::: {{custom-style="Part Item"}}\n[{n + k:02d}]{{custom-style="Part Item Number"}}\t{t}\n:::\n\n')
            out.append(PAGEBREAK)
        elif n > 1 and not (part2 and title != "System architecture"):
            out.append(PAGEBREAK)
        is_app = title.startswith("Appendix")
        label = title.split(":")[0] if is_app else f"Chapter {n}"
        name = title.split(": ", 1)[1] if is_app else title
        out.append(f'\n::: {{custom-style="Chapter Label"}}\n{label.upper()}\n:::\n\n# {name}\n\n'
                   f'::: {{custom-style="Chapter Lead"}}\n{intro}\n:::\n\n')
        out.append(convert(md))
    return "\n".join(out)


# =============================================================== xml helpers
PPR_ORDER = ["pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl", "numPr",
             "suppressLineNumbers", "pBdr", "shd", "tabs", "suppressAutoHyphens", "kinsoku", "wordWrap",
             "overflowPunct", "topLinePunct", "autoSpaceDE", "autoSpaceDN", "bidi", "adjustRightInd", "snapToGrid",
             "spacing", "ind", "contextualSpacing", "mirrorIndents", "suppressOverlap", "jc", "textDirection",
             "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle", "rPr", "sectPr", "pPrChange"]
RPR_ORDER = ["rStyle", "rFonts", "b", "bCs", "i", "iCs", "caps", "smallCaps", "strike", "dstrike", "outline",
             "shadow", "emboss", "imprint", "noProof", "snapToGrid", "vanish", "webHidden", "color", "spacing", "w",
             "kern", "position", "sz", "szCs", "highlight", "u", "effect", "bdr", "shd", "fitText", "vertAlign",
             "rtl", "cs", "em", "lang", "eastAsianLayout", "specVanish", "oMath"]
TCPR_ORDER = ["cnfStyle", "tcW", "gridSpan", "hMerge", "vMerge", "tcBorders", "shd", "noWrap", "tcMar",
              "textDirection", "tcFitText", "vAlign", "hideMark"]
TBLPR_ORDER = ["tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize", "tblStyleColBandSize",
               "tblW", "jc", "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout", "tblCellMar", "tblLook"]


def put(parent, el, order):
    """Insert el into parent, replacing a same-named child, respecting the schema's child order."""
    local = el.tag.split("}")[1]
    for old in parent.findall(el.tag):
        parent.remove(old)
    idx = order.index(local)
    for i, child in enumerate(parent):
        name = child.tag.split("}")[1]
        if name in order and order.index(name) > idx:
            child.addprevious(el)
            return el
    parent.append(el)
    return el


def x(tag: str, **attrs):
    el = OxmlElement(f"w:{tag}")
    for k, v in attrs.items():
        el.set(qn(f"w:{k}"), str(v))
    return el


def borders(tag: str, sides: dict[str, tuple[str, int, int]]):
    b = x(tag)
    for side in ("top", "left", "bottom", "right", "insideH", "insideV", "between"):
        if side in sides:
            color, sz, space = sides[side]
            b.append(x(side, val="single" if sz else "nil", sz=sz, space=space, color=color))
    return b


def ppr(style):
    return style.element.get_or_add_pPr()


def rpr(style):
    return style.element.get_or_add_rPr()


def set_font(rp, name=FONT):
    put(rp, x("rFonts", ascii=name, hAnsi=name, cs=name, eastAsia=name), RPR_ORDER)


def style_p(doc, name, *, base="Normal", size=None, bold=None, color=None, font=None, before=None, after=None,
            line=None, keep=False, shade=None, bdr=None, indent=None, align=None, caps=False, spacing_pt=None,
            char=False, italic=None, outline=None):
    st_type = WD_STYLE_TYPE.CHARACTER if char else WD_STYLE_TYPE.PARAGRAPH
    try:
        st = doc.styles[name]
    except KeyError:
        st = doc.styles.add_style(name, st_type)
        if not char:
            st.base_style = doc.styles[base]
    f = st.font
    if size: f.size = Pt(size)
    if bold is not None: f.bold = bold
    if italic is not None: f.italic = italic
    if color: f.color.rgb = RGBColor.from_string(color)
    set_font(rpr(st), font or FONT)
    if caps: put(rpr(st), x("caps"), RPR_ORDER)
    if spacing_pt is not None: put(rpr(st), x("spacing", val=int(spacing_pt * 20)), RPR_ORDER)
    if char:
        return st
    pf = st.paragraph_format
    if before is not None: pf.space_before = Pt(before)
    if after is not None: pf.space_after = Pt(after)
    if line: pf.line_spacing = line
    if keep: pf.keep_with_next = True
    if indent: pf.left_indent, pf.right_indent = indent
    if align is not None: pf.alignment = align
    if shade: put(ppr(st), x("shd", val="clear", color="auto", fill=shade), PPR_ORDER)
    if bdr: put(ppr(st), borders("pBdr", bdr), PPR_ORDER)
    if outline is not None: put(ppr(st), x("outlineLvl", val=outline), PPR_ORDER)
    return st


# =============================================================== reference document
def make_reference(path: Path):
    subprocess.run(["pandoc", "-o", str(path), "--print-default-data-file", "reference.docx"], check=True)
    doc = Document(str(path))
    # document defaults: no theme fonts
    rpr_default = doc.styles.element.find(qn("w:docDefaults")).find(qn("w:rPrDefault")).find(qn("w:rPr"))
    set_font(rpr_default)
    for name in ("Normal", "Body Text", "First Paragraph", "Compact", "Block Text", "Footnote Text"):
        style_p(doc, name, size=10.5, color=INK)
    style_p(doc, "Body Text", after=5, before=0, line=1.12)
    style_p(doc, "First Paragraph", after=5, before=0, line=1.12)
    style_p(doc, "Compact", after=2, before=0, line=1.1)
    # chapter banner: label + Heading 1 + lead share one border so Word draws one navy box
    box = {s: (SURFACE, 8, 10) for s in ("top", "left", "bottom", "right")}
    style_p(doc, "Chapter Label", size=8, bold=True, color="FFD27A", caps=True, spacing_pt=2.5, before=0, after=0,
            keep=True, shade=SURFACE, bdr=box, indent=(Cm(0.35), Cm(0.35)))
    style_p(doc, "Heading 1", size=26, bold=True, color="FFFFFF", before=0, after=0, keep=True, shade=SURFACE,
            bdr=box, indent=(Cm(0.35), Cm(0.35)), line=1.0)
    h1 = doc.styles["Heading 1"]
    put(rpr(h1), x("kern", val=0), RPR_ORDER)
    style_p(doc, "Chapter Lead", size=10.5, color="D9CDB3", before=0, after=16, keep=True, shade=SURFACE, bdr=box,
            indent=(Cm(0.35), Cm(0.35)))
    style_p(doc, "Heading 2", size=14.5, bold=True, color=NAVY, before=14, after=5, keep=True,
            bdr={"bottom": (SUN, 12, 3)})
    style_p(doc, "Heading 3", size=11.5, bold=True, color=SURFACE, before=10, after=3, keep=True)
    style_p(doc, "Heading 4", size=10.5, bold=True, color="8F5500", before=8, after=2, keep=True)
    for h in ("Heading 1", "Heading 2", "Heading 3", "Heading 4"):
        doc.styles[h].font.italic = False
    style_p(doc, "Front Title", size=26, bold=True, color=NAVY, before=0, after=14, bdr={"bottom": (SUN, 24, 4)},
            keep=True)
    # figures
    style_p(doc, "Captioned Figure", align=WD_ALIGN_PARAGRAPH.CENTER, before=4, after=2, keep=True)
    style_p(doc, "Figure", align=WD_ALIGN_PARAGRAPH.CENTER, before=4, after=2, keep=True)
    style_p(doc, "Figure Pair", align=WD_ALIGN_PARAGRAPH.CENTER, before=4, after=2, keep=True)
    style_p(doc, "Image Caption", size=8.5, color="5B6B7A", italic=False, before=2, after=10)
    style_p(doc, "Table Caption", size=8.5, color="5B6B7A")
    # callouts
    for kind, fill, edge, ink in (("Note", "EDF5FB", "2F86C8", "1F6AA5"), ("Tip", "FFF6E0", SUN, "A86B00"),
                                  ("Honest", "F7F1E4", "B8975A", "7A5C2C"), ("Warn", "FFF0EA", "FF8A4C", "C0501C")):
        side = {"left": (edge, 24, 8), "top": (fill, 4, 4), "bottom": (fill, 4, 4), "right": (fill, 4, 4)}
        style_p(doc, f"Callout {kind}", size=10, before=0, after=0, shade=fill, bdr=side,
                indent=(Cm(0.45), Cm(0.2)))
        style_p(doc, f"Callout Label {kind}", size=7.5, bold=True, color=ink, spacing_pt=1.5, char=True)
    # code
    style_p(doc, "Source Code", font=MONO, size=8, color="2A3A4A", shade="F6EEDD", before=0, after=8,
            bdr={"left": (SUN, 18, 6), "top": ("F6EEDD", 4, 3), "bottom": ("F6EEDD", 4, 3), "right": ("F6EEDD", 4, 3)},
            indent=(Cm(0.3), Cm(0.1)), line=1.0)
    style_p(doc, "Verbatim Char", font=MONO, size=8.5, color="6B4A12", char=True)
    style_p(doc, "Hyperlink", color=SURFACE, char=True)
    # part divider pages
    style_p(doc, "Part Band", before=0, after=18)
    style_p(doc, "Part Title", size=38, bold=True, color=NAVY, before=0, after=4)
    style_p(doc, "Part Blurb", size=12, color="4A5A6A", before=0, after=20)
    style_p(doc, "Part Item", size=12, bold=True, color=SURFACE, before=3, after=3,
            bdr={"bottom": ("F0E6D0", 6, 4)})
    style_p(doc, "Part Item Number", size=13, bold=True, color=SUN, char=True)
    # TOC levels
    style_p(doc, "TOC Heading", size=1, color="FFFFFF")
    style_p(doc, "toc 1", size=10.5, bold=True, color=NAVY, before=6, after=1)
    style_p(doc, "toc 2", size=9, color="3B4B5C", before=0, after=0, indent=(Cm(0.6), Cm(0)))
    doc.save(str(path))


# =============================================================== post-processing
def anchor_picture(run, image: Path, x_emu: int, y_emu: int, w_emu: int, h_emu: int, name: str, behind=True):
    """Add a picture to run, floating at a fixed page position (behind the text)."""
    inline = run.add_picture(str(image), width=Emu(w_emu), height=Emu(h_emu))._inline
    graphic = inline.find(qn("a:graphic"))
    doc_pr = inline.find(qn("wp:docPr"))
    anchor = parse_xml(
        f'<wp:anchor {nsdecls("wp", "a", "pic", "r")} distT="0" distB="0" distL="0" distR="0" simplePos="0" '
        f'relativeHeight="{1 if behind else 251659264}" behindDoc="{1 if behind else 0}" locked="1" layoutInCell="1" '
        f'allowOverlap="1"><wp:simplePos x="0" y="0"/>'
        f'<wp:positionH relativeFrom="page"><wp:posOffset>{x_emu}</wp:posOffset></wp:positionH>'
        f'<wp:positionV relativeFrom="page"><wp:posOffset>{y_emu}</wp:posOffset></wp:positionV>'
        f'<wp:extent cx="{w_emu}" cy="{h_emu}"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:wrapNone/>'
        f'<wp:docPr id="{doc_pr.get("id")}" name="{name}"/><wp:cNvGraphicFramePr/></wp:anchor>')
    anchor.append(graphic)
    inline.getparent().replace(inline, anchor)


def field(paragraph, instr: str, placeholder: str, bold=True, size=8.5, color=NAVY):
    for kind in ("begin", "instr", "separate", "text", "end"):
        r = paragraph.add_run()
        r.font.bold, r.font.size, r.font.color.rgb = bold, Pt(size), RGBColor.from_string(color)
        if kind == "instr":
            t = OxmlElement("w:instrText"); t.set(qn("xml:space"), "preserve"); t.text = f" {instr} "; r._r.append(t)
        elif kind == "text":
            r.text = placeholder
        else:
            r._r.append(x("fldChar", fldCharType={"begin": "begin", "separate": "separate", "end": "end"}[kind]))


def setup_page(section):
    section.page_width, section.page_height = PAGE_W, PAGE_H
    section.left_margin, section.right_margin = M_LEFT, M_RIGHT
    section.top_margin, section.bottom_margin = M_TOP, M_BOTTOM
    section.header_distance, section.footer_distance = Cm(1.0), Cm(1.0)


def header_footer(section):
    section.header.is_linked_to_previous = False
    section.footer.is_linked_to_previous = False
    hp = section.header.paragraphs[0]
    hp.paragraph_format.tab_stops.add_tab_stop(TEXT_W - Cm(1.1), WD_TAB_ALIGNMENT.RIGHT)
    r = hp.add_run("EARTHSCAPE CLIMATE AGENCY")
    r.font.size, r.font.bold, r.font.color.rgb = Pt(7.5), True, RGBColor.from_string("8A7752")
    put(r._r.get_or_add_rPr(), x("spacing", val=30), RPR_ORDER)
    r = hp.add_run("\tPlatform Documentation")
    r.font.size, r.font.color.rgb = Pt(7.5), RGBColor.from_string("8A7752")
    # the coloured corners: anchored to the page, so they sit in the corners of every page
    c = int(Cm(2.2))
    anchor_picture(hp.add_run(), ASSETS / "corner_tr.png", int(PAGE_W) - c, 0, c, c, "Sun corner")
    anchor_picture(hp.add_run(), ASSETS / "corner_bl.png", 0, int(PAGE_H) - c, c, c, "Sea corner")

    fp = section.footer.paragraphs[0]
    fp.paragraph_format.tab_stops.add_tab_stop(TEXT_W // 2, WD_TAB_ALIGNMENT.CENTER)
    fp.paragraph_format.tab_stops.add_tab_stop(TEXT_W, WD_TAB_ALIGNMENT.RIGHT)
    r = fp.add_run("\tUnderstanding Climate. Predicting Tomorrow.\t")
    r.font.size, r.font.italic, r.font.color.rgb = Pt(7.5), True, RGBColor.from_string("A8957A")
    r = fp.add_run("Page ")
    r.font.size, r.font.bold, r.font.color.rgb = Pt(8.5), True, RGBColor.from_string(NAVY)
    field(fp, "PAGE", "2")
    r = fp.add_run(" of ")
    r.font.size, r.font.bold, r.font.color.rgb = Pt(8.5), True, RGBColor.from_string(NAVY)
    field(fp, "NUMPAGES", "85")


def add_cover(doc):
    """A first section with no margins and no header/footer, holding the full-page cover artwork."""
    body = doc.element.body
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(0)
    anchor_picture(p.add_run(), ASSETS / "cover.jpg", 0, 0, int(PAGE_W), int(PAGE_H), "Cover")
    body.remove(p._p)
    body.insert(0, p._p)
    main_sect = body.find(qn("w:sectPr"))
    cover_sect = copy.deepcopy(main_sect)
    for ref in cover_sect.findall(qn("w:headerReference")) + cover_sect.findall(qn("w:footerReference")):
        cover_sect.remove(ref)
    mar = cover_sect.find(qn("w:pgMar"))
    for k in ("top", "bottom", "left", "right", "header", "footer"):
        mar.set(qn(f"w:{k}"), "0")
    put(p._p.get_or_add_pPr(), cover_sect, PPR_ORDER)


def chapter_heads(doc):
    """Heading 1 and 2 entries from Chapter 1 onwards (the About page's headings are not listed)."""
    out, started = [], False
    for q in doc.paragraphs:
        if q.style.name == "Heading 1":
            started = True
        if started and q.style.name in ("Heading 1", "Heading 2"):
            out.append((1 if q.style.name == "Heading 1" else 2, q.text))
    return out


def add_toc(doc, pages: dict[str, int] | None = None):
    """TOC field, pre-filled with entries (and page numbers from a LibreOffice render when known)."""
    import json
    for p in doc.paragraphs:
        if p.text.strip() != "[[TOC]]":
            continue
        heads = chapter_heads(doc)
        anchor = p._p
        entries = []
        for idx, (lvl, t) in enumerate(heads):
            q = doc.add_paragraph(style=f"toc {lvl}")
            q.paragraph_format.tab_stops.add_tab_stop(TEXT_W, WD_TAB_ALIGNMENT.RIGHT, 1)  # dot leader
            q.add_run(t)
            pg = (pages or {}).get(f"{idx}|{t}")
            r = q.add_run(f"\t{pg if pg else ''}")
            if lvl == 1:
                r.font.color.rgb = RGBColor.from_string("8F5500")
            entries.append(q._p)
        for e in reversed(entries):
            anchor.addnext(e)
        first, last = entries[0], entries[-1]
        # field begin + instruction + separate at the start of the first entry, end after the last
        runs = []
        for kind in ("begin", "instr", "separate"):
            r = OxmlElement("w:r")
            if kind == "instr":
                t = OxmlElement("w:instrText"); t.set(qn("xml:space"), "preserve")
                t.text = ' TOC \\o "1-2" \\h \\z \\u '; r.append(t)
            else:
                r.append(x("fldChar", fldCharType=kind))
            runs.append(r)
        ppr_el = first.find(qn("w:pPr"))
        for r in reversed(runs):
            (ppr_el.addnext(r) if ppr_el is not None else first.insert(0, r))
        end = OxmlElement("w:r"); end.append(x("fldChar", fldCharType="end")); last.append(end)
        anchor.getparent().remove(anchor)
        return


def update_fields_on_open(doc):
    settings = doc.settings.element
    after = ["hdrShapeDefaults", "footnotePr", "endnotePr", "compat", "docVars", "rsids", "mathPr",
             "attachedSchema", "themeFontLang", "clrSchemeMapping", "doNotIncludeSubdocsInStats",
             "doNotAutoCompressPictures", "forceUpgrade", "captions", "readModeInkLockDown", "smartTagType",
             "schemaLibrary", "shapeDefaults", "doNotEmbedSmartTags", "decimalSymbol", "listSeparator"]
    el = x("updateFields", val="true")
    for child in settings:
        if child.tag.split("}")[1] in after:
            child.addprevious(el)
            return
    settings.append(el)


HEX = re.compile(r"^#([0-9A-Fa-f]{6})$")


def style_tables(doc):
    for t in doc.tables:
        tbl = t._tbl
        tp = tbl.tblPr
        put(tp, x("tblW", w=int(TEXT_W.twips) if hasattr(TEXT_W, "twips") else int(TEXT_W / 635), type="dxa"),
            TBLPR_ORDER)
        put(tp, borders("tblBorders", {"top": ("D8C7A2", 6, 0), "left": ("D8C7A2", 6, 0),
                                       "bottom": ("D8C7A2", 6, 0), "right": ("D8C7A2", 6, 0),
                                       "insideH": ("EEE3CC", 4, 0), "insideV": ("FFFFFF", 0, 0)}), TBLPR_ORDER)
        put(tp, x("tblLayout", type="fixed"), TBLPR_ORDER)
        mar = x("tblCellMar")
        for side, v in (("top", 45), ("left", 90), ("bottom", 45), ("right", 90)):
            mar.append(x(side, w=v, type="dxa"))
        put(tp, mar, TBLPR_ORDER)
        rows = t.rows
        ncols = max(len(r.cells) for r in rows)
        # column widths from content length
        weights = [4.0] * ncols
        for r in rows:
            for i, c in enumerate(r.cells[:ncols]):
                weights[i] = max(weights[i], min(len(c.text.strip()), 46) + 2)
        total_tw = int(TEXT_W / 635)
        widths = [int(total_tw * w / sum(weights)) for w in weights]
        grid = tbl.find(qn("w:tblGrid"))
        if grid is not None:
            for g, w in zip(grid.findall(qn("w:gridCol")), widths):
                g.set(qn("w:w"), str(w))
        header_cells = [c.text.strip() for c in rows[0].cells]
        swatch = header_cells[:2] == ["Colour", "Hex"]
        for ri, r in enumerate(rows):
            trpr = r._tr.get_or_add_trPr()
            trpr.append(x("cantSplit"))
            if ri == 0:
                trpr.append(x("tblHeader"))
            for ci, c in enumerate(r.cells):
                tcpr = c._tc.get_or_add_tcPr()
                put(tcpr, x("tcW", w=widths[min(ci, ncols - 1)], type="dxa"), TCPR_ORDER)
                fill = SURFACE if ri == 0 else ("FBF6EC" if ri % 2 == 0 else None)
                if swatch and ri > 0 and ci == 0:
                    m = HEX.match(r.cells[1].text.strip())
                    fill = m.group(1).upper() if m else fill
                if fill:
                    put(tcpr, x("shd", val="clear", color="auto", fill=fill), TCPR_ORDER)
                light_text = swatch and ri > 0 and ci == 0 and fill in (NAVY, SURFACE)
                for p in c.paragraphs:
                    p.paragraph_format.space_before = Pt(0)
                    p.paragraph_format.space_after = Pt(0)
                    p.paragraph_format.line_spacing = 1.05
                    for run in p.runs:
                        run.font.size = Pt(8.5 if ri == 0 else 8)
                        if ri == 0:
                            run.font.bold = True
                            run.font.color.rgb = RGBColor.from_string("F5EFE3")
                        elif light_text:
                            run.font.color.rgb = RGBColor.from_string("F5EFE3")
                            run.font.bold = True
                        elif swatch and ci == 0:
                            run.font.bold = True
        # a little air after each table
        nxt = tbl.getnext()
        if nxt is not None and nxt.tag == qn("w:p"):
            pp = nxt.get_or_add_pPr()
            sp = pp.find(qn("w:spacing"))
            if sp is None:
                put(pp, x("spacing", before=140), PPR_ORDER)


def main(toc_pages=None):
    build = HERE / "out"
    build.mkdir(exist_ok=True)
    md_path = build / "manual_docx.md"
    md_path.write_text(build_markdown(), encoding="utf-8")
    ref = build / "reference.docx"
    make_reference(ref)
    raw = build / "pandoc.docx"
    subprocess.run(["pandoc", str(md_path), "-o", str(raw), "--reference-doc", str(ref),
                    "-f", "markdown+lists_without_preceding_blankline-tex_math_dollars-subscript-superscript"
                          "-raw_tex-yaml_metadata_block-implicit_header_references",
                    "--syntax-highlighting=none", "--resource-path", str(MANUAL)], check=True)
    doc = Document(str(raw))
    setup_page(doc.sections[0])
    header_footer(doc.sections[0])
    add_toc(doc, toc_pages)
    style_tables(doc)
    add_cover(doc)
    if not toc_pages:
        update_fields_on_open(doc)
    for mar in doc.element.body.iter(qn("w:pgMar")):
        if mar.get(qn("w:gutter")) is None:
            mar.set(qn("w:gutter"), "0")
    cp = doc.core_properties
    cp.title, cp.subject = "EarthScape Climate Agency: Platform Documentation", "Climate intelligence platform"
    cp.author = cp.last_modified_by = "EarthScape Climate Agency"
    cp.keywords = "EarthScape, climate, Hadoop, Kafka, machine learning"
    doc.save(str(OUT))
    # drop folder entries from the zip (Word can refuse them via co-editing services)
    tmp = OUT.with_suffix(".tmp")
    with zipfile.ZipFile(OUT) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            if not item.filename.endswith("/"):
                zout.writestr(item, zin.read(item.filename))
    tmp.replace(OUT)
    print(f"{OUT.name}: {Fig.n} figures, {len(doc.tables)} tables, {OUT.stat().st_size / 1e6:.1f} MB")


def libreoffice_pages() -> dict[str, int]:
    """Render the .docx with LibreOffice and find the page each heading starts on."""
    import tempfile
    import pypdfium2 as pdfium
    soffice = r"C:\\Program Files\\LibreOffice\\program\\soffice.exe"
    tmp = Path(tempfile.mkdtemp(prefix="es-docx-"))
    subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", str(tmp), str(OUT)], check=True,
                   capture_output=True)
    pdf = pdfium.PdfDocument(str(tmp / (OUT.stem + ".pdf")))
    texts = [re.sub(r"\\s+", " ", pdf[i].get_textpage().get_text_range()) for i in range(len(pdf))]
    doc = Document(str(OUT))
    heads = chapter_heads(doc)
    # skip the contents pages: start after the last page that lists the final heading twice-ish
    start = next(i for i, t in enumerate(texts) if "Executive summary" in t and "What the platform does" in t
                 and "Chapter 1".upper() in t.upper() and "Key facts" not in t[:0]) if False else 0
    pages, pos = {}, 0
    toc_end = max(i for i, t in enumerate(texts[:12]) if "Glossary" in t) if any("Glossary" in t for t in texts[:12]) else 2
    pos = toc_end + 1
    for idx, (lvl, t) in enumerate(heads):
        needle = re.sub(r"\\s+", " ", t)[:40]
        short = needle[:16]
        hit = next((i for i in range(pos, len(texts)) if needle in texts[i]), None)
        if hit is None:
            hit = next((i for i in range(pos, len(texts)) if short in texts[i]), None)
        for i in ([hit] if hit is not None else []):
            if True:
                pages[f"{idx}|{t}"] = i + 1
                pos = i
                break
    return pages, len(pdf), toc_end


if __name__ == "__main__":
    main()
    pages, n, toc_end = libreoffice_pages()
    main(pages)
    pages2, n2, _ = libreoffice_pages()
    moved = sum(1 for k in pages if pages2.get(k) != pages[k])
    print(f"LibreOffice render: {n2} pages; {len(pages2)} headings located; {moved} moved between passes")
