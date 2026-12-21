"""Pull existing docs/*.md files into the manual, adapted (title, mermaid, local links, columns, sections removed)."""
from __future__ import annotations

import re
from pathlib import Path

DOCS = Path(__file__).resolve().parents[2]


def include(name: str, drop_sections: tuple[str, ...] = (), drop_columns: tuple[str, ...] = (), shift: int = 0) -> str:
    """Body of an existing docs/*.md file, adapted for the manual."""
    s = (DOCS / name).read_text(encoding="utf-8")
    s = re.sub(r"^# .*\n", "", s, count=1)
    s = re.sub(r"^_Last updated:.*\n", "", s, flags=re.M)
    s = re.sub(r"```mermaid.*?```\n?", "", s, flags=re.S)
    for sec in drop_sections:  # remove "## sec ..." up to the next "## "
        s = re.sub(rf"^## {re.escape(sec)}.*?(?=^## |\Z)", "", s, flags=re.S | re.M)
    s = re.sub(r"\[([^\]]+)\]\((?!http)[^)]+\)", r"\1", s)  # local links -> text
    for col in drop_columns:
        s = _drop_column(s, col)
    if shift:
        s = re.sub(r"^(#{2,5}) ", lambda m: "#" * (len(m.group(1)) + shift) + " ", s, flags=re.M)
    return s


def _drop_column(s: str, header: str) -> str:
    out, idx = [], None
    for line in s.split("\n"):
        if line.startswith("|"):
            cells = line.strip().strip("|").split("|")
            if idx is None and header in [c.strip() for c in cells]:
                idx = [c.strip() for c in cells].index(header)
            if idx is not None and len(cells) > idx:
                cells.pop(idx)
                line = "|" + "|".join(cells) + "|"
        else:
            idx = None if line.strip() == "" else idx
        out.append(line)
    return "\n".join(out)


