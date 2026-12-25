"""Check the values and visual identities that reach the plotted examples."""
import csv
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET


SKILLS = Path(__file__).resolve().parents[1] / "skills"
EXAMPLE = SKILLS / "programmatic-figure/examples/qwen"
PALETTE = SKILLS / "editable-figure/references/default-palette.json"


def labels(path):
    return [t.text for t in ET.parse(path).iter("{http://www.w3.org/2000/svg}text")]


@unittest.skipUnless(importlib.util.find_spec("matplotlib"), "requires Matplotlib")
class PlotExamplesTest(unittest.TestCase):
    def test_standalone_plots_use_explicit_palette(self):
        for script, data, svg in (("plot.py", "score-counts.csv", "score-cutoffs.svg"),
                                  ("ablation/plot.py", "seeds.csv", "ablation.svg")):
            with self.subTest(script=script), tempfile.TemporaryDirectory() as tmp:
                source = EXAMPLE.parent / script
                out = Path(tmp)
                builder = shutil.copy(source, out)
                palette = json.loads(PALETTE.read_text())
                palette["tokens"]["ink"] = "#123456"
                custom = out / "custom.json"
                custom.write_text(json.dumps(palette))
                subprocess.run([sys.executable, builder, "--out", out, "--data", source.parent / data,
                                "--palette", custom], check=True)
                self.assertIn("#123456", (out / svg).read_text(encoding="utf-8"))

    def test_both_zero_counts_are_visible(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            data = out / "scores.csv"
            data.write_text("score,negative,positive\n0.1,10,0\n0.5,5,5\n0.7,2,3\n0.8,0,0\n0.9,0,0\n")
            subprocess.run([sys.executable, EXAMPLE.parent / "plot.py", "--out", out, "--data", data], check=True)
            panel = ET.parse(out / "score-cutoffs.svg").find(".//*[@id='axes_2']")
            values = [t.text for t in panel.findall("./{*}g/{*}text") if t.text and t.text.isdigit()]
            self.assertCountEqual(values, ["7", "8", "0", "0"])

    def test_thresholds_and_observed_seeds(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            for builder in ("plot.py", "ablation/plot.py"):
                subprocess.run([sys.executable, EXAMPLE.parent / builder, "--out", out], check=True)
            counts = labels(out / "score-cutoffs.svg")
            self.assertTrue({"0.5", "0.8", "≥ 0.5", "≥ 0.8", "14", "30", "1", "15"} <= set(counts))
            ablation = labels(out / "ablation.svg")
            self.assertIn("15.5  (n=2)", ablation)
            self.assertIn("0.83  (n=3)", ablation)
            tokens = json.loads(PALETTE.read_text())["tokens"]
            series = ET.parse(out / "ablation.svg").find(".//*[@id='axes_1']")
            seeds = [u.get("style", "") for u in series.findall(".//{*}use") if "fill:" in u.get("style", "")]
            observed = [s for s in seeds if any(tokens[k].lower() in s for k in ("mint", "coral"))]
            self.assertEqual(len(observed), 9)
            for style, role in zip(observed, ["coral"] * 3 + ["mint"] * 6):
                self.assertIn(f"fill: {tokens[role]}".lower(), style)
            legend = ET.parse(out / "score-cutoffs.svg").find(".//*[@id='legend_1']")
            patches = legend.findall(".//{*}path")
            self.assertEqual(len(patches), 2)
            for patch, role in zip(patches, ("mint", "coral")):
                self.assertIn(f"fill: {tokens[role]}".lower(), patch.get("style"))
            for file in ("score-cutoffs.svg", "ablation.svg"):
                content = (out / file).read_text(encoding="utf-8").lower()
                for role in ("ink", "mutedText", "coralStroke", "mintStroke"):
                    self.assertIn(tokens[role].lower(), content)


@unittest.skipUnless(importlib.util.find_spec("matplotlib") and importlib.util.find_spec("fontTools"),
                     "requires Matplotlib and fontTools")
class MissingMeasurementsTest(unittest.TestCase):
    def test_partial_benchmark_and_unpaired_effort(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copy(EXAMPLE / "plot.py", root)
            shutil.copytree(EXAMPLE / "logos", root / "logos")
            with (EXAMPLE / "benchmarks.csv").open(newline="") as src:
                rows = list(csv.DictReader(src))
            for row in rows:
                row["Qwen3.8-Max-0902"] = ""
            with (root / "benchmarks.csv").open("w", newline="") as dest:
                writer = csv.DictWriter(dest, fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
            with (EXAMPLE / "efficiency.csv").open(newline="") as src:
                runs = list(csv.DictReader(src))
            with (root / "efficiency.csv").open("w", newline="") as dest:
                writer = csv.DictWriter(dest, fieldnames=runs[0].keys())
                writer.writeheader()
                writer.writerows(r for r in reversed(runs) if not (
                    r["benchmark"] == "Work360" and r["model"] == "Qwen4-Max" and r["effort"] == "Xhigh"))
            palette = json.loads(PALETTE.read_text())
            palette["tokens"].update(coralStroke="#933018", mutedText="#393939", slate="#405355")
            custom = root / "custom.json"
            custom.write_text(json.dumps(palette))
            subprocess.run([sys.executable, root / "plot.py", "--out", root, "--palette", custom], check=True)
            bars = labels(root / "benchmarks.svg")
            self.assertEqual(bars.count("n/a"), len(rows) + 1)
            self.assertFalse(any(s and s.startswith("Largest ") for s in bars))
            gaps = [s for s in labels(root / "efficiency.svg") if s and s.startswith("Xhigh gap")]
            self.assertEqual(gaps, ["Xhigh gap ≈137k tokens"])
            for file in ("benchmarks.svg", "efficiency.svg"):
                self.assertIn("stroke: #933018", (root / file).read_text(encoding="utf-8"))
            legend = ET.parse(root / "benchmarks.svg").find(".//*[@id='legend_1']")
            patches = [node.attrib["style"] for node in legend.findall(".//{*}path") if "style" in node.attrib]
            tokens = palette["tokens"]
            pairs = [("coral", "coralStroke"), ("mint", "mintStroke"), ("teal", "tealStroke"),
                     ("gold", "goldStroke"), ("gray", "slate"), ("slate", "ink")]
            self.assertEqual(len(patches), len(pairs))
            for style, (fill, stroke) in zip(patches, pairs):
                self.assertIn(f"fill: {tokens[fill]}".lower(), style)
                self.assertIn(f"stroke: {tokens[stroke]}".lower(), style)
