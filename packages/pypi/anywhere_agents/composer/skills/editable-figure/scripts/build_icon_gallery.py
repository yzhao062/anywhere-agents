"""Build the offline icon index. Uses the same paths as the PowerPoint helper."""

import argparse
from html import escape
import json
import re

from native_icons import ICONS, PALETTE, SYMBOLS, export_svg


def cards():
    groups = {
        "line-art": "Line art · Agents and equipment",
        "soft": "Soft illustration · Objects",
        "technical": "Technical perspective · Equipment",
    }
    art = json.loads((ICONS / "art.json").read_text(encoding="utf-8"))
    seen = set(SYMBOLS)
    for item in art:
        name = item["id"]
        if name in seen or item["family"] not in groups:
            raise ValueError(f"Duplicate ID or unknown family for {name}")
        seen.add(name)
    if any(not re.fullmatch("[a-z][a-z0-9-]*", name) for name in seen):
        raise ValueError("Use lowercase asset IDs with digits and hyphens")
    if {f.stem for f in ICONS.glob("*.png")} != seen - set(SYMBOLS):
        raise ValueError("PNG files and art.json IDs differ")

    for family, title in groups.items():
        yield f'<section id="{family}"><h2>{title}</h2><div class="grid">'
        for item in art:
            if item["family"] == family:
                name = item["id"]
                note = escape(item["description"])
                yield (f'<a href="{name}.png" target="_blank" rel="noopener"><img src="{name}.png" alt="">'
                       f'<strong>{name}</strong><small>{note}</small></a>')
        yield "</div></section>"
    yield '<section id="symbols"><h2>Native symbols · 24-unit grid</h2><div class="grid">'
    for name in SYMBOLS:
        yield f'<a download="{name}.svg">{export_svg(name)}<strong>{name}</strong></a>'
    yield "</div></section>"


def render():
    template = (ICONS / "template.html").read_text(encoding="utf-8")
    for key in ("ink", "mutedText", "mintStroke", "coralStroke", "tealStroke", "goldStroke"):
        value = PALETTE[key]
        if not re.fullmatch("#[a-fA-F0-9]{6}", value):
            raise ValueError(f"Invalid palette color: {key}")
        template = template.replace("{{" + key + "}}", value)
    return template.replace("<!-- cards -->", "\n".join(cards()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    page = ICONS / "index.html"
    result = render()
    if args.check:
        if not page.exists() or page.read_bytes() != result.encode("utf-8"):
            raise SystemExit("Run build_icon_gallery.py to refresh index.html")
    else:
        page.write_bytes(result.encode("utf-8"))
