"""Render the same 24-unit line drawing as SVG or a PowerPoint freeform."""

import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
ICONS = ROOT / "assets" / "icons"
PALETTE = json.loads((ROOT / "references/default-palette.json").read_text(encoding="utf-8"))["tokens"]
SYMBOLS = json.loads((ICONS / "symbols.json").read_text(encoding="utf-8"))
STROKE = 1.65
COMMANDS = {"M": ("moveTo", 1), "L": ("lnTo", 1), "C": ("cubicBezTo", 3), "Z": ("close", 0)}


def _color(value):
    value = value.removeprefix("#")
    if not re.fullmatch("[0-9a-fA-F]{6}", value):
        raise ValueError("Expected six RGB hex digits")
    return value


def _segments(name):
    tokens = SYMBOLS[name].split()
    if tokens[:1] != ["M"]:
        raise ValueError(f"{name}: expected initial M")
    segments = []
    while tokens:
        command = tokens.pop(0)
        if command not in COMMANDS:
            raise ValueError(f"{name}: unsupported command {command!r}")
        tag, points = COMMANDS[command]
        count = points * 2
        coords, tokens = tokens[:count], tokens[count:]
        if len(coords) != count or any(
            not re.fullmatch(r"[0-9]+(?:[.][0-9]{1,2})?", n) or float(n) > 24
            for n in coords
        ):
            raise ValueError(f"{name}: invalid coordinates for {command}")
        segments.append((tag, [str(round(float(n) * 100)) for n in coords]))
    return segments


def export_svg(name, color=PALETTE["ink"]):
    """Return standalone SVG markup with a transparent background."""
    _segments(name)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24">'
        f'<path d="{SYMBOLS[name]}" fill="none" stroke="#{_color(color)}" '
        f'stroke-width="{STROKE}" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    )


def add_symbol(slide, name, left, top, size, color=PALETTE["ink"]):
    """Add one editable symbol. Position and square side length are in EMUs."""
    from pptx.dml.color import RGBColor
    from pptx.oxml.xmlchemy import OxmlElement

    if size <= 0:
        raise ValueError("Symbol size must be positive")
    rgb = RGBColor.from_string(_color(color))
    path = OxmlElement("a:path")
    path.attrib.update({"w": "2400", "h": "2400", "fill": "none"})
    for tag, coords in _segments(name):
        node = OxmlElement("a:" + tag)
        for x, y in zip(coords[::2], coords[1::2]):
            point = OxmlElement("a:pt")
            point.set("x", x)
            point.set("y", y)
            node.append(point)
        path.append(node)

    builder = slide.shapes.build_freeform(0, 0)
    builder.add_line_segments([(size, size)], close=False)
    shape = builder.convert_to_shape(left, top)
    shape.name = name
    paths = shape._element.xpath("./p:spPr/a:custGeom/a:pathLst")[0]
    paths.replace(paths[0], path)
    shape.fill.background()
    shape.shadow.inherit = False
    shape.line.color.rgb = rgb
    shape.line.width = max(1, round(size * STROKE / 24))
    line = shape._element.spPr.ln
    line.set("cap", "rnd")
    line.append(OxmlElement("a:round"))
    return shape
