"""Contract tests for the Antigravity-backed Gemini reviewer dispatcher."""
from __future__ import annotations

import ast
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import agent_models  # noqa: E402  the resolver the dispatcher reads the registry through

DISPATCH = ROOT / "skills" / "implement-review" / "scripts" / "dispatch-gemini.py"
HEALTH = ROOT / "skills" / "implement-review" / "scripts" / "health-check.py"
PYTHON = Path(sys.executable).resolve()
GIT = shutil.which("git")

# A tmp registry keeps these tests independent of the live values: they check
# that the dispatcher follows whatever the registry says, not what it says today.
# The stems below are fixtures shaped like an Agy listing, not the live choice.
FIXTURE_STEM = "gemini-4-argon"
FIXTURE_FALLBACK_STEM = "gemini-3.8-flash"
FIXTURE_EFFORT = "high"
FIXTURE_SLUG = f"{FIXTURE_STEM}-{FIXTURE_EFFORT}"
FIXTURE_FALLBACK_SLUG = f"{FIXTURE_FALLBACK_STEM}-{FIXTURE_EFFORT}"


def write_registry(
    directory: Path,
    stem: str = FIXTURE_STEM,
    effort: str = FIXTURE_EFFORT,
    fallback: str | None = FIXTURE_FALLBACK_STEM,
    name: str = "agent-models.json",
    reviewer: dict | None = None,
) -> Path:
    agy = {"model": stem, "effort": effort}
    if fallback:
        agy["fallback_model"] = fallback
    payload = {
        "schema": 1,
        "families": {
            "claude": {"model": "fixture-claude", "effort": "medium"},
            "codex": {"model": "fixture-codex", "effort": "low"},
            "agy": agy,
        },
        "roles": {"reviewer": {"agy": reviewer}} if reviewer else {},
    }
    path = directory / name
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def setUpModule() -> None:
    """A dispatcher sweeps dead dispatchers' snapshots out of its temp root,
    so the ones these tests start, in a subprocess or in this process, get a
    temp root of their own. Windows has no sweep."""
    if os.name == "nt":
        return
    temp_root = tempfile.mkdtemp(prefix="dispatch-tests-")
    unittest.addModuleCleanup(shutil.rmtree, temp_root, ignore_errors=True)
    for patcher in (
        mock.patch.dict(os.environ, {"TMPDIR": temp_root}),
        mock.patch.object(tempfile, "tempdir", temp_root),
    ):
        patcher.start()
        unittest.addModuleCleanup(patcher.stop)


def plant_snapshots(temp_root: Path) -> dict[str, Path]:
    """State directories with a snapshot each. Only `gone` is one a sweep may
    remove:

    gone      its dispatcher has exited, and it holds no prompt-relay
    running   its dispatcher still runs (this process)
    guarded   its dispatcher is process 1, which a test may not signal
    launched  its dispatcher has exited, and it holds a prompt-relay
    linked    a link to a directory elsewhere, under a dead dispatcher's name
    unparsed  a name that carries no process id
    """
    finished = subprocess.Popen([sys.executable, "-c", "pass"])
    finished.wait()
    names = {
        "gone": f"implement-review-claude-0a1b2c3d-round1-{finished.pid}-6baf9c74e9d93ba6",
        "running": f"implement-review-grok-0a1b2c3d4e5f-round2-{os.getpid()}-uw4zo28s",
        "guarded": "implement-review-gemini-0a1b2c3d-round3-1-0123456789abcdef",
        "launched": f"implement-review-gemini-0a1b2c3d-round4-{finished.pid}-fedcba9876543210",
        "linked": f"implement-review-claude-0a1b2c3d-round5-{finished.pid}-link",
        "unparsed": "implement-review-gemini-notes",
    }
    planted = {key: temp_root / name for key, name in names.items()}
    elsewhere = temp_root / "elsewhere"
    for key, state_dir in planted.items():
        target = elsewhere if key == "linked" else state_dir
        (target / "staged-snapshot").mkdir(parents=True)
        (target / "staged-snapshot" / "kept.txt").write_text("tracked\n", encoding="utf-8")
        (target / "review-model").write_text("model=m effort=e\n", encoding="utf-8")
    (planted["launched"] / "prompt-relay").write_text("review request\n", encoding="utf-8")
    planted["linked"].symlink_to(elsewhere, target_is_directory=True)
    return planted


def break_snapshot_export(repo: Path, name: str) -> None:
    """Make the index export fail at `name` while `git diff --cached` still
    works: a required smudge filter runs only when a file is written out,
    so the files that sort before `name` are exported first."""
    for key, value in (
        ("filter.broken.clean", "cat"),
        ("filter.broken.smudge", "false"),
        ("filter.broken.required", "true"),
    ):
        subprocess.run([GIT, "config", key, value], cwd=repo, check=True)
    attributes = repo / ".git" / "info" / "attributes"
    attributes.parent.mkdir(parents=True, exist_ok=True)
    attributes.write_text(f"{name} filter=broken\n", encoding="utf-8")


def load_dispatch_module(registry: Path | None = None):
    """Load the dispatcher; its registry constants read AGENT_MODELS_FILE at import."""
    spec = importlib.util.spec_from_file_location("dispatch_gemini", DISPATCH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    patch = {"AGENT_MODELS_FILE": str(registry)} if registry else {}
    with mock.patch.dict(os.environ, patch):
        spec.loader.exec_module(module)
    return module


MOCK_AGY = r'''#!/usr/bin/env python3
import json
import os
import re
import sys
import time
from pathlib import Path

log = Path(os.environ["MOCK_AGY_LOG"])
log.mkdir(parents=True, exist_ok=True)
(log / "args.json").write_text(json.dumps(sys.argv[1:]), encoding="utf-8")
# Agy 1.2.16 rejects an --effort that conflicts with the tier in the slug.
argv = sys.argv[1:]
if "--model" in argv and "--effort" in argv:
    slug = argv[argv.index("--model") + 1]
    effort = argv[argv.index("--effort") + 1]
    tier = slug.rsplit("-", 1)[-1]
    if tier in ("low", "medium", "high", "xhigh") and tier != effort:
        print(f"error: --model {slug} conflicts with --effort={effort}", file=sys.stderr)
        raise SystemExit(2)

if sys.argv[1:] == ["--version"]:
    print("Antigravity CLI 1.2.0")
    raise SystemExit(0)
if sys.argv[1:] == ["models"]:
    print(os.environ.get("MOCK_AGY_MODELS", "gemini-4-argon-high\ngemini-3.8-flash-high"))
    raise SystemExit(0)

event = json.loads(sys.stdin.readline())
prompt = event["message"]["content"]
(log / "prompt.txt").write_text(prompt, encoding="utf-8")
# What the reviewer could see: the snapshot is gone once the dispatcher exits.
(log / "cwd-files.json").write_text(json.dumps(sorted(os.listdir("."))), encoding="utf-8")
# Agy writes the label of the model it propagates to its backend into the file
# --log-file names, after an earlier line that is pre-auth noise and not the
# effective model. MOCK_AGY_ACTUAL_LABEL names another model to simulate a run
# that did not use the request; MOCK_AGY_NO_LOG leaves the file unwritten.
if "--log-file" in argv and not os.environ.get("MOCK_AGY_NO_LOG"):
    label = os.environ.get("MOCK_AGY_ACTUAL_LABEL")
    if label is None:
        parts = argv[argv.index("--model") + 1].split("-")
        tier = parts.pop() if parts[-1] in ("low", "medium", "high", "xhigh") else None
        label = " ".join(part.capitalize() for part in parts)
        if tier:
            label += f" ({tier.capitalize()})"
    Path(argv[argv.index("--log-file") + 1]).write_text(
        "W Model ID unlisted-noise not in local config, defaulting to CCPA\n"
        f'I Propagating selected model override to backend: label="{label}"\n',
        encoding="utf-8",
    )
round_match = re.search(r"<!-- Round (\d+) -->", prompt)
round_num = round_match.group(1) if round_match else "1"
padding = "Independent review evidence. " * 24
review = (
    f"<!-- Round {round_num} -->\n\n"
    "## Verification notes\n\n"
    "- `git diff --cached --no-ext-diff` completed successfully.\n\n"
    "Verification status: VERIFIED\n\n"
    "## New\n\nNo findings. " + padding + "\n\n"
    "## Previously raised\n\nNone.\n\n"
    "Commit verdict: PASS\n"
)
# MOCK_AGY_RESPONSE picks the shape of the final response: a whole review (the
# default), the opening narration a quota stop leaves behind, a narration
# followed by the review, or a review missing its verdict or its marker. The
# last four are the shapes Codex reproduced on 2026-09-15 against the first
# recovery rule: two carry the review lines only inside quoted code, and two
# carry them around a review that is not finished.
kind = os.environ.get("MOCK_AGY_RESPONSE", "review")
narration = "I will begin by reading the staged diff and running the tests. " * 12
fence = "`" * 3
if kind == "narration":
    response = narration
elif kind == "preamble":
    response = "I have started the build and will wait for it.\n\n" + review
elif kind == "no-verdict":
    response = review.replace("Commit verdict: PASS\n", "")
elif kind == "no-marker":
    response = review.replace(f"<!-- Round {round_num} -->\n\n", "")
elif kind == "other-round":
    response = review.replace(
        f"<!-- Round {round_num} -->", f"<!-- Round {int(round_num) - 1} -->"
    )
elif kind == "quoted-template":
    response = (
        "I will write the review in this shape once the suite finishes:\n\n"
        f"{fence}markdown\n<!-- Round {round_num} -->\n\n"
        "## Verification notes\n\n<commands and their results>\n\n"
        "Verification status: VERIFIED\n\n"
        "## New\n\n<findings>\n\n"
        f"Commit verdict: PASS\n{fence}\n\n" + narration
    )
elif kind == "quoted-status":
    response = (
        f"<!-- Round {round_num} -->\n\n" + narration + "\n\n"
        f"The review will end like this:\n\n{fence}text\n"
        f"Verification status: VERIFIED\nCommit verdict: PASS\n{fence}\n"
    )
elif kind == "truncated-draft":
    response = (
        f"<!-- Round {round_num} -->\n\n"
        "## Verification notes\n\n"
        "- `git diff --cached --no-ext-diff` completed successfully.\n\n"
        "Verification status: VERIFIED\n\n"
        "Commit verdict: PASS\n\n"
        "## New\n\n### 1. High: the publication path\n\n" + padding +
        "The dispatcher then"
    )
elif kind == "pending-verdict":
    response = review.replace(
        "Commit verdict: PASS\n",
        "Commit verdict: will be PASS if the remaining checks succeed.\n",
    )
else:
    response = review
print(json.dumps({"event": "init", "model": "gemini-3.8-flash-high"}), flush=True)
time.sleep(float(os.environ.get("MOCK_AGY_DELAY_SECONDS", "0")))
# The working directory is the staged snapshot inside the state directory, so a
# test can occupy the dispatcher's backend-failure path with a directory.
if os.environ.get("MOCK_AGY_BLOCK_RECORD"):
    (Path.cwd().parent / "backend-failure").mkdir()
payload = {"response": response}
# Older Antigravity builds omit status, so the fixture carries the field only
# when a test asks for it.
for key in ("status", "error"):
    value = os.environ.get("MOCK_AGY_" + key.upper())
    if value:
        payload[key] = value
print(json.dumps({"event": "result", "result": payload}))
'''


class DispatchGeminiUnitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.module = load_dispatch_module()

    def test_script_exists(self) -> None:
        self.assertTrue(DISPATCH.is_file())

    def test_defaults_come_from_the_registry(self) -> None:
        """The slug, the fallback slug, and the effort are the registry's Agy
        reviewer row, so a registry change reaches the dispatcher with no edit
        to it. Nothing in the dispatcher names a value."""
        with tempfile.TemporaryDirectory() as temp:
            registry = write_registry(Path(temp))
            module = load_dispatch_module(registry)
            self.assertEqual(module.DEFAULT_MODEL, FIXTURE_SLUG)
            self.assertEqual(module.FALLBACK_MODEL, FIXTURE_FALLBACK_SLUG)
            self.assertEqual(module.DEFAULT_EFFORT, FIXTURE_EFFORT)
            changed = write_registry(
                Path(temp), stem="fixture-9-alpha", effort="medium",
                fallback="fixture-8-beta", name="changed.json",
            )
            module = load_dispatch_module(changed)
            self.assertEqual(module.DEFAULT_MODEL, "fixture-9-alpha-medium")
            self.assertEqual(module.FALLBACK_MODEL, "fixture-8-beta-medium")
            self.assertEqual(module.DEFAULT_EFFORT, "medium")
            without_fallback = write_registry(Path(temp), fallback=None, name="bare.json")
            self.assertIsNone(load_dispatch_module(without_fallback).FALLBACK_MODEL)

    def test_defaults_match_the_live_registry_without_an_override(self) -> None:
        # No AGENT_MODELS_FILE: the dispatcher reads the registry in this repo.
        module = load_dispatch_module()
        row = agent_models.resolve("agy", "reviewer")
        self.assertEqual(module.DEFAULT_MODEL, row["slug"])
        self.assertEqual(module.DEFAULT_EFFORT, row["effort"])

    def test_no_registry_means_no_default_and_a_message_that_names_it(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            module = load_dispatch_module(Path(temp) / "no-such-registry.json")
        self.assertIsNone(module.DEFAULT_MODEL)
        self.assertIsNone(module.DEFAULT_EFFORT)
        with mock.patch.dict(os.environ):
            os.environ.pop("ANTIGRAVITY_DISPATCH_MODEL", None)
            os.environ.pop("ANTIGRAVITY_DISPATCH_EFFORT", None)
            with self.assertRaises(module.RegistryUnavailable) as caught:
                module.requested_model()
        self.assertIn("registry", str(caught.exception))
        self.assertIn("agent-models", str(caught.exception))
        # Both overrides together need no registry; one alone still does.
        with mock.patch.dict(os.environ, {"ANTIGRAVITY_DISPATCH_MODEL": "named-model-high",
                                          "ANTIGRAVITY_DISPATCH_EFFORT": "high"}):
            self.assertEqual(module.requested_model(), ("named-model-high", "high", False))
        with mock.patch.dict(os.environ, {"ANTIGRAVITY_DISPATCH_MODEL": "named-model-high"}):
            os.environ.pop("ANTIGRAVITY_DISPATCH_EFFORT", None)
            with self.assertRaises(module.RegistryUnavailable):
                module.requested_model()

    def test_no_model_or_effort_literal_in_the_dispatcher(self) -> None:
        """The drift scan finds none: every default comes from the registry."""
        text = DISPATCH.read_text(encoding="utf-8")
        hits = [line for _, _, line in agent_models.scan_text(text)]
        self.assertEqual(hits, [], "dispatch-gemini.py names a model or effort literal")

    def test_normalize_trims_preface_before_round_marker(self) -> None:
        value = self.module.normalize_review(
            "preface\n<!-- Round 4 -->\nbody\n", 4
        )
        self.assertEqual(value, "<!-- Round 4 -->\nbody\n")

    def test_normalize_inserts_missing_round_marker(self) -> None:
        value = self.module.normalize_review("body\n", 3)
        self.assertEqual(value, "<!-- Round 3 -->\n\nbody\n")

    def _publish(self, response: str, round_num: int, existing: str | None = None):
        """Run publish_review in a scratch directory; return what it left behind."""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "Review-Antigravity.md"
            if existing is not None:
                path.write_text(existing, encoding="utf-8")
            published, error = self.module.publish_review(
                response, path, round_num, int(time.time()) - 5, "nonce"
            )
            text = path.read_text(encoding="utf-8") if path.exists() else None
            others = sorted(p.name for p in Path(temp).iterdir() if p != path)
        return published, error, text, others

    def test_publish_writes_the_candidate_after_the_dispatch_second(self) -> None:
        # anywhere-agents#59: a rename keeps the write's mtime, so the write
        # must follow the wait. The clock stays in the dispatch second until
        # the first sleep, so the order does not depend on host speed.
        events: list[str] = []
        clock = [1_000.5]

        def fake_sleep(_seconds: float) -> None:
            events.append("sleep")
            clock[0] = 1_001.0

        real_write = Path.write_bytes

        def spy_write(target: Path, data: bytes) -> int:
            events.append("write")
            return real_write(target, data)

        body = "Finding text for this round. " * 30
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "Review-Antigravity.md"
            with mock.patch.object(self.module.time, "time", lambda: clock[0]), \
                    mock.patch.object(self.module.time, "sleep", fake_sleep), \
                    mock.patch.object(Path, "write_bytes", spy_write):
                published, error = self.module.publish_review(
                    f"<!-- Round 1 -->\n\n{body}\n", path, 1, 1_000, "nonce"
                )
        self.assertTrue(published, error)
        self.assertEqual(events[:2], ["sleep", "write"])

    def test_publish_refuses_a_review_for_another_round(self) -> None:
        body = "Finding text for the earlier round. " * 30
        published, error, text, others = self._publish(
            f"<!-- Round 1 -->\n\n{body}\n", 2
        )
        self.assertFalse(published)
        self.assertEqual(error, "review answers Round 1, but this dispatch expects Round 2")
        self.assertIsNone(text)
        self.assertEqual(others, [])
        # A review already on disk stays as it was.
        previous = "<!-- Round 1 -->\n\nThe earlier review.\n"
        published, error, text, others = self._publish(
            f"Preface.\n\n<!-- Round 1 -->\n\n{body}\n", 2, existing=previous
        )
        self.assertFalse(published)
        self.assertEqual(text, previous)
        self.assertEqual(others, [])

    def test_publish_cuts_a_preface_before_the_current_round_marker(self) -> None:
        body = "Finding text for this round. " * 30
        published, error, text, _ = self._publish(
            f"Preface that is dropped.\n\n<!-- Round 2 -->\n\n{body}\n", 2
        )
        self.assertTrue(published, error)
        self.assertTrue(text.startswith("<!-- Round 2 -->\n\n"))
        self.assertNotIn("Preface that is dropped", text)
        # The exact marker wins over a quoted marker for another round.
        published, error, text, _ = self._publish(
            f"<!-- Round 2 -->\n\n{body}\n\nThe last round opened with:\n<!-- Round 1 -->\n", 2
        )
        self.assertTrue(published, error)
        self.assertTrue(text.startswith("<!-- Round 2 -->\n\n"))

    def test_publish_adds_a_missing_round_marker(self) -> None:
        body = ("Finding text without a marker. " * 30).strip()
        published, error, text, _ = self._publish(f"{body}\n", 2)
        self.assertTrue(published, error)
        self.assertTrue(text.startswith("<!-- Round 2 -->\n\n" + body))

    def test_round_markers_compare_as_integers(self) -> None:
        other = self.module.other_round_marker
        # Round 1 and round 11 never match by prefix, in either direction.
        self.assertEqual(other("<!-- Round 11 -->\nbody\n", 1), "11")
        self.assertEqual(other("<!-- Round 1 -->\nbody\n", 11), "1")
        self.assertEqual(other("<!-- Round 10 -->\nbody\n", 1), "10")
        body = "Finding text for round eleven. " * 30
        published, error, text, _ = self._publish(f"<!-- Round 1 -->\n\n{body}\n", 11)
        self.assertFalse(published)
        self.assertEqual(error, "review answers Round 1, but this dispatch expects Round 11")
        self.assertIsNone(text)

    def test_a_variant_marker_for_the_same_round_is_not_a_mismatch(self) -> None:
        other = self.module.other_round_marker
        for variant in (
            "<!--Round 2-->",
            "<!--  round   2  -->",
            "  <!-- ROUND 2 -->  ",
            "<!-- Round 02 -->",
        ):
            with self.subTest(variant):
                self.assertIsNone(other(f"{variant}\nbody\n", 2))
        # A marker inside a sentence is not a standalone marker line.
        self.assertIsNone(other("Earlier we saw <!-- Round 1 --> in the log.\n", 2))
        body = "Finding text under a variant marker. " * 30
        published, error, text, _ = self._publish(f"<!--  round 2 -->\n\n{body}\n", 2)
        self.assertTrue(published, error)
        self.assertTrue(text.startswith("<!-- Round 2 -->\n\n"))

    def test_a_variant_current_marker_wins_over_a_quoted_older_marker(self) -> None:
        other = self.module.other_round_marker
        for response in (
            "<!--  ROUND 02  -->\n\nFinding.\n\n<!-- Round 1 -->\n",
            "<!-- round 2 -->\r\nFinding.\r\n<!-- Round 1 -->\r\n",
            "<!-- Round 1 -->\nquoted first\n<!--Round 2-->\nbody\n",
        ):
            with self.subTest(response=response):
                self.assertIsNone(other(response, 2))
        body = "Finding text that quotes an older marker. " * 30
        published, error, text, _ = self._publish(
            f"<!--  ROUND 02  -->\n\n{body}\n\n<!-- Round 1 -->\n", 2
        )
        self.assertTrue(published, error)
        self.assertTrue(text.startswith("<!-- Round 2 -->\n\n"))

    def test_another_round_is_found_through_variant_spelling_and_crlf(self) -> None:
        other = self.module.other_round_marker
        self.assertEqual(other("  <!--round 3-->  \r\nbody\r\n", 2), "3")
        self.assertEqual(other("Preface.\r\n<!-- ROUND 007 -->\r\nbody\r\n", 2), "7")
        self.assertIsNone(other("<!-- Round 3 -->\r\n<!-- Round 2 -->\r\nbody\r\n", 2))

    def test_failure_reason_rejects_a_non_success_status(self) -> None:
        # Antigravity exits 0 when it stops on a quota limit, and that ERROR
        # event still carries the model's opening narration. Publishing it
        # would make the narration the round's review.
        self.assertEqual(self.module.failure_reason(None, None), "")
        self.assertEqual(self.module.failure_reason("SUCCESS", None), "")
        self.assertEqual(self.module.failure_reason("", None), "")
        reason = self.module.failure_reason("ERROR", "Individual quota reached.")
        self.assertIn("ERROR", reason)
        self.assertIn("Individual quota reached.", reason)

    def test_review_structure_reads_the_lines_the_health_check_reads(self) -> None:
        status = "Verification status: VERIFIED"
        verdict = "Commit verdict: PASS"
        whole = f"<!-- Round 6 -->\n\n## Notes\n\n{status}\n\n## New\n\nNone.\n\n{verdict}\n"
        self.assertTrue(self.module.has_review_structure(whole, 6))
        self.assertTrue(self.module.has_review_structure("Compiling first.\n\n" + whole, 6))
        # Bold labels and a heading verdict are both shapes seen in the field.
        bold = whole.replace(status, f"**{status}**").replace(verdict, f"**{verdict}**")
        self.assertTrue(self.module.has_review_structure(bold, 6))
        heading = whole.replace(verdict, "## Commit verdict\n\nBLOCK")
        self.assertTrue(self.module.has_review_structure(heading, 6))
        # As in health-check.py, a Plan label counts and a section line whose
        # prose merely contains "block" after a Verdict label does not.
        plan = whole.replace(verdict, "Plan verdict: PASS")
        self.assertTrue(self.module.has_review_structure(plan, 6))
        prose = whole.replace(verdict, "**Verdict**: Deleting the entire block is the right fix.")
        self.assertFalse(self.module.has_review_structure(prose, 6))
        # A bare label reads the next line only when nothing else follows it.
        alone = whole.replace(verdict, "Verdict:\n\nBLOCK")
        self.assertTrue(self.module.has_review_structure(alone, 6))
        prose_then_value = whole.replace(verdict, "Verdict: explanatory prose\nBLOCK")
        self.assertFalse(self.module.has_review_structure(prose_then_value, 6))
        self.assertFalse(self.module.has_review_structure(whole.replace(verdict, ""), 6))
        self.assertFalse(self.module.has_review_structure(whole.replace(status, ""), 6))
        self.assertFalse(self.module.has_review_structure(whole, 5))
        self.assertFalse(
            self.module.has_review_structure(whole.replace("<!-- Round 6 -->\n", ""), 6)
        )
        # A marker quoted inside a sentence is not the review's first line, and
        # status or verdict lines that come before the marker do not count.
        quoted = f"I will start with <!-- Round 6 --> and end with {verdict}.\n{status}\n"
        self.assertFalse(self.module.has_review_structure(quoted, 6))
        early = f"{status}\n{verdict}\n<!-- Round 6 -->\n\nStill reading.\n"
        self.assertFalse(self.module.has_review_structure(early, 6))
        # Quoted code is masked as health-check.py masks it. A fenced template
        # supplies neither the marker normalize_review would cut at nor the
        # lines after it, and neither does a fenced or inline example under a
        # real marker.
        fence = "`" * 3
        self.assertFalse(
            self.module.has_review_structure(f"Plan:\n\n{fence}markdown\n{whole}{fence}\n", 6)
        )
        example = f"<!-- Round 6 -->\n\nStill reading.\n\n{fence}text\n{status}\n{verdict}\n{fence}\n"
        self.assertFalse(self.module.has_review_structure(example, 6))
        inline = whole.replace(status, f"`{status}`").replace(verdict, f"`{verdict}`")
        self.assertFalse(self.module.has_review_structure(inline, 6))
        inline_value = whole.replace(verdict, "Commit verdict: `PASS`")
        self.assertFalse(self.module.has_review_structure(inline_value, 6))
        # normalize_review cuts at the first marker line, so a quoted marker
        # ahead of a real review would publish from inside the quote.
        quoted_marker = f"{fence}\n<!-- Round 6 -->\n{fence}\n\n{whole}"
        self.assertFalse(self.module.has_review_structure(quoted_marker, 6))
        self.assertTrue(
            self.module.has_review_structure(f"{whole}\n{fence}text\nexample\n{fence}\n", 6)
        )
        # Each closing fence ends its span, so a status line between two
        # fenced blocks stays visible.
        between = whole.replace(
            status, f"{fence}text\nexample\n{fence}\n\n{status}\n\n{fence}text\nexample\n{fence}"
        )
        self.assertTrue(self.module.has_review_structure(between, 6))
        # Backtick runs match whole. A four-backtick inline span that quotes a
        # fence ahead of the status line does not hide it, and a four-backtick
        # fence holding a template with three-backtick fences hides all of it.
        long_fence = "`" * 4
        quoted_fence = whole.replace(
            status,
            f"Rendered the {long_fence} {fence}python {long_fence} fences.\n\n{status}",
        )
        self.assertTrue(
            self.module.has_review_structure(
                f"{quoted_fence}\n{fence}python\nprint(1)\n{fence}\n", 6
            )
        )
        template = f"{fence}markdown\n{whole}{fence}\n"
        self.assertFalse(
            self.module.has_review_structure(
                f"<!-- Round 6 -->\n\nStill reading.\n\n{long_fence}markdown\n"
                f"{template}{long_fence}\n",
                6,
            )
        )

    def test_code_span_bounds_matches_the_health_check_copy(self) -> None:
        # The two scripts must mask the same spans, or recovery accepts a
        # review Check 10 then refuses (or the reverse).
        def extract(path: Path) -> dict[str, str]:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            found: dict[str, str] = {}
            for node in tree.body:
                if isinstance(node, ast.FunctionDef) and node.name == "code_span_bounds":
                    body = node.body
                    if (
                        body
                        and isinstance(body[0], ast.Expr)
                        and isinstance(body[0].value, ast.Constant)
                        and isinstance(body[0].value.value, str)
                    ):
                        node.body = body[1:]
                    found[node.name] = ast.dump(node)
                elif isinstance(node, ast.Assign) and any(
                    isinstance(target, ast.Name) and target.id == "BACKTICK_RUN_RE"
                    for target in node.targets
                ):
                    found["BACKTICK_RUN_RE"] = ast.dump(node)
            return found

        here = extract(DISPATCH)
        self.assertEqual(set(here), {"code_span_bounds", "BACKTICK_RUN_RE"})
        self.assertEqual(here, extract(HEALTH))

    def test_extract_result_keeps_a_status_a_later_event_omits(self) -> None:
        # A trailing event without the field must not erase the verdict, and a
        # bare JSON scalar in the tail must not raise.
        events = [
            {
                "event": "result",
                "result": {
                    "status": "ERROR",
                    "error": "Individual quota reached.",
                    "response": "I will begin by reading the diff.",
                },
            },
            {"event": "result", "result": {"response": "still reading"}},
            42,
        ]
        with tempfile.TemporaryDirectory() as temp:
            tail = Path(temp) / "tail"
            tail.write_text(
                "".join(json.dumps(event) + "\n" for event in events),
                encoding="utf-8",
            )
            status, response, error = self.module.extract_result(tail)
        self.assertEqual(status, "ERROR")
        self.assertEqual(error, "Individual quota reached.")
        self.assertEqual(response, "still reading")

    def test_snapshot_export_raises_the_windows_path_limit(self) -> None:
        # The state-dir prefix is 114 characters, so an index path of 186 puts
        # the target past 260 and the export failed with "Filename too long",
        # which blocked the reviewer. The override is per command, so the
        # user's git config is untouched.
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            state_dir = root / "state"
            state_dir.mkdir()
            results = [
                subprocess.CompletedProcess([], 0, "diff body", ""),
                subprocess.CompletedProcess([], 0, str(root), ""),
                subprocess.CompletedProcess([], 0, "", ""),
            ]
            calls: list[tuple] = []

            def record(cwd, *args):
                calls.append(args)
                return results[len(calls) - 1]

            with mock.patch.object(self.module, "git_output", side_effect=record):
                snapshot, _, _ = self.module.prepare_snapshot(root, state_dir)

        self.assertIsNotNone(snapshot)
        export = calls[-1]
        self.assertEqual(export[:2], ("-c", "core.longpaths=true"))
        self.assertIn("checkout-index", export)
        # The snapshot stays a runnable working copy: the reviewer changes
        # directory into it and runs the repository's own verification, so the
        # export keeps every indexed file rather than only the changed ones.
        self.assertIn("-a", export)

    def test_snapshot_export_failure_never_falls_back_to_original_repo(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            state_dir = root / "state"
            state_dir.mkdir()
            results = [
                subprocess.CompletedProcess([], 0, "diff body", ""),
                subprocess.CompletedProcess([], 0, str(root), ""),
                subprocess.CompletedProcess([], 1, "", "export failed"),
            ]
            with mock.patch.object(
                self.module, "git_output", side_effect=results
            ):
                validation_dir, _, diagnostics = self.module.prepare_snapshot(
                    root, state_dir
                )

            self.assertIsNone(validation_dir)
            self.assertIn("refusing to run Gemini in the original repo", diagnostics)

    def test_relay_carries_supplied_inputs_once_and_keeps_the_snapshot_boundary(self) -> None:
        # A gitignored plan, an untracked evidence note, and an untracked local
        # override are not in the exported index, so the coordinator pastes
        # each into the original request once under a SUPPLIED INPUT heading.
        # The relay must carry every block through exactly once, tell the
        # reviewer to read those copies rather than the original worktree, and
        # keep repository verification inside the snapshot.
        with tempfile.TemporaryDirectory() as tmp:
            worktree = Path(tmp) / "repo"
            worktree.mkdir()
            (worktree / ".gitignore").write_text("PLAN-*.md\n", encoding="utf-8")
            supplied = {
                "PLAN-diet.md": "# PLAN\n\nMove the mechanism text.\n",
                "docs/followups/note.md": "Evidence: 2.6 MB per round.\n",
                "AGENTS.local.md": "Use the py312 interpreter for tests.\n",
            }
            blocks = []
            for rel, body in supplied.items():
                blocks.append(
                    f"--- SUPPLIED INPUT: {rel} ---\n{body}--- END SUPPLIED INPUT: {rel} ---"
                )
            original = "PLAN REVIEW in " + str(worktree) + ". Round 3.\n" + "\n".join(blocks)
            snapshot = Path(tmp) / "state" / "staged-snapshot"
            relay = self.module.build_relay_prompt(
                original, "diff --git a/x b/x\n", 3, "Review-Antigravity.md", snapshot
            )
        for rel, body in supplied.items():
            self.assertEqual(relay.count(f"--- SUPPLIED INPUT: {rel} ---"), 1, rel)
            self.assertEqual(relay.count(body.strip()), 1, rel)
        self.assertEqual(relay.count("--- ORIGINAL REVIEW REQUEST ---"), 1)
        self.assertIn("read those copies and never the original worktree", relay)
        self.assertIn("change directory there before shell commands", relay)
        self.assertIn(str(snapshot), relay)
        # The worktree path appears only inside the request the coordinator
        # wrote, never in a relay line that names a directory to work from.
        preamble = relay.split("--- ORIGINAL REVIEW REQUEST ---", 1)[0]
        self.assertNotIn(str(worktree), preamble)

    def test_copy_stream_writes_each_chunk_before_eof(self) -> None:
        # This dispatcher carries its own copy of the pump, so the 64 KiB
        # blocking read had to be fixed twice and can regress independently.
        # A review's tail is what the operator watches while the round runs.
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        tail_path = Path(temp.name) / "tail"
        read_fd, write_fd = os.pipe()
        # bufsize -1 is what subprocess.Popen hands the dispatcher, so this
        # read end buffers exactly the way process.stdout does.
        source = open(read_fd, "rb")
        self.addCleanup(source.close)
        writer = open(write_fd, "wb", buffering=0)
        line = b'{"event": "init", "model": "gemini-3.8-flash-high"}\n'
        observed = b""
        with tail_path.open("wb") as tail:
            pump = threading.Thread(
                target=self.module.copy_stream, args=(source, tail), daemon=True
            )
            pump.start()
            try:
                writer.write(line)
                deadline = time.monotonic() + 10.0
                while time.monotonic() < deadline:
                    observed = tail_path.read_bytes()
                    if observed == line:
                        break
                    time.sleep(0.02)
            finally:
                # Closing before the join keeps a failed assertion from
                # leaving the pump blocked on a pipe nobody will write to.
                writer.close()
                pump.join(timeout=10.0)
        self.assertEqual(observed, line, "tail did not grow while the pipe stayed open")
        self.assertFalse(pump.is_alive(), "the pump did not return at EOF")

    def test_newest_in_family_version_comparison_major_minor(self) -> None:
        self.assertEqual(
            self.module.newest_in_family(
                "gemini-3.8-flash-high",
                ["gemini-3.9-flash-high", "gemini-3.10-flash-high"],
            ),
            "gemini-3.10-flash-high",
        )
        self.assertEqual(
            self.module.newest_in_family(
                "gemini-3.8-flash-high",
                ["gemini-3.8-flash-high", "gemini-4-flash-high"],
            ),
            "gemini-4-flash-high",
        )

    def test_newest_in_family_name_variants_not_candidates(self) -> None:
        # A tier change stays in the family; a name change (lite, pro) does not.
        self.assertEqual(
            self.module.newest_in_family(
                "gemini-3.8-flash-high",
                [
                    "gemini-3.8-flash-lite-high",
                    "gemini-3.8-pro-high",
                    "gemini-3.1-pro-high",
                ],
            ),
            "gemini-3.8-flash-high",
        )
        self.assertEqual(
            self.module.newest_in_family(
                "gemini-3.8-flash-high",
                ["gemini-3.9-flash-medium", "gemini-3.9-flash-high", "gemini-3.8-flash-high"],
            ),
            "gemini-3.9-flash-high",
        )

    def test_newest_in_family_prefers_tier_over_version(self) -> None:
        self.assertEqual(
            self.module.newest_in_family(
                "gemini-3.8-flash-high",
                ["gemini-3.8-flash-medium", "gemini-3.7-flash-high"],
            ),
            "gemini-3.7-flash-high",
        )
        self.assertEqual(
            self.module.newest_in_family(
                "claude-sonnet-4-6", ["claude-sonnet-5-5", "claude-sonnet-5-5-high"]
            ),
            "claude-sonnet-5-5-high",
        )

    def test_newest_in_family_follows_a_tier_rename(self) -> None:
        # Agy 1.2.16 moved the tier into the Claude slugs and retired
        # claude-sonnet-4-6; the old template still reaches Sonnet 5.5 at high.
        live = [
            "claude-opus-5-5-high",
            "claude-sonnet-5-5-low",
            "claude-sonnet-5-5-medium",
            "claude-sonnet-5-5-high",
        ]
        self.assertEqual(
            self.module.newest_in_family("claude-sonnet-4-6", live),
            "claude-sonnet-5-5-high",
        )
        self.assertEqual(
            self.module.newest_in_family("claude-opus-4-6-thinking", live),
            "claude-opus-5-5-high",
        )

    def test_newest_in_family_no_candidates_returns_template(self) -> None:
        self.assertEqual(
            self.module.newest_in_family("gemini-3.8-flash-high", []),
            "gemini-3.8-flash-high",
        )
        self.assertEqual(
            self.module.newest_in_family(
                "gemini-3.8-flash-high", ["unrelated-model-1", "gpt-4"]
            ),
            "gemini-3.8-flash-high",
        )

    def test_newest_in_family_unparseable_template_unchanged(self) -> None:
        for bad in ("", "custom-template", "gemini", "gemini-flash", "Fetching models..."):
            with self.subTest(bad=bad):
                self.assertEqual(
                    self.module.newest_in_family(bad, ["gemini-3.9-flash-high"]),
                    bad,
                )

    def test_newest_in_family_tie_handling(self) -> None:
        self.assertEqual(
            self.module.newest_in_family(
                "gemini-3.8-flash-high",
                ["gemini-3-8-flash-high", "gemini-3.8-flash-high"],
            ),
            "gemini-3.8-flash-high",
        )
        self.assertEqual(
            self.module.newest_in_family(
                "gemini-1.0-flash-high",
                ["gemini-3-8-flash-high", "gemini-3.8-flash-high"],
            ),
            "gemini-3-8-flash-high",
        )
        self.assertEqual(
            self.module.newest_in_family(
                "gemini-1.0-flash-high",
                ["gemini-3.8-flash-high", "gemini-3-8-flash-high"],
            ),
            "gemini-3.8-flash-high",
        )

    def test_newest_in_family_fetching_token_does_not_match(self) -> None:
        self.assertEqual(
            self.module.newest_in_family(
                "gemini-3.8-flash-high",
                ["Fetching", "available", "models..."],
            ),
            "gemini-3.8-flash-high",
        )


@unittest.skipUnless(GIT, "git is required for dispatcher integration tests")
@unittest.skipUnless(GIT, "git is required")
class StagedDriftRefusalTests(unittest.TestCase):
    """anywhere-agents#57: the reviewer receives an export of the index.

    A path that is staged and then edited again is reviewed as it was at
    `git add`, and the findings come back indistinguishable from findings
    about the current file. The dispatcher refuses that case before it spends
    a round. A path edited but never staged is ordinary and must not block,
    which is the half a coarser check would get wrong.
    """

    def _repo(self) -> Path:
        tmp = tempfile.TemporaryDirectory(prefix="drift-")
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name)
        for args in (
            ("init", "-q"),
            ("config", "user.email", "t@example.invalid"),
            ("config", "user.name", "t"),
        ):
            subprocess.run([GIT, *args], cwd=repo, capture_output=True, check=True)
        return repo

    def _write(self, repo: Path, name: str, body: str) -> None:
        (repo / name).write_text(body, encoding="utf-8")

    def _git(self, repo: Path, *args: str) -> None:
        subprocess.run([GIT, *args], cwd=repo, capture_output=True, check=True)

    def _drifted(self, repo: Path) -> list[str]:
        module = load_dispatch_module()
        drifted, error = module.staged_paths_edited_since(repo)
        self.assertEqual(error, "", "git could not compare index with worktree")
        return drifted

    def test_a_staged_path_edited_again_is_reported(self) -> None:
        repo = self._repo()
        self._write(repo, "a.txt", "one\n")
        self._git(repo, "add", "a.txt")
        self.assertEqual(self._drifted(repo), [])
        self._write(repo, "a.txt", "two\n")
        self.assertEqual(self._drifted(repo), ["a.txt"])

    def test_a_subdirectory_run_sees_drift_inside_and_outside_it(self) -> None:
        # anywhere-agents#71: from sub/, `git ls-files` alone would report
        # `deep.txt` and miss `root.txt`, so neither met the staged set.
        repo = self._repo()
        (repo / "sub").mkdir()
        self._write(repo, "root.txt", "one\n")
        self._write(repo, "sub/deep.txt", "one\n")
        self._git(repo, "add", "root.txt", "sub/deep.txt")
        self._git(repo, "commit", "-q", "-m", "seed")
        self._git(repo, "rm", "-q", "root.txt", "sub/deep.txt")
        (repo / "sub").mkdir(exist_ok=True)  # git rm removed the empty directory
        self._write(repo, "root.txt", "back\n")
        self._write(repo, "sub/deep.txt", "back\n")
        self.assertEqual(self._drifted(repo / "sub"), ["root.txt", "sub/deep.txt"])

    def test_an_unstaged_path_outside_the_staged_set_does_not_count(self) -> None:
        repo = self._repo()
        self._write(repo, "b.txt", "seed\n")
        self._git(repo, "add", "b.txt")
        self._git(repo, "commit", "-q", "-m", "seed")
        self._write(repo, "b.txt", "edited but never staged\n")
        self._write(repo, "a.txt", "one\n")
        self._git(repo, "add", "a.txt")
        self.assertEqual(
            self._drifted(repo), [],
            "an edit outside the staged set is ordinary and must not block",
        )

    def _dispatch(self, repo: Path, extra_env: dict[str, str] | None = None):
        env = dict(os.environ)
        env.pop("IMPLEMENT_REVIEW_ALLOW_STAGED_DRIFT", None)
        # A name that cannot resolve: a run that clears the drift check stops
        # at the binary probe with exit 70 rather than spending an Agy request,
        # so the two outcomes stay distinguishable without a mock backend.
        env["ANTIGRAVITY_BIN"] = "agy-absent-for-this-test"
        env.update(extra_env or {})
        (repo / "prompt.txt").write_text("probe", encoding="utf-8")
        return subprocess.run(
            [
                str(PYTHON), str(DISPATCH),
                "--prompt-file", str(repo / "prompt.txt"),
                "--round", "1",
                "--expected-review-file", "Review-Antigravity.md",
            ],
            cwd=repo, capture_output=True, text=True, env=env,
        )

    def test_drift_refuses_before_the_backend_is_probed(self) -> None:
        repo = self._repo()
        self._write(repo, "a.txt", "one\n")
        self._git(repo, "add", "a.txt")
        self._write(repo, "a.txt", "two\n")
        result = self._dispatch(repo)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("a.txt", result.stderr)
        self.assertIn("anywhere-agents#57", result.stderr)

    def test_a_clean_index_reaches_the_backend_probe(self) -> None:
        repo = self._repo()
        self._write(repo, "a.txt", "one\n")
        self._git(repo, "add", "a.txt")
        result = self._dispatch(repo)
        self.assertEqual(result.returncode, 70, result.stderr)

    def test_the_documented_override_lets_a_drifted_index_through(self) -> None:
        repo = self._repo()
        self._write(repo, "a.txt", "one\n")
        self._git(repo, "add", "a.txt")
        self._write(repo, "a.txt", "two\n")
        result = self._dispatch(repo, {"IMPLEMENT_REVIEW_ALLOW_STAGED_DRIFT": "1"})
        self.assertEqual(result.returncode, 70, result.stderr)

    def test_a_directory_git_cannot_answer_for_is_refused(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="drift-nogit-")
        self.addCleanup(tmp.cleanup)
        repo = Path(tmp.name)
        (repo / "a.txt").write_text("one\n", encoding="utf-8")
        result = self._dispatch(repo)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("cannot compare the index with the working tree", result.stderr)

    def test_a_staged_deletion_that_is_recreated_is_reported(self) -> None:
        """`git diff` reports tracked changes only.

        A staged deletion whose file comes back is untracked against the
        index, so the worktree diff stays silent while the reviewer is handed
        a deletion for a file that exists. The untracked list closes that.
        """
        repo = self._repo()
        self._write(repo, "gone.txt", "here\n")
        self._git(repo, "add", "gone.txt")
        self._git(repo, "commit", "-q", "-m", "seed")
        self._git(repo, "rm", "-q", "gone.txt")
        self.assertEqual(self._drifted(repo), [])
        self._write(repo, "gone.txt", "back\n")
        self.assertEqual(self._drifted(repo), ["gone.txt"])

    def test_a_staged_rename_whose_source_is_recreated_is_reported(self) -> None:
        """Rename detection prints only the destination.

        Without `--no-renames` a staged `git mv a b` reports `b` alone, so the
        recreated `a` is untracked and outside the staged set, and the
        intersection misses it. That is the half the untracked union alone did
        not close.
        """
        repo = self._repo()
        self._write(repo, "old.txt", "content\n")
        self._git(repo, "add", "old.txt")
        self._git(repo, "commit", "-q", "-m", "seed")
        self._git(repo, "mv", "old.txt", "new.txt")
        self.assertEqual(self._drifted(repo), [])
        self._write(repo, "old.txt", "recreated\n")
        self.assertEqual(self._drifted(repo), ["old.txt"])

    def test_every_failed_query_with_no_stderr_still_reports(self) -> None:
        """Each query's failure branch, and its empty-stderr fallback.

        Real git writes a message on every failure these tests can reach, so
        neither branch is exercised by a constructed repository. Both exist so
        that a silent non-zero exit cannot be read as "no drift", which is the
        shape the Round 1 finding was about. Every query is named here
        because a Round 3 review deleted the first two fallback expressions
        and every test still passed; the exact message is asserted so that
        losing one cannot pass as a different one.
        """
        module = load_dispatch_module()
        cases = (
            (("rev-parse", "--show-cdup"),
             "git rev-parse --show-cdup exited 128"),
            (("diff", "--cached", "--name-only", "--no-renames"),
             "git diff --cached --name-only exited 128"),
            (("diff", "--name-only"),
             "git diff --name-only exited 128"),
            (("ls-files", "--others", "--exclude-standard"),
             "git ls-files --others exited 128"),
        )
        real = module.git_output

        for failing, expected in cases:
            with self.subTest(query=" ".join(failing)):
                repo = self._repo()
                self._write(repo, "a.txt", "one\n")
                self._git(repo, "add", "a.txt")

                def fail_one(cwd, *args, _failing=failing):
                    if args == _failing:
                        return subprocess.CompletedProcess(args, 128, "", "")
                    return real(cwd, *args)

                with mock.patch.object(module, "git_output", fail_one):
                    drifted, error = module.staged_paths_edited_since(repo)
                self.assertEqual(drifted, [])
                self.assertEqual(error, expected)

    def test_an_ordinary_untracked_file_is_not_drift(self) -> None:
        repo = self._repo()
        self._write(repo, "a.txt", "one\n")
        self._git(repo, "add", "a.txt")
        self._write(repo, "scratch.txt", "not staged, not tracked\n")
        self.assertEqual(
            self._drifted(repo), [],
            "an untracked path outside the staged set must not block",
        )

    def test_a_failed_worktree_query_refuses_rather_than_skipping(self) -> None:
        """Nothing downstream repeats this comparison.

        `prepare_snapshot` runs `git diff --cached` and `checkout-index`, so a
        working-tree query that fails on its own would otherwise leave the
        snapshot exporting the older bytes with the round unchecked. A clean
        filter that exits non-zero reproduces it without a race.
        """
        repo = self._repo()
        self._write(repo, "a.txt", "staged\n")
        self._git(repo, "add", "a.txt")
        self._write(repo, ".gitattributes", "a.txt filter=broken\n")
        self._git(repo, "config", "filter.broken.clean", "exit 1")
        self._git(repo, "config", "filter.broken.smudge", "cat")
        self._git(repo, "config", "filter.broken.required", "true")
        self._write(repo, "a.txt", "later\n")

        module = load_dispatch_module()
        drifted, error = module.staged_paths_edited_since(repo)
        self.assertEqual(drifted, [])
        self.assertNotEqual(error, "", "a failed query must report an error")

        result = self._dispatch(repo)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("cannot compare the index with the working tree", result.stderr)


class DispatchGeminiIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.module = load_dispatch_module()

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        subprocess.run([GIT, "init", "-q"], cwd=self.repo, check=True)
        (self.repo / "sample.txt").write_text("staged Gemini fixture\n", encoding="utf-8")
        subprocess.run([GIT, "add", "sample.txt"], cwd=self.repo, check=True)
        (self.repo / "prompt.txt").write_text(
            "Review the staged change. Start with <!-- Round 2 -->.",
            encoding="utf-8",
        )
        self.log = self.root / "log"
        self.mock = self._write_mock()
        self.registry = write_registry(self.root)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _write_mock(self) -> Path:
        script = self.root / "mock_agy.py"
        script.write_text(MOCK_AGY, encoding="utf-8")
        if os.name == "nt":
            wrapper = self.root / "agy.cmd"
            wrapper.write_text(
                f'@"{PYTHON}" "{script}" %*\r\n', encoding="utf-8"
            )
            return wrapper
        wrapper = self.root / "agy"
        wrapper.write_text(
            f"#!{PYTHON}\n" + "\n".join(MOCK_AGY.splitlines()[1:]) + "\n",
            encoding="utf-8",
        )
        wrapper.chmod(0o755)
        return wrapper

    def _run(self, extra_env: dict[str, str] | None = None):
        env = os.environ.copy()
        env["ANTIGRAVITY_BIN"] = str(self.mock)
        env["MOCK_AGY_LOG"] = str(self.log)
        env["ANTIGRAVITY_PREFLIGHT_TIMEOUT_SECONDS"] = "10"
        env["AGENT_MODELS_FILE"] = str(self.registry)
        env.pop("MOCK_AGY_ACTUAL_LABEL", None)
        env.pop("MOCK_AGY_NO_LOG", None)
        env.pop("IMPLEMENT_REVIEW_ORCHESTRATOR", None)
        # A per-run override in the caller's shell would replace the registry
        # row or the preflight these cases rely on, so only a test that sets
        # one gets it.
        for name in ("ANTIGRAVITY_DISPATCH_MODEL", "ANTIGRAVITY_DISPATCH_EFFORT", "ANTIGRAVITY_PREFLIGHT"):
            env.pop(name, None)
        # An inherited status would silently rewrite what the status-free
        # cases below are covering, so only a test that asks for one gets it.
        env.pop("MOCK_AGY_STATUS", None)
        env.pop("MOCK_AGY_ERROR", None)
        env.pop("MOCK_AGY_RESPONSE", None)
        env.pop("MOCK_AGY_DELAY_SECONDS", None)
        env.pop("MOCK_AGY_BLOCK_RECORD", None)
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            [
                str(PYTHON),
                str(DISPATCH),
                "--prompt-file",
                "prompt.txt",
                "--round",
                "2",
                "--expected-review-file",
                "Review-Antigravity.md",
            ],
            cwd=self.repo,
            env=env,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
            timeout=30,
        )

    def test_dispatch_grants_unattended_execution_and_publishes_review(self) -> None:
        result = self._run()
        self.assertEqual(
            result.returncode,
            0,
            f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}",
        )
        self.assertRegex(result.stdout, r"^STATE-DIR .+\n$")
        review = self.repo / "Review-Antigravity.md"
        self.assertTrue(review.is_file())
        self.assertEqual(
            review.read_text(encoding="utf-8").splitlines()[0],
            "<!-- Round 2 -->",
        )
        args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("--input-format", args)
        self.assertIn("stream-json", args)
        self.assertIn("--mode", args)
        self.assertEqual(args[args.index("--mode") + 1], "accept-edits")
        self.assertIn("--dangerously-skip-permissions", args)
        self.assertIn("--add-dir", args)
        self.assertIn("gemini-4-argon-high", args)
        prompt = (self.log / "prompt.txt").read_text(encoding="utf-8")
        self.assertIn("staged Gemini fixture", prompt)
        self.assertIn("Run relevant tests, experiments, benchmarks", prompt)
        self.assertIn("disposable staged snapshot", prompt)
        self.assertIn("change directory there before shell commands", prompt)
        snapshot_arg = Path(args[args.index("--add-dir") + 1])
        self.assertEqual(snapshot_arg.name, "staged-snapshot")
        self.assertIn(str(snapshot_arg), prompt)
        self.assertIn("Do not commit, push, publish", prompt)

        state_dir = Path(result.stdout.strip().split(" ", 1)[1])
        self.assertTrue((state_dir / "timestamp").is_file())
        self.assertTrue((state_dir / "pre-mtime").is_file())
        self.assertEqual(
            Path((state_dir / "python-interpreter").read_text(encoding="utf-8").strip()),
            PYTHON,
        )
        self.assertTrue((state_dir / "tail").is_file())
        self.assertTrue((state_dir / "tail.stderr-tmp").is_file())

    def test_the_snapshot_is_removed_once_the_reviewer_has_exited(self) -> None:
        """The snapshot is a whole copy of the index, and one left behind per
        reviewer per round filled the temp volume. The reviewer still ran in
        it, and the records the health check reads stay."""
        result = self._run()
        self.assertEqual(result.returncode, 0, result.stderr)
        state_dir = self._state_dir(result)
        seen = json.loads((self.log / "cwd-files.json").read_text(encoding="utf-8"))
        self.assertEqual(seen, ["sample.txt"])
        self.assertFalse((state_dir / "staged-snapshot").exists())
        for name in ("review-model", "tail", "prompt-relay", "timestamp"):
            self.assertTrue((state_dir / name).is_file(), name)

    def test_a_rejected_review_leaves_no_snapshot(self) -> None:
        result = self._run(
            {
                "MOCK_AGY_STATUS": "ERROR",
                "MOCK_AGY_ERROR": "Quota exceeded for gemini-3.8-flash-high",
                "MOCK_AGY_RESPONSE": "narration",
            }
        )
        self.assertEqual(result.returncode, 70, result.stderr)
        state_dir = self._state_dir(result)
        self.assertFalse((state_dir / "staged-snapshot").exists())
        self.assertTrue((state_dir / "tail").is_file())

    def test_a_failed_export_leaves_no_partial_snapshot(self) -> None:
        (self.repo / "zz-late.txt").write_text("exported after sample.txt\n", encoding="utf-8")
        subprocess.run([GIT, "add", "zz-late.txt"], cwd=self.repo, check=True)
        break_snapshot_export(self.repo, "zz-late.txt")
        result = self._run()
        self.assertEqual(result.returncode, 70, result.stderr)
        self.assertIn("unable to create an isolated staged snapshot", result.stderr)
        state_dir = self._state_dir(result)
        self.assertIn("smudge filter", (state_dir / "git-diff.stderr").read_text(encoding="utf-8"))
        self.assertFalse((state_dir / "staged-snapshot").exists())
        # No review was requested: the reviewer never runs outside a snapshot.
        self.assertFalse((self.log / "prompt.txt").exists())

    @unittest.skipIf(os.name == "nt", "signal 0 is no liveness probe on Windows")
    def test_a_snapshot_left_before_the_reviewer_started_is_removed_at_the_next_dispatch(self) -> None:
        """A dispatcher that is killed never reaches its own removal: on
        2026-12-18 one died during the export and left 3 GB behind. The next
        dispatch removes that snapshot, whichever backend made it, and keeps
        the rest of its state directory. It keeps every snapshot that has a
        dispatcher or a `prompt-relay`, one behind a link, and one under a
        name that does not parse."""
        temp_root = self.root / "tmp"
        planted = plant_snapshots(temp_root)
        result = self._run({"TMPDIR": str(temp_root)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((planted["gone"] / "staged-snapshot").exists())
        self.assertTrue((planted["gone"] / "review-model").is_file())
        for kept in ("running", "guarded", "launched", "linked", "unparsed"):
            self.assertTrue((planted[kept] / "staged-snapshot" / "kept.txt").is_file(), kept)

    @unittest.skipIf(os.name == "nt", "signal 0 is no liveness probe on Windows")
    def test_a_state_directory_another_user_owns_keeps_its_snapshot(self) -> None:
        """A shared temp root holds other users' state directories. The same
        directory goes once the sweep runs as its owner."""
        module = load_dispatch_module()
        with tempfile.TemporaryDirectory() as td:
            planted = plant_snapshots(Path(td))
            with mock.patch.object(tempfile, "tempdir", td):
                with mock.patch.object(os, "geteuid", return_value=os.geteuid() + 1):
                    module.remove_orphan_snapshots()
                self.assertTrue((planted["gone"] / "staged-snapshot" / "kept.txt").is_file())
                module.remove_orphan_snapshots()
                self.assertFalse((planted["gone"] / "staged-snapshot").exists())

    def test_model_override_is_forwarded(self) -> None:
        result = self._run(
            {
                "ANTIGRAVITY_DISPATCH_MODEL": "gemini-3.1-pro-high",
                "MOCK_AGY_MODELS": "gemini-3.1-pro-high",
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("gemini-3.1-pro-high", args)

    def test_unavailable_model_fails_before_review_request(self) -> None:
        result = self._run({"MOCK_AGY_MODELS": "gemini-3.1-pro-high"})
        self.assertEqual(result.returncode, 70)
        self.assertIn("is not available", result.stderr)
        self.assertFalse((self.log / "prompt.txt").exists())

    def test_error_status_rejects_a_narration_that_clears_the_size_floor(self) -> None:
        review = self.repo / "Review-Antigravity.md"
        review.write_text("<!-- Round 1 -->\n\nEarlier round.\n", encoding="utf-8")
        before = review.read_bytes()
        result = self._run(
            {
                "MOCK_AGY_STATUS": "ERROR",
                "MOCK_AGY_ERROR": "Quota exceeded for gemini-3.8-flash-high",
                "MOCK_AGY_RESPONSE": "narration",
            }
        )
        self.assertEqual(
            result.returncode,
            70,
            f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}",
        )
        self.assertIn("Quota exceeded for gemini-3.8-flash-high", result.stderr)
        self.assertIn("review rejected", result.stderr)
        self.assertEqual(review.read_bytes(), before)

        # The rejected response clears the publication floor, so the size check
        # cannot be what stopped it.
        state_dir = Path(result.stdout.strip().split(" ", 1)[1])
        status, response, error = self.module.extract_result(state_dir / "tail")
        self.assertEqual(status, "ERROR")
        self.assertIsNotNone(response)
        self.assertGreaterEqual(
            len(response.encode("utf-8")), self.module.MIN_REVIEW_BYTES
        )
        self.assertEqual(error, "Quota exceeded for gemini-3.8-flash-high")
        self.assertFalse((state_dir / "backend-failure").exists())

    def test_a_review_for_another_round_is_rejected_and_the_previous_review_stays(self) -> None:
        review = self.repo / "Review-Antigravity.md"
        review.write_text("<!-- Round 1 -->\n\nEarlier round.\n", encoding="utf-8")
        before = review.read_bytes()
        result = self._run({"MOCK_AGY_RESPONSE": "other-round"})
        self.assertEqual(
            result.returncode,
            70,
            f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}",
        )
        self.assertIn(
            "review answers Round 1, but this dispatch expects Round 2", result.stderr
        )
        self.assertIn("review rejected", result.stderr)
        self.assertEqual(review.read_bytes(), before)
        review.unlink()
        result = self._run({"MOCK_AGY_RESPONSE": "other-round"})
        self.assertEqual(result.returncode, 70, result.stderr)
        self.assertFalse(review.exists())

    def test_error_status_publishes_a_whole_review_and_records_the_error(self) -> None:
        # Measured on 2026-09-15: four Agy reviews ended this way, each result
        # holding a whole PASS review, and all four were thrown away.
        server_error = (
            "API error (attempt 2): UNAVAILABLE (code 503): "
            "No capacity available for model gemini-3.8-flash-high on the server"
        )
        for shape in ("review", "preamble"):
            with self.subTest(shape):
                review = self.repo / "Review-Antigravity.md"
                review.unlink(missing_ok=True)
                result = self._run(
                    {
                        "MOCK_AGY_STATUS": "ERROR",
                        "MOCK_AGY_ERROR": server_error,
                        "MOCK_AGY_RESPONSE": shape,
                    }
                )
                self.assertEqual(
                    result.returncode,
                    0,
                    f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}",
                )
                published = review.read_text(encoding="utf-8")
                self.assertEqual(published.splitlines()[0], "<!-- Round 2 -->")
                self.assertNotIn("started the build", published)
                self.assertIn("Commit verdict: PASS", published)
                self.assertIn("UNAVAILABLE (code 503)", result.stderr)
                self.assertIn("published", result.stderr)
                state_dir = Path(result.stdout.strip().split(" ", 1)[1])
                self.assertIn(
                    "UNAVAILABLE (code 503)",
                    (state_dir / "backend-failure").read_text(encoding="utf-8"),
                )

    def test_error_status_rejects_a_review_missing_its_verdict_or_marker(self) -> None:
        for shape in ("no-verdict", "no-marker"):
            with self.subTest(shape):
                review = self.repo / "Review-Antigravity.md"
                review.write_text("<!-- Round 1 -->\n\nEarlier round.\n", encoding="utf-8")
                before = review.read_bytes()
                result = self._run(
                    {
                        "MOCK_AGY_STATUS": "ERROR",
                        "MOCK_AGY_ERROR": "API error (attempt 2): UNAVAILABLE (code 503)",
                        "MOCK_AGY_RESPONSE": shape,
                    }
                )
                self.assertEqual(result.returncode, 70, result.stderr)
                self.assertIn("review rejected", result.stderr)
                self.assertEqual(review.read_bytes(), before)

    def test_error_status_rejects_review_lines_found_only_in_quoted_code(self) -> None:
        # Codex reproduced both shapes against the first recovery rule, and each
        # replaced the prior review and passed every health check. A fenced
        # template holds the marker, status and verdict; a real marker can sit
        # above an example that holds the other two.
        for shape in ("quoted-template", "quoted-status"):
            with self.subTest(shape):
                review = self.repo / "Review-Antigravity.md"
                review.write_text("<!-- Round 1 -->\n\nEarlier round.\n", encoding="utf-8")
                before = review.read_bytes()
                result = self._run(
                    {
                        "MOCK_AGY_STATUS": "ERROR",
                        "MOCK_AGY_ERROR": "API error (attempt 2): UNAVAILABLE (code 503)",
                        "MOCK_AGY_RESPONSE": shape,
                    }
                )
                self.assertEqual(result.returncode, 70, result.stderr)
                self.assertIn("review rejected", result.stderr)
                self.assertEqual(review.read_bytes(), before)
                state_dir = Path(result.stdout.strip().split(" ", 1)[1])
                self.assertFalse((state_dir / "backend-failure").exists())
                # Publication alone would have accepted either response: it
                # clears the size floor and starts with the round marker.
                _, response, _ = self.module.extract_result(state_dir / "tail")
                normalized = self.module.normalize_review(response, 2)
                self.assertEqual(normalized.splitlines()[0], "<!-- Round 2 -->")
                self.assertGreaterEqual(
                    len(normalized.encode("utf-8")), self.module.MIN_REVIEW_BYTES
                )

    def test_a_recovered_draft_is_published_and_health_check_warns(self) -> None:
        # Structure outside quoted code does not show the findings are finished:
        # a draft can write its status and verdict before a finding it never
        # completes, or give a verdict that is still conditional. The dispatcher
        # keeps the text, and the backend-failure record it leaves is what makes
        # the health check stop a silent advance. Every other check passes for
        # these drafts, so the warning is asserted directly.
        for shape in ("truncated-draft", "pending-verdict"):
            with self.subTest(shape):
                review = self.repo / "Review-Antigravity.md"
                review.unlink(missing_ok=True)
                result = self._run(
                    {
                        "MOCK_AGY_STATUS": "ERROR",
                        "MOCK_AGY_ERROR": "API error (attempt 2): UNAVAILABLE (code 503)",
                        "MOCK_AGY_RESPONSE": shape,
                    }
                )
                self.assertEqual(
                    result.returncode,
                    0,
                    f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}",
                )
                state_dir = Path(result.stdout.strip().split(" ", 1)[1])
                self.assertTrue((state_dir / "backend-failure").is_file())
                checks = self._health_check(state_dir, review)
                self.assertEqual(checks["check-8"][0], "WARN", checks)
                self.assertIn("breakdown=recovered:1", checks["check-8"][1])
                others = {code: kind for code, (kind, _) in checks.items() if code != "check-8"}
                self.assertEqual(set(others.values()), {"PASS"}, checks)
                # The tail itself is clean, so the warning is the record's.
                (state_dir / "backend-failure").unlink()
                self.assertEqual(self._health_check(state_dir, review)["check-8"][0], "PASS")

    def test_a_recovery_that_cannot_record_the_error_is_not_published(self) -> None:
        # Check 8 warns on the backend-failure record, so a recovered review
        # must never land without it. With the record's path occupied, the
        # prior review has to survive.
        review = self.repo / "Review-Antigravity.md"
        review.write_text("<!-- Round 1 -->\n\nEarlier round.\n", encoding="utf-8")
        before = review.read_bytes()
        result = self._run(
            {
                "MOCK_AGY_STATUS": "ERROR",
                "MOCK_AGY_ERROR": "API error (attempt 2): UNAVAILABLE (code 503)",
                "MOCK_AGY_BLOCK_RECORD": "1",
            }
        )
        self.assertNotEqual(result.returncode, 0, result.stderr)
        self.assertEqual(review.read_bytes(), before)
        state_dir = Path(result.stdout.strip().split(" ", 1)[1])
        self.assertTrue((state_dir / "backend-failure").is_dir())

    def _health_check(self, state_dir: Path, review: Path) -> dict[str, tuple[str, str]]:
        result = subprocess.run(
            [
                str(PYTHON),
                str(HEALTH),
                "--state-dir",
                str(state_dir),
                "--review-file",
                str(review),
                "--round",
                "2",
            ],
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
            timeout=30,
        )
        checks: dict[str, tuple[str, str]] = {}
        for line in result.stdout.splitlines():
            parts = line.split(maxsplit=2)
            if len(parts) >= 2:
                checks[parts[1]] = (parts[0], parts[2] if len(parts) > 2 else "")
        self.assertIn("check-8", checks, f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}")
        return checks

    def test_success_status_still_publishes_the_review(self) -> None:
        result = self._run({"MOCK_AGY_STATUS": "SUCCESS"})
        self.assertEqual(
            result.returncode,
            0,
            f"STDOUT:\n{result.stdout}\nSTDERR:\n{result.stderr}",
        )
        review = self.repo / "Review-Antigravity.md"
        self.assertEqual(
            review.read_text(encoding="utf-8").splitlines()[0],
            "<!-- Round 2 -->",
        )

    def test_model_floats_to_newest_in_family_when_no_env_model(self) -> None:
        listing = (
            "gemini-4-argon-high\n"
            "gemini-4.1-argon-high\n"
            "gemini-4.1-argon-medium\n"
            "gemini-3.8-flash-high\n"
        )
        result = self._run({"MOCK_AGY_MODELS": listing})
        self.assertEqual(result.returncode, 0, result.stderr)
        args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("gemini-4.1-argon-high", args)
        self.assertNotIn("gemini-4-argon-high", args)
        self.assertIn(
            "dispatch-gemini: MODEL-RESOLVE from=gemini-4-argon-high "
            "to=gemini-4.1-argon-high reason=newest-in-family",
            result.stderr,
        )

    def test_default_falls_back_to_flash_when_argon_is_unlisted(self) -> None:
        # An account that lists no Argon model would otherwise fail every round.
        result = self._run({"MOCK_AGY_MODELS": "gemini-3.8-flash-high\ngemini-3.9-flash-high"})
        self.assertEqual(result.returncode, 0, result.stderr)
        args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("gemini-3.9-flash-high", args)
        self.assertNotIn("gemini-4-argon-high", args)
        self.assertEqual(args[args.index("--effort") + 1], "high")
        self.assertIn(
            "dispatch-gemini: MODEL-FALLBACK from=gemini-4-argon-high "
            "to=gemini-3.9-flash-high reason=template-unlisted",
            result.stderr,
        )

    def test_named_model_that_is_unlisted_does_not_fall_back(self) -> None:
        result = self._run(
            {
                "ANTIGRAVITY_DISPATCH_MODEL": "gemini-4-argon-high",
                "MOCK_AGY_MODELS": "gemini-3.8-flash-high",
            }
        )
        self.assertEqual(result.returncode, 70)
        self.assertNotIn("MODEL-FALLBACK", result.stderr)
        self.assertFalse((self.log / "prompt.txt").exists())

    def test_effort_follows_a_resolved_tier_other_than_high(self) -> None:
        # The strict mock rejects a conflicting --effort, as Agy 1.2.16 does.
        for listing, tier in (
            ("gemini-4-argon-medium\ngemini-4-argon-low", "medium"),
            ("gemini-4-argon-xhigh", "xhigh"),
        ):
            with self.subTest(tier=tier):
                result = self._run({"MOCK_AGY_MODELS": listing})
                self.assertEqual(result.returncode, 0, result.stderr)
                args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
                self.assertIn(f"gemini-4-argon-{tier}", args)
                self.assertEqual(args[args.index("--effort") + 1], tier)

    def test_blank_named_model_is_still_refused(self) -> None:
        # A blank override is a mistake to report, not a request for the
        # floating default.
        result = self._run(
            {"ANTIGRAVITY_DISPATCH_MODEL": "   ", "MOCK_AGY_MODELS": "gemini-3.9-flash-high"}
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must be non-empty", result.stderr)

    def test_named_model_override_never_floats(self) -> None:
        listing = (
            "gemini-3.8-flash-high\n"
            "gemini-3.9-flash-high\n"
            "gemini-3.9-flash-medium\n"
            "gemini-3.1-pro-high\n"
        )
        result = self._run(
            {
                "ANTIGRAVITY_DISPATCH_MODEL": "gemini-3.8-flash-high",
                "MOCK_AGY_MODELS": listing,
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("gemini-3.8-flash-high", args)
        self.assertNotIn("gemini-3.9-flash-high", args)
        self.assertNotIn("MODEL-RESOLVE", result.stderr)

    def test_listing_with_only_template_does_not_emit_model_resolve(self) -> None:
        result = self._run({"MOCK_AGY_MODELS": "gemini-4-argon-high"})
        self.assertEqual(result.returncode, 0, result.stderr)
        args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("gemini-4-argon-high", args)
        self.assertNotIn("MODEL-RESOLVE", result.stderr)
        self.assertNotIn("MODEL-FALLBACK", result.stderr)

    def test_preflight_off_uses_constant(self) -> None:
        result = self._run(
            {
                "ANTIGRAVITY_PREFLIGHT": "off",
                "MOCK_AGY_MODELS": "gemini-4.1-argon-high",
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("gemini-4-argon-high", args)
        self.assertNotIn("gemini-4.1-argon-high", args)
        self.assertNotIn("MODEL-RESOLVE", result.stderr)

    def _state_dir(self, result) -> Path:
        return Path(result.stdout.strip().split(" ", 1)[1])

    def _record(self, result) -> list[str]:
        return (self._state_dir(result) / "review-model").read_text(encoding="utf-8").splitlines()

    def test_the_registry_row_reaches_the_command_line(self) -> None:
        """A different registry gives a different command: the stem floats to
        the newest listed version, and the registry's effort is passed."""
        changed = write_registry(
            self.root, stem="fixture-9-alpha", effort="medium",
            fallback="fixture-8-beta", name="changed.json",
        )
        result = self._run({
            "AGENT_MODELS_FILE": str(changed),
            "MOCK_AGY_MODELS": "fixture-9-alpha-medium\nfixture-9.1-alpha-medium\n",
        })
        self.assertEqual(result.returncode, 0, result.stderr)
        args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertEqual(args[args.index("--model") + 1], "fixture-9.1-alpha-medium")
        self.assertEqual(args[args.index("--effort") + 1], "medium")
        self.assertEqual(
            self._record(result)[0],
            "model=fixture-9.1-alpha-medium source=registry effort=medium effort_source=registry",
        )

    def test_the_registry_fallback_stem_covers_an_unlisted_family(self) -> None:
        changed = write_registry(
            self.root, stem="fixture-9-alpha", fallback="fixture-8-beta", name="changed.json",
        )
        result = self._run({
            "AGENT_MODELS_FILE": str(changed),
            "MOCK_AGY_MODELS": "fixture-8-beta-high\nfixture-8.1-beta-high\n",
        })
        self.assertEqual(result.returncode, 0, result.stderr)
        args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertEqual(args[args.index("--model") + 1], "fixture-8.1-beta-high")
        self.assertIn("MODEL-FALLBACK from=fixture-9-alpha-high", result.stderr)

    def test_a_registry_without_a_fallback_fails_when_the_family_is_unlisted(self) -> None:
        bare = write_registry(self.root, stem="fixture-9-alpha", fallback=None, name="bare.json")
        result = self._run({
            "AGENT_MODELS_FILE": str(bare),
            "MOCK_AGY_MODELS": "fixture-8-beta-high\n",
        })
        self.assertEqual(result.returncode, 70)
        self.assertIn("is not available", result.stderr)
        self.assertNotIn("MODEL-FALLBACK", result.stderr)
        self.assertFalse((self.log / "prompt.txt").exists())

    def test_the_run_is_logged_and_read_back_into_the_record(self) -> None:
        """`--log-file` names a file in the state directory, and the model
        label Agy writes there lands in the record next to the request. The
        earlier pre-auth line in the log is not the effective model."""
        result = self._run()
        self.assertEqual(result.returncode, 0, result.stderr)
        args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        state_dir = self._state_dir(result)
        self.assertEqual(Path(args[args.index("--log-file") + 1]), state_dir / "agy.log")
        self.assertEqual(
            self._record(result),
            [f"model={FIXTURE_SLUG} source=registry effort={FIXTURE_EFFORT} effort_source=registry",
             f"actual={FIXTURE_SLUG} {FIXTURE_EFFORT} status=ok"],
        )
        self.assertNotIn("MODEL-MISMATCH", result.stderr)
        self.assertNotIn("MODEL-UNVERIFIED", result.stderr)

    def test_a_floated_version_still_reads_back_as_the_same_family(self) -> None:
        listing = f"{FIXTURE_SLUG}\ngemini-4.1-argon-high\n{FIXTURE_FALLBACK_SLUG}\n"
        result = self._run({"MOCK_AGY_MODELS": listing})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self._record(result)[1], "actual=gemini-4.1-argon-high high status=ok"
        )

    def test_a_run_on_another_model_or_tier_is_flagged(self) -> None:
        """Configured is not effective: when Agy's log names another model or
        tier, the record and stderr say so and the review still publishes."""
        for label in ("Gemini 3.8 Flash (High)", "Gemini 4 Argon (Low)"):
            with self.subTest(label=label):
                result = self._run({"MOCK_AGY_ACTUAL_LABEL": label})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("MODEL-MISMATCH", result.stderr)
                self.assertIn("status=mismatch", self._record(result)[1])

    def test_a_run_that_cannot_be_read_back_is_unverified(self) -> None:
        result = self._run({"MOCK_AGY_NO_LOG": "1"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self._record(result)[1], "actual=unknown status=unknown")
        self.assertIn("MODEL-UNVERIFIED", result.stderr)

    def test_a_named_model_is_recorded_with_its_source(self) -> None:
        result = self._run({
            "ANTIGRAVITY_DISPATCH_MODEL": "gemini-3.1-pro-high",
            "ANTIGRAVITY_DISPATCH_EFFORT": "high",
            "MOCK_AGY_MODELS": "gemini-3.1-pro-high",
        })
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            self._record(result),
            ["model=gemini-3.1-pro-high source=env effort=high effort_source=env",
             "actual=gemini-3.1-pro-high high status=ok"],
        )

    def test_a_registry_that_does_not_answer_stops_the_dispatch(self) -> None:
        """No literal to fall back on: the dispatcher names the registry and
        refuses before it creates any state or calls the CLI."""
        result = self._run({"AGENT_MODELS_FILE": str(self.root / "no-such-registry.json")})
        self.assertEqual(result.returncode, 70, result.stderr)
        self.assertIn("registry", result.stderr)
        self.assertIn("agent-models", result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertFalse((self.log / "args.json").exists())
        self.assertFalse((self.repo / "Review-Antigravity.md").exists())

    def test_two_overrides_need_no_registry(self) -> None:
        result = self._run({
            "AGENT_MODELS_FILE": str(self.root / "no-such-registry.json"),
            "ANTIGRAVITY_DISPATCH_MODEL": "gemini-3.1-pro-high",
            "ANTIGRAVITY_DISPATCH_EFFORT": "high",
            "MOCK_AGY_MODELS": "gemini-3.1-pro-high",
        })
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_print_model_stops_without_a_registry_answer(self) -> None:
        result = self._print_model({"AGENT_MODELS_FILE": str(self.root / "no-such-registry.json")})
        self.assertEqual(result.returncode, 70, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertIn("registry", result.stderr)

    def test_print_model_follows_the_registry(self) -> None:
        changed = write_registry(
            self.root, stem="fixture-9-alpha", effort="medium", name="changed.json",
        )
        result = self._print_model({
            "AGENT_MODELS_FILE": str(changed),
            "MOCK_AGY_MODELS": "fixture-9-alpha-medium\nfixture-9.1-alpha-medium\n",
        })
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "fixture-9.1-alpha-medium medium\n")

    def _print_model(self, extra_env: dict[str, str] | None = None):
        # Run outside the repository: printing the model needs no staged diff.
        env = os.environ.copy()
        env["ANTIGRAVITY_BIN"] = str(self.mock)
        env["MOCK_AGY_LOG"] = str(self.log)
        env["ANTIGRAVITY_PREFLIGHT_TIMEOUT_SECONDS"] = "10"
        env["AGENT_MODELS_FILE"] = str(self.registry)
        for name in ("ANTIGRAVITY_DISPATCH_MODEL", "ANTIGRAVITY_DISPATCH_EFFORT", "ANTIGRAVITY_PREFLIGHT"):
            env.pop(name, None)
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            [str(PYTHON), str(DISPATCH), "--print-model"],
            cwd=self.root,
            env=env,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
            timeout=30,
        )

    def test_print_model_reports_the_floated_default_without_a_review(self) -> None:
        listing = "gemini-4-argon-high\ngemini-4.1-argon-high\ngemini-3.8-flash-high\n"
        result = self._print_model({"MOCK_AGY_MODELS": listing})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "gemini-4.1-argon-high high\n")
        self.assertIn("MODEL-RESOLVE", result.stderr)
        self.assertFalse((self.log / "prompt.txt").exists())

    def test_print_model_reports_the_flash_fallback(self) -> None:
        result = self._print_model({"MOCK_AGY_MODELS": "gemini-3.8-flash-high\ngemini-3.9-flash-high"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "gemini-3.9-flash-high high\n")
        self.assertIn("MODEL-FALLBACK", result.stderr)

    def _reviewer_override(self) -> Path:
        # A reviewer row on a family fewer accounts list, whose own fallback is
        # the family row's model at that row's tier.
        return write_registry(
            self.root, stem="fixture-8-beta", fallback="fixture-7-gamma", name="override.json",
            reviewer={
                "model": "fixture-9-alpha", "effort": "medium",
                "fallback_model": "fixture-8-beta", "fallback_effort": "high",
            },
        )

    def test_print_model_takes_the_role_fallback_at_its_own_effort(self) -> None:
        result = self._print_model({
            "AGENT_MODELS_FILE": str(self._reviewer_override()),
            "MOCK_AGY_MODELS": "fixture-8-beta-medium\nfixture-8-beta-high\nfixture-7-gamma-high",
        })
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "fixture-8-beta-high high\n")
        self.assertIn("MODEL-FALLBACK from=fixture-9-alpha-medium to=fixture-8-beta-high", result.stderr)

    def test_print_model_ends_on_the_family_fallback(self) -> None:
        result = self._print_model({
            "AGENT_MODELS_FILE": str(self._reviewer_override()),
            "MOCK_AGY_MODELS": "fixture-7-gamma-high",
        })
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "fixture-7-gamma-high high\n")
        self.assertIn("MODEL-FALLBACK from=fixture-9-alpha-medium to=fixture-7-gamma-high", result.stderr)

    def test_print_model_runs_the_role_model_when_the_account_lists_it(self) -> None:
        result = self._print_model({
            "AGENT_MODELS_FILE": str(self._reviewer_override()),
            "MOCK_AGY_MODELS": "fixture-9-alpha-medium\nfixture-8-beta-high",
        })
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "fixture-9-alpha-medium medium\n")
        self.assertNotIn("MODEL-FALLBACK", result.stderr)

    def test_print_model_effort_follows_the_resolved_tier(self) -> None:
        result = self._print_model({"MOCK_AGY_MODELS": "gemini-4-argon-medium"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "gemini-4-argon-medium medium\n")

    def test_print_model_runs_a_named_model_verbatim(self) -> None:
        result = self._print_model(
            {
                "ANTIGRAVITY_DISPATCH_MODEL": "gemini-3.8-flash-high",
                "MOCK_AGY_MODELS": "gemini-3.8-flash-high\ngemini-3.9-flash-high",
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "gemini-3.8-flash-high high\n")

    def test_print_model_fails_as_a_review_would_on_an_unlisted_model(self) -> None:
        result = self._print_model(
            {
                "ANTIGRAVITY_DISPATCH_MODEL": "gemini-4-argon-high",
                "MOCK_AGY_MODELS": "gemini-3.8-flash-high",
            }
        )
        self.assertEqual(result.returncode, 70)
        self.assertEqual(result.stdout, "")
        self.assertIn("is not available", result.stderr)

    def test_print_model_fails_as_a_review_would_without_a_binary(self) -> None:
        result = self._print_model({"ANTIGRAVITY_BIN": str(self.root / "missing" / "agy")})
        self.assertEqual(result.returncode, 70)
        self.assertEqual(result.stdout, "")
        self.assertIn("no runnable Antigravity CLI found", result.stderr)

    def test_print_model_with_preflight_off_reports_the_template(self) -> None:
        result = self._print_model(
            {"ANTIGRAVITY_PREFLIGHT": "off", "MOCK_AGY_MODELS": "gemini-4.1-argon-high"}
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "gemini-4-argon-high high\n")
        self.assertFalse((self.log / "args.json").exists())

    def test_review_flags_stay_required_without_print_model(self) -> None:
        result = subprocess.run(
            [str(PYTHON), str(DISPATCH), "--round", "2"],
            cwd=self.repo,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
            timeout=30,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("--prompt-file, --expected-review-file", result.stderr)

    def test_self_review_guard_refuses_gemini_orchestrator(self) -> None:
        result = self._run({"IMPLEMENT_REVIEW_ORCHESTRATOR": "gemini"})
        self.assertEqual(result.returncode, 2)
        self.assertIn("self-review", result.stderr)
        self.assertFalse((self.log / "args.json").exists())

    def test_self_review_guard_refuses_agy_orchestrator(self) -> None:
        result = self._run({"IMPLEMENT_REVIEW_ORCHESTRATOR": "agy"})
        self.assertEqual(result.returncode, 2)
        self.assertIn("self-review", result.stderr)
        self.assertFalse((self.log / "args.json").exists())


if __name__ == "__main__":
    unittest.main()
