from io import BytesIO
from importlib.util import find_spec
from pathlib import Path
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

SCRIPTS = Path(__file__).resolve().parents[1] / "skills/editable-figure/scripts"
sys.path.insert(0, str(SCRIPTS))
from native_icons import ICONS, PALETTE, SYMBOLS, add_symbol, export_svg
sys.path.pop(0)


class TestSymbols(unittest.TestCase):
    def test_gallery_matches_library(self):
        subprocess.run([sys.executable, str(SCRIPTS / "build_icon_gallery.py"), "--check"],
                       check=True, cwd=SCRIPTS.parent)

    def test_portable_build_and_checks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            icons = root / "assets/icons"
            shutil.copytree(ICONS, icons)
            (root / "references").mkdir()
            shutil.copy(SCRIPTS.parent / "references/default-palette.json", root / "references")
            (root / "scripts").mkdir()
            for name in ("native_icons.py", "build_icon_gallery.py"):
                shutil.copy(SCRIPTS / name, root / "scripts")

            def build(*args):
                return subprocess.run([sys.executable, "scripts/build_icon_gallery.py", *args],
                                      cwd=root, capture_output=True)

            page = icons / "index.html"
            page.write_bytes(page.read_bytes().replace(b"\n", b"\r\n"))
            self.assertNotEqual(build("--check").returncode, 0)
            self.assertEqual(build().returncode, 0)
            self.assertEqual(page.read_bytes(), (ICONS / "index.html").read_bytes())
            art = icons / "art.json"
            items = json.loads(art.read_text(encoding="utf-8"))
            items[0]["description"] = "<example>"
            art.write_text(json.dumps(items), encoding="utf-8")
            self.assertEqual(build().returncode, 0)
            self.assertIn(b"&lt;example&gt;", page.read_bytes())
            for key, value in (("id", "shield"), ("id", "bad id"), ("family", "other"), ("id", "missing")):
                with self.subTest(field=key, value=value):
                    records = [dict(items[0], **{key: value}), *items[1:]]
                    art.write_text(json.dumps(records), encoding="utf-8")
                    self.assertNotEqual(build().returncode, 0)

    def test_invalid_symbol_paths(self):
        from unittest.mock import patch

        for data in ('M 1 2 H 4', 'M 1,2', 'M 0 2 L 25 1', 'M 3 4 L 2', 'L 3 4', 'M 1 2 "'):
            with self.subTest(path=data), patch.dict(SYMBOLS, bad=data):
                with self.assertRaises(ValueError):
                    export_svg("bad")

    @unittest.skipUnless(find_spec("PIL"), "Pillow is optional")
    def test_picture_assets(self):
        from PIL import Image

        for item in json.loads((ICONS / "art.json").read_text(encoding="utf-8")):
            with self.subTest(name=item["id"]), Image.open(ICONS / (item["id"] + ".png")) as image:
                image.load()
                self.assertIsNotNone(image.getbbox())
                transparent, opaque = image.getchannel("A").getextrema()
                self.assertEqual(transparent, 0)
                self.assertGreater(opaque, 0)

    def test_svg(self):
        self.assertEqual(ET.fromstring(export_svg("clock"))[0].get("stroke"), PALETTE["ink"])
        self.assertEqual(ET.fromstring(export_svg("clock", PALETTE["mintStroke"]))[0].get("stroke"),
                         PALETTE["mintStroke"])
        self.assertEqual(len(SYMBOLS), len(set(SYMBOLS.values())))
        for name, path in SYMBOLS.items():
            svg = ET.fromstring(export_svg(name, "226688"))
            self.assertEqual(svg[0].get("d"), path)
            self.assertEqual(svg[0].get("stroke"), "#226688")
            self.assertEqual(svg[0].get("stroke-linecap"), "round")
        with self.assertRaises(ValueError):
            export_svg("clock", 'ffffff"')

    @unittest.skipUnless(find_spec("pptx"), "python-pptx is optional")
    def test_native_round_trip(self):
        from pptx import Presentation
        from pptx.enum.shapes import MSO_SHAPE_TYPE

        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[6])
        with self.assertRaises(ValueError):
            add_symbol(slide, "clock", 0, 0, 0)
        for i, name in enumerate(SYMBOLS):
            add_symbol(slide, name, i * 300000, 100, 240000, PALETTE["coralStroke"])
        output = BytesIO()
        deck.save(output)
        shapes = Presentation(output).slides[0].shapes
        self.assertEqual(len(shapes), len(SYMBOLS))
        for i, shape in enumerate(shapes):
            self.assertEqual(shape.shape_type, MSO_SHAPE_TYPE.FREEFORM)
            self.assertEqual((shape.left, shape.top), (i * 300000, 100))
            self.assertEqual((shape.width, shape.height), (240000, 240000))
            self.assertEqual("#" + str(shape.line.color.rgb), PALETTE["coralStroke"])
            self.assertEqual(shape.line.width, 16500)
            path, = shape._element.xpath("./p:spPr/a:custGeom/a:pathLst/a:path")
            self.assertEqual(path.get("fill"), "none")
            self.assertTrue(shape._element.xpath("./p:spPr/a:noFill"))
            self.assertTrue(shape._element.xpath('./p:spPr/a:ln[@cap="rnd"]/a:round'))
            self.assertEqual((path.get("w"), path.get("h")), ("2400", "2400"))
            coords = [int(pt.get(a)) for node in path for pt in node for a in ("x", "y")]
            expected = [round(float(n) * 100) for n in SYMBOLS[shape.name].split() if not n.isalpha()]
            self.assertEqual(coords, expected)
            self.assertTrue(all(0 <= x <= 2400 for x in coords))


if __name__ == "__main__":
    unittest.main()
