"""Contract tests for prun's Antigravity task dispatcher."""
from __future__ import annotations

import ast
import atexit
import contextlib
import datetime
import importlib.util
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import threading
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
DISPATCH = ROOT / "skills" / "prun" / "scripts" / "dispatch-task-agy.py"
PYTHON = Path(sys.executable).resolve()


def registry_data(
    worker_model: str = "gemini-3.8-flash",
    worker_effort: str = "high",
    second_model: str | None = "claude-sonnet-5-5",
    codex_effort: str = "high",
) -> dict:
    """A registry in the shape user/agent-models.json has.

    The dispatcher takes its defaults from the prun-worker row, so these tests
    point it at their own registry and never depend on the live values.
    """
    worker = {"model": worker_model, "effort": worker_effort}
    if second_model:
        worker["second_model"] = second_model
    return {
        "schema": 1,
        "families": {
            "claude": {"model": "fable", "effort": "high"},
            "codex": {"model": "gpt-6-astra", "effort": "medium"},
            "agy": {"model": "gemini-4-argon", "effort": "high"},
        },
        "roles": {
            "prun-worker": {"agy": worker, "codex": {"effort": codex_effort}},
        },
    }


def write_registry(directory: Path, name: str = "agent-models.json", **kwargs) -> Path:
    path = directory / name
    path.write_text(json.dumps(registry_data(**kwargs)), encoding="utf-8")
    return path


_REGISTRY_DIR = Path(tempfile.mkdtemp(prefix="prun-registry-"))
atexit.register(shutil.rmtree, _REGISTRY_DIR, ignore_errors=True)
# The registry every case uses unless it asks for another one. Its values are
# the ones the model-name fixtures below are written around.
REGISTRY = write_registry(_REGISTRY_DIR)


def load_dispatch_module(registry: Path = REGISTRY):
    # The dispatcher reads its defaults when it is imported, so the registry is
    # named for the length of the import and the variable is restored after.
    previous = os.environ.get("AGENT_MODELS_FILE")
    os.environ["AGENT_MODELS_FILE"] = str(registry)
    try:
        spec = importlib.util.spec_from_file_location("dispatch_task_agy", DISPATCH)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        if previous is None:
            os.environ.pop("AGENT_MODELS_FILE", None)
        else:
            os.environ["AGENT_MODELS_FILE"] = previous
    return module


WORKER_RESULT_TEXT = (
    "# unit_a result\nConclusion: worker-written\nFiles: none\n"
    "Open items: none\nVerification: mock\n\n| row | value |\n|---|---|\n| a | 1 |\n"
)

MOCK_AGY = r'''#!/usr/bin/env python3
import json
import os
import subprocess
import sys
import time
from pathlib import Path

log = Path(os.environ["MOCK_AGY_LOG"])
log.mkdir(parents=True, exist_ok=True)
if sys.argv[1:] == ["--version"]:
    print("Antigravity CLI 1.2.0")
    raise SystemExit(0)
if sys.argv[1:] == ["models"]:
    print(os.environ.get("MOCK_AGY_MODELS", "gemini-3.8-flash-high"))
    raise SystemExit(0)

(log / "args.json").write_text(json.dumps(sys.argv[1:]), encoding="utf-8")
(log / "worker").write_text(os.environ.get("PRUN_WORKER", ""), encoding="utf-8")
(log / "pid.txt").write_text(str(os.getpid()), encoding="utf-8")
if os.environ.get("MOCK_AGY_SPAWN_CHILD") == "1":
    child = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    (log / "child.pid").write_text(str(child.pid), encoding="utf-8")


def display_label(slug, default_tier=None):
    """'claude-sonnet-5-5-high' -> 'Claude Sonnet 5.5 (High)', as `agy models` shows it."""
    parts = slug.split("-")
    tier = parts.pop() if parts and parts[-1] in (
        "low", "medium", "high", "xhigh", "max", "thinking"
    ) else default_tier
    words = []
    for part in parts:
        if part.isdigit() and words and words[-1].replace(".", "").isdigit():
            words[-1] += "." + part
        elif part[:1].isdigit():
            words.append(part)
        else:
            words.append(part.capitalize())
    label = " ".join(words)
    return f"{label} ({tier.capitalize()})" if tier else label


# Agy names the model it really used in the file --log-file points at.
if "--log-file" in sys.argv:
    argv = sys.argv[1:]
    slug = argv[argv.index("--model") + 1] if "--model" in argv else "unnamed"
    effort_arg = argv[argv.index("--effort") + 1] if "--effort" in argv else None
    lines = [
        f"I1110 09:00:00.000000 1 model.go:1] Model ID {slug} not in local config, defaulting to CCPA"
    ]
    if os.environ.get("MOCK_AGY_NO_LABEL") != "1":
        label = os.environ.get("MOCK_AGY_LABEL") or display_label(slug, effort_arg)
        lines.append(
            "I1110 09:00:01.000000 1 backend.go:1] "
            f'Propagating selected model override to backend: label="{label}"'
        )
    Path(argv[argv.index("--log-file") + 1]).write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )
# Agy 1.2.16 rejects an --effort that conflicts with the tier in the slug.
argv = sys.argv[1:]
if "--model" in argv and "--effort" in argv:
    slug = argv[argv.index("--model") + 1]
    effort = argv[argv.index("--effort") + 1]
    tier = slug.rsplit("-", 1)[-1]
    if tier in ("low", "medium", "high", "xhigh") and tier != effort:
        print(f"error: --model {slug} conflicts with --effort={effort}", file=sys.stderr)
        raise SystemExit(2)
(log / "cwd.txt").write_text(os.getcwd(), encoding="utf-8")
if os.environ.get("MOCK_AGY_STALL") == "before_stdin":
    time.sleep(60)
event = json.loads(sys.stdin.readline())
(log / "prompt.txt").write_text(event["message"]["content"], encoding="utf-8")
init_event = {"event": "init", "model": "gemini-3.8-flash-high"}
if os.environ.get("MOCK_AGY_NO_INIT_CONVERSATION_ID") != "1":
    init_event["conversation_id"] = os.environ.get(
        "MOCK_AGY_CONVERSATION_ID", "conv-fixed-0001"
    )
print(json.dumps(init_event), flush=True)
worker_result = os.environ.get("MOCK_AGY_WRITE_RESULT")
if worker_result:
    Path(worker_result).write_text(
        os.environ["MOCK_AGY_WORKER_TEXT"], encoding="utf-8"
    )
if os.environ.get("MOCK_AGY_STALL") == "after_init":
    time.sleep(60)
stream_seconds = float(os.environ.get("MOCK_AGY_STREAM_SECONDS", "0"))
if stream_seconds > 0:
    deadline = time.monotonic() + stream_seconds
    while time.monotonic() < deadline:
        print(json.dumps({"event": "step_update", "step": "working"}), flush=True)
        time.sleep(0.2)
if os.environ.get("MOCK_AGY_SIGNAL_PARENT"):
    os.kill(os.getppid(), int(os.environ["MOCK_AGY_SIGNAL_PARENT"]))
if os.environ.get("MOCK_AGY_NO_RESULT") != "1":
    response = os.environ.get(
        "MOCK_AGY_RESPONSE",
        "# unit_a result\nConclusion: complete\nFiles: none\nOpen items: none\nVerification: mock\n",
    )
    payload = {"response": response}
    # Older Agy builds omit status, so the fixture carries the field only when
    # a test asks for it.
    for key in ("status", "error"):
        value = os.environ.get("MOCK_AGY_" + key.upper())
        if value:
            payload[key] = value
    print(json.dumps({"event": "result", "result": payload}))
    if os.environ.get("MOCK_AGY_TRAILING_RESULT_WITHOUT_STATUS") == "1":
        print(json.dumps({"event": "result", "result": {"response": response}}))
raise SystemExit(int(os.environ.get("MOCK_AGY_EXIT", "0")))
'''


class DispatchTaskAgyUnitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.module = load_dispatch_module()

    def test_script_exists(self) -> None:
        self.assertTrue(DISPATCH.is_file())

    def test_defaults_come_from_the_registry(self) -> None:
        # The fixture registry names the worker stem and effort, and the
        # dispatcher turns them into the Agy slug. No literal in the script
        # may answer for a row the registry carries.
        self.assertEqual(self.module.REGISTRY_ERROR, "")
        self.assertEqual(self.module.DEFAULT_MODEL, "gemini-3.8-flash-high")
        self.assertEqual(self.module.DEFAULT_EFFORT, "high")
        self.assertEqual(self.module.SECOND_MODEL, "claude-sonnet-5-5-high")

    def test_another_registry_changes_every_default(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        other = write_registry(
            Path(temp.name),
            worker_model="gemini-9.9-spark",
            worker_effort="low",
            second_model="claude-sonnet-9-9",
        )
        module = load_dispatch_module(other)
        self.assertEqual(module.DEFAULT_MODEL, "gemini-9.9-spark-low")
        self.assertEqual(module.DEFAULT_EFFORT, "low")
        self.assertEqual(module.SECOND_MODEL, "claude-sonnet-9-9-low")

    def test_a_registry_without_a_second_model_leaves_the_second_group_out(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        module = load_dispatch_module(write_registry(Path(temp.name), second_model=None))
        self.assertEqual(module.SECOND_MODEL, "")
        states = {
            "gemini": module.PoolState(0.1, "", frozenset({"5h", "weekly"})),
            "second": module.PoolState(1.0, "", frozenset({"5h", "weekly"})),
        }
        # The unit would move to a better meter if there were a model to move to.
        self.assertEqual(
            module.balance_pool(module.DEFAULT_MODEL, states), (module.DEFAULT_MODEL, "")
        )

    @patch.dict(os.environ, PRUN_WORKER="")
    def test_an_unreadable_registry_is_reported_and_not_replaced_by_a_literal(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        missing = Path(temp.name) / "no-such-registry.json"
        broken = Path(temp.name) / "broken.json"
        broken.write_text("{not json", encoding="utf-8")
        for path in (missing, broken):
            with self.subTest(path=path.name):
                module = load_dispatch_module(path)
                self.assertIn(str(path), module.REGISTRY_ERROR)
                self.assertIn("registry", module.REGISTRY_ERROR)
                self.assertEqual(module.DEFAULT_MODEL, "")
                self.assertEqual(module.DEFAULT_EFFORT, "")
                with contextlib.redirect_stderr(io.StringIO()) as captured:
                    code = module.main([
                        "--prompt-file", "p", "--result-file", "r", "--unit-id", "u",
                    ])
                self.assertEqual(code, 2)
                self.assertIn(str(path), captured.getvalue())

    def test_unit_id_is_narrow(self) -> None:
        self.assertIsNotNone(self.module.UNIT_RE.fullmatch("paper_review-12"))
        self.assertIsNone(self.module.UNIT_RE.fullmatch("../escape"))

    def test_model_pool_keys_on_the_name_agy_uses(self) -> None:
        self.assertEqual(self.module.model_pool("gemini-3.8-flash-high"), "gemini")
        self.assertEqual(self.module.model_pool("claude-opus-4-6-thinking"), "second")
        self.assertEqual(self.module.model_pool("gpt-oss-120b-medium"), "second")
        # An unknown name is not gated: Agy names its models, and refusing one
        # for belonging to no known group would block a model that works.
        self.assertIsNone(self.module.model_pool("some-future-model"))

    def test_newest_in_family(self) -> None:
        newest = self.module.newest_in_family
        # 3.10 beats 3.9
        self.assertEqual(
            newest(
                "gemini-3.9-flash-high",
                ["gemini-3.9-flash-high", "gemini-3.10-flash-high"],
            ),
            "gemini-3.10-flash-high",
        )
        # 4 beats 3.8
        self.assertEqual(
            newest(
                "gemini-3.8-flash-high",
                ["gemini-3.8-flash-high", "gemini-4-flash-high"],
            ),
            "gemini-4-flash-high",
        )
        # Components: 3.8.1 beats 3.8
        self.assertEqual(
            newest(
                "gemini-3.8-flash-high",
                ["gemini-3.8-flash-high", "gemini-3.8.1-flash-high"],
            ),
            "gemini-3.8.1-flash-high",
        )
        # A tier change stays in the family; a name change (lite, pro) does not.
        self.assertEqual(
            newest(
                "gemini-3.8-flash-high",
                ["gemini-3.8-flash-lite-high", "gemini-3.1-pro-high"],
            ),
            "gemini-3.8-flash-high",
        )
        self.assertEqual(
            newest(
                "gemini-3.8-flash-high",
                ["gemini-3.8-flash-medium", "gemini-3.8-flash-high", "gemini-3.8-flash-low"],
            ),
            "gemini-3.8-flash-high",
        )
        # Agy 1.2.16 moved the tier into the Claude slugs and retired
        # claude-sonnet-4-6; the old template still reaches Sonnet 5.5 at high.
        live = [
            "claude-opus-5-5-high",
            "claude-sonnet-5-5-low",
            "claude-sonnet-5-5-medium",
            "claude-sonnet-5-5-high",
            "gpt-oss-120b-medium",
        ]
        self.assertEqual(newest("claude-sonnet-4-6", live), "claude-sonnet-5-5-high")
        self.assertEqual(
            newest(
                "claude-sonnet-5-5-high",
                live + ["claude-sonnet-5-6-medium", "claude-sonnet-5-6-high"],
            ),
            "claude-sonnet-5-6-high",
        )
        # A tier outranks a version, so the dispatcher's high effort stays valid.
        self.assertEqual(
            newest("gemini-3.8-flash-high", ["gemini-3.8-flash-medium", "gemini-3.7-flash-high"]),
            "gemini-3.7-flash-high",
        )
        # An untiered template prefers high over another untiered slug.
        self.assertEqual(
            newest("claude-sonnet-4-6", ["claude-sonnet-5-5", "claude-sonnet-5-5-high"]),
            "claude-sonnet-5-5-high",
        )
        # With no preferred tier listed, the newest member wins.
        self.assertEqual(
            newest("gemini-3.8-flash-high", ["gemini-3.9-flash-medium", "gemini-3.9-flash-low"]),
            "gemini-3.9-flash-medium",
        )
        # Without the template itself: its own tier, then high, then untiered.
        self.assertEqual(
            newest(
                "claude-sonnet-5-5-medium",
                ["claude-sonnet-5-6-high", "claude-sonnet-5-6-medium"],
            ),
            "claude-sonnet-5-6-medium",
        )
        self.assertEqual(
            newest("claude-sonnet-5-5-low", ["claude-sonnet-5-6", "claude-sonnet-5-6-high"]),
            "claude-sonnet-5-6-high",
        )
        self.assertEqual(
            newest("claude-sonnet-5-5-low", ["claude-sonnet-5-6-medium", "claude-sonnet-5-6"]),
            "claude-sonnet-5-6",
        )
        # -thinking suffix respected both ways
        self.assertEqual(
            newest(
                "claude-sonnet-4-6",
                ["claude-sonnet-4-6", "claude-sonnet-4-6-thinking"],
            ),
            "claude-sonnet-4-6",
        )
        self.assertEqual(
            newest(
                "claude-opus-4-6-thinking",
                ["claude-opus-4-6", "claude-opus-4-6-thinking"],
            ),
            "claude-opus-4-6-thinking",
        )
        self.assertEqual(
            newest(
                "claude-opus-4-6-thinking",
                ["claude-opus-4-6", "claude-opus-4-7-thinking"],
            ),
            "claude-opus-4-7-thinking",
        )
        # no candidates returns the template
        self.assertEqual(newest("gemini-3.8-flash-high", []), "gemini-3.8-flash-high")
        self.assertEqual(
            newest("gemini-3.8-flash-high", ["claude-sonnet-4-6"]),
            "gemini-3.8-flash-high",
        )
        # unparseable template unchanged
        self.assertEqual(newest("unknown", ["unknown-2"]), "unknown")
        self.assertEqual(newest("not_a_model", ["not_a_model-2"]), "not_a_model")
        # tie handling: keep template if among tied candidates
        self.assertEqual(
            newest(
                "gemini-3.8-flash-high",
                ["gemini-3-8-flash-high", "gemini-3.8-flash-high"],
            ),
            "gemini-3.8-flash-high",
        )
        self.assertEqual(
            newest(
                "gemini-3.8-flash-high",
                ["gemini-3.8-flash-high", "gemini-3-8-flash-high"],
            ),
            "gemini-3.8-flash-high",
        )
        # tie handling: first tied candidate in input order if template not among tied
        self.assertEqual(
            newest(
                "gemini-3.7-flash-high",
                ["gemini-3-8-flash-high", "gemini-3.8-flash-high"],
            ),
            "gemini-3-8-flash-high",
        )
        self.assertEqual(
            newest(
                "gemini-3.7-flash-high",
                ["gemini-3.8-flash-high", "gemini-3-8-flash-high"],
            ),
            "gemini-3.8-flash-high",
        )

    def test_a_group_is_read_at_its_emptiest_bucket(self) -> None:
        # A full weekly allowance is no help to a unit the 5-hour bucket
        # stops, and the 5-hour bucket is the one that emptied on 2026-09-11.
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        cache = Path(temp.name) / "quota.json"
        cache.write_text(
            json.dumps(
                {
                    "usage": {
                        "groups": [
                            {
                                "name": "Gemini Models",
                                "buckets": [
                                    {"remaining_fraction": 0.9, "reset_time": "w"},
                                    {"remaining_fraction": 0.1, "reset_time": "5h"},
                                ],
                            }
                        ]
                    }
                }
            ),
            encoding="utf-8",
        )
        os.environ["AGY_QUOTA_CACHE"] = str(cache)
        self.addCleanup(os.environ.pop, "AGY_QUOTA_CACHE", None)
        states = self.module.read_pool_states()
        self.assertEqual(states["gemini"].remaining, 0.1)
        self.assertEqual(states["gemini"].reset, "5h")
        # Neither bucket names its window, so the reading carries no coverage.
        self.assertEqual(states["gemini"].windows, frozenset())

    def test_an_unreported_group_is_unknown_rather_than_empty(self) -> None:
        # The gate stops a dispatch only into a group it read as empty. A
        # snapshot that carries one group says nothing about the other, and
        # refusing on that would block work whenever Agy renames a group.
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        cache = Path(temp.name) / "quota.json"
        cache.write_text(
            json.dumps(
                {
                    "usage": {
                        "groups": [
                            {
                                "name": "Claude and GPT models",
                                "buckets": [
                                    {"remaining_fraction": 0.0, "reset_time": "r"}
                                ],
                            }
                        ]
                    }
                }
            ),
            encoding="utf-8",
        )
        os.environ["AGY_QUOTA_CACHE"] = str(cache)
        self.addCleanup(os.environ.pop, "AGY_QUOTA_CACHE", None)
        model, note, blocked = self.module.quota_route("claude-opus-4-6-thinking")
        self.assertEqual(model, self.module.DEFAULT_MODEL)
        self.assertIn("MODEL-FALLBACK", note)
        self.assertEqual(blocked, "")

    def _snapshot(self, **fractions: float | dict[str, float]) -> None:
        """Point the module at a snapshot carrying the named groups.

        A plain number reports that fraction in both metered windows. A dict
        reports only the windows it names, which is the partial snapshot the
        routing has to treat as evidence about one window alone.
        """
        names = {"gemini": "Gemini Models", "second": "Claude and GPT models"}
        groups = []
        for pool, value in fractions.items():
            per_window = value if isinstance(value, dict) else {"5h": value, "weekly": value}
            groups.append(
                {
                    "name": names[pool],
                    "buckets": [
                        {"remaining_fraction": share, "reset_time": "r", "window": window}
                        for window, share in per_window.items()
                    ],
                }
            )
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        cache = Path(temp.name) / "quota.json"
        cache.write_text(json.dumps({"usage": {"groups": groups}}), encoding="utf-8")
        os.environ["AGY_QUOTA_CACHE"] = str(cache)
        self.addCleanup(os.environ.pop, "AGY_QUOTA_CACHE", None)

    def test_an_unpinned_unit_routes_to_the_group_with_the_freer_meter(self) -> None:
        # A unit is shallow work either group handles, so the meter decides.
        self._snapshot(gemini=0.2, second=1.0)
        model, note, blocked = self.module.quota_route(self.module.DEFAULT_MODEL)
        self.assertEqual(model, self.module.SECOND_MODEL)
        self.assertIn("MODEL-BALANCE", note)
        self.assertEqual(blocked, "")
        # A model the caller named is a choice the meters do not overrule.
        self.assertEqual(
            self.module.quota_route(self.module.DEFAULT_MODEL, True),
            (self.module.DEFAULT_MODEL, "", ""),
        )

    def test_the_lead_a_move_needs_is_fifteen_points(self) -> None:
        # Literal fractions, so a change to BALANCE_MARGIN fails here rather
        # than moving the expectation with it. 20/35 and 50/65 are both exactly
        # fifteen points and subtract to either side of it in binary floating
        # point, so both have to decide the same way.
        for gemini, second, expected in (
            (0.20, 0.34, "gemini"),
            (0.20, 0.35, "second"),
            (0.20, 0.36, "second"),
            (0.50, 0.65, "second"),
        ):
            with self.subTest(gemini=gemini, second=second):
                self._snapshot(gemini=gemini, second=second)
                model, _, blocked = self.module.quota_route(self.module.DEFAULT_MODEL)
                self.assertEqual(blocked, "")
                self.assertEqual(
                    model,
                    self.module.SECOND_MODEL if expected == "second" else self.module.DEFAULT_MODEL,
                )

    def test_an_empty_own_group_moves_an_unpinned_unit_under_the_margin(self) -> None:
        self._snapshot(gemini=0.0, second=0.1)
        model, note, blocked = self.module.quota_route(self.module.DEFAULT_MODEL)
        self.assertEqual(model, self.module.SECOND_MODEL)
        self.assertIn("MODEL-BALANCE", note)
        self.assertEqual(blocked, "")

    def test_a_healthy_unit_needs_both_windows_of_the_destination(self) -> None:
        # A group entry is its emptiest bucket, so a destination that reports
        # only the weekly window may be empty in the five-hour one. Moving a
        # unit its own group could have run would strand it there.
        self._snapshot(gemini={"5h": 0.4, "weekly": 0.8}, second={"weekly": 1.0})
        self.assertEqual(
            self.module.quota_route(self.module.DEFAULT_MODEL),
            (self.module.DEFAULT_MODEL, "", ""),
        )
        # The same destination with both windows read is evidence of headroom.
        self._snapshot(gemini={"5h": 0.4, "weekly": 0.8}, second={"5h": 1.0, "weekly": 1.0})
        self.assertEqual(
            self.module.quota_route(self.module.DEFAULT_MODEL)[0], self.module.SECOND_MODEL
        )
        # An own group that is empty stops the unit outright, so a partly read
        # destination still beats not running.
        self._snapshot(gemini={"5h": 0.0, "weekly": 0.8}, second={"weekly": 1.0})
        self.assertEqual(
            self.module.quota_route(self.module.DEFAULT_MODEL)[0], self.module.SECOND_MODEL
        )

    def test_balancing_needs_both_groups_in_the_snapshot(self) -> None:
        # A group the snapshot does not report says nothing about its headroom.
        self._snapshot(gemini=0.2)
        self.assertEqual(
            self.module.quota_route(self.module.DEFAULT_MODEL),
            (self.module.DEFAULT_MODEL, "", ""),
        )

    def test_both_groups_empty_still_block_an_unpinned_unit(self) -> None:
        self._snapshot(gemini=0.0, second=0.0)
        model, note, blocked = self.module.quota_route(self.module.DEFAULT_MODEL)
        self.assertEqual(model, self.module.DEFAULT_MODEL)
        self.assertEqual(note, "")
        self.assertIn("both Agy quota groups are exhausted", blocked)

    def test_the_gate_is_switchable_off(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        cache = Path(temp.name) / "quota.json"
        cache.write_text(
            json.dumps(
                {
                    "usage": {
                        "groups": [
                            {
                                "name": "Gemini Models",
                                "buckets": [{"remaining_fraction": 0.0}],
                            }
                        ]
                    }
                }
            ),
            encoding="utf-8",
        )
        os.environ["AGY_QUOTA_CACHE"] = str(cache)
        self.addCleanup(os.environ.pop, "AGY_QUOTA_CACHE", None)
        self.assertNotEqual(self.module.quota_route(self.module.DEFAULT_MODEL)[2], "")
        os.environ["PRUN_AGY_QUOTA_GATE"] = "off"
        self.addCleanup(os.environ.pop, "PRUN_AGY_QUOTA_GATE", None)
        self.assertEqual(
            self.module.quota_route(self.module.DEFAULT_MODEL), (self.module.DEFAULT_MODEL, "", "")
        )

    def test_a_non_finite_fraction_is_not_an_empty_group(self) -> None:
        # NaN compares false against every threshold, so admitting one read as
        # an exhausted group and refused the dispatch.
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        cache = Path(temp.name) / "quota.json"
        cache.write_text(
            '{"usage": {"groups": [{"name": "Gemini Models", "buckets": '
            '[{"remaining_fraction": NaN}]}]}}',
            encoding="utf-8",
        )
        os.environ["AGY_QUOTA_CACHE"] = str(cache)
        self.addCleanup(os.environ.pop, "AGY_QUOTA_CACHE", None)
        self.assertIsNone(self.module.read_pool_states())
        self.assertEqual(
            self.module.quota_route(self.module.DEFAULT_MODEL),
            (self.module.DEFAULT_MODEL, "", ""),
        )

    def test_an_empty_bucket_expires_at_its_own_reset(self) -> None:
        # A five-hour bucket that read empty an hour ago says nothing about
        # now, and the refusal would otherwise stand until something else
        # refreshed the snapshot.
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        past = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=5)
        future = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=2)
        cache = Path(temp.name) / "quota.json"

        def write(reset: datetime.datetime) -> None:
            cache.write_text(
                json.dumps(
                    {
                        "usage": {
                            "groups": [
                                {
                                    "name": "Gemini Models",
                                    "buckets": [
                                        {
                                            "remaining_fraction": 0.0,
                                            "reset_time": reset.isoformat().replace(
                                                "+00:00", "Z"
                                            ),
                                        }
                                    ],
                                }
                            ]
                        }
                    }
                ),
                encoding="utf-8",
            )

        os.environ["AGY_QUOTA_CACHE"] = str(cache)
        self.addCleanup(os.environ.pop, "AGY_QUOTA_CACHE", None)
        write(future)
        self.assertNotEqual(self.module.quota_route(self.module.DEFAULT_MODEL)[2], "")
        write(past)
        self.assertEqual(
            self.module.quota_route(self.module.DEFAULT_MODEL),
            (self.module.DEFAULT_MODEL, "", ""),
        )

    def test_a_snapshot_that_cannot_be_refreshed_reads_as_unknown(self) -> None:
        # The managed snapshot has a lifetime. One that stayed stale through a
        # refresh attempt is no evidence, and refusing on it would block work
        # for as long as the readout stays unavailable.
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        home = Path(temp.name) / "home"
        (home / ".claude").mkdir(parents=True)
        cache = home / ".claude" / "agy-quota-cache.json"
        cache.write_text(
            json.dumps(
                {
                    "usage": {
                        "groups": [
                            {
                                "name": "Gemini Models",
                                "buckets": [{"remaining_fraction": 0.0}],
                            }
                        ]
                    }
                }
            ),
            encoding="utf-8",
        )
        old = time.time() - (self.module.QUOTA_CACHE_MAX_AGE_SECONDS + 600)
        os.utime(cache, (old, old))
        saved = {k: os.environ.get(k) for k in ("HOME", "USERPROFILE", "AGY_QUOTA_CACHE")}

        def restore() -> None:
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

        self.addCleanup(restore)
        os.environ.pop("AGY_QUOTA_CACHE", None)
        os.environ["HOME"] = str(home)
        os.environ["USERPROFILE"] = str(home)
        # No agent-quota.py under this home, so the refresh cannot land.
        self.assertIsNone(self.module.read_pool_states())

    def test_failure_reason_reads_the_final_result_status(self) -> None:
        self.assertEqual(self.module.failure_reason(None, None), "")
        self.assertEqual(self.module.failure_reason("SUCCESS", None), "")
        self.assertEqual(self.module.failure_reason("", None), "")
        self.assertEqual(self.module.failure_reason("  success  ", None), "")
        reason = self.module.failure_reason(
            "ERROR", "Individual quota reached.\nResets in 34m7s."
        )
        self.assertIn("ERROR", reason)
        # The reason becomes one line of the FALLBACK header.
        self.assertIn("Individual quota reached. Resets in 34m7s.", reason)
        self.assertNotIn("\n", reason)

    def test_copy_stream_writes_each_chunk_before_eof(self) -> None:
        # A running unit's tail sat at 0 bytes and then jumped to exactly
        # 65536, because read(65536) waits for a full 64 KiB. The monitors
        # and their stall threshold read the tail while the unit runs, so a
        # chunk has to land as the pipe delivers it.
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        tail_path = Path(temp.name) / "tail"
        read_fd, write_fd = os.pipe()
        # bufsize -1 is what subprocess.Popen hands the dispatcher, so this
        # read end buffers exactly the way process.stdout does.
        source = open(read_fd, "rb")
        self.addCleanup(source.close)
        writer = open(write_fd, "wb", buffering=0)
        line = b'{"event": "init", "conversation_id": "conv-pump-0001"}\n'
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


class DispatchTaskAgyIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.module = load_dispatch_module()

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.work = self.root / "work"
        self.work.mkdir()
        self.prompt = self.root / "prompt.txt"
        self.prompt.write_text("Audit section 3 and report evidence.\n", encoding="utf-8")
        self.log = self.root / "log"
        self.mock = self._write_mock()

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _quota(self, gemini: float, second: float) -> str:
        """Write a snapshot in the shape agent-quota.py publishes.

        Each call gets its own file, so a scenario's snapshot survives the
        healthy default `_run` writes for every other case. No bucket carries
        a reset time: a dated one expires under the runtime expiry rule and
        would turn these routing cases red on a later calendar day. The
        expiry rule has its own test, which builds explicit past and future
        reset times.
        """
        self._quota_seq = getattr(self, "_quota_seq", 0) + 1
        cache = self.root / f"agy-quota-{self._quota_seq}.json"
        cache.write_text(
            json.dumps(
                {
                    "cached_at": int(time.time()),
                    "usage": {
                        "groups": [
                            {
                                "name": "Gemini Models",
                                "buckets": [
                                    {
                                        "id": f"gemini-{window}",
                                        "remaining_fraction": gemini,
                                    }
                                    for window in ("5h", "weekly")
                                ],
                            },
                            {
                                "name": "Claude and GPT models",
                                "buckets": [
                                    {
                                        "id": f"3p-{window}",
                                        "remaining_fraction": second,
                                    }
                                    for window in ("5h", "weekly")
                                ],
                            },
                        ]
                    },
                }
            ),
            encoding="utf-8",
        )
        return str(cache)

    def _write_mock(self) -> Path:
        script = self.root / "mock_agy.py"
        script.write_text(MOCK_AGY, encoding="utf-8")
        if os.name == "nt":
            wrapper = self.root / "agy.cmd"
            wrapper.write_text(f'@"{PYTHON}" "{script}" %*\r\n', encoding="utf-8")
            return wrapper
        wrapper = self.root / "agy"
        wrapper.write_text(
            f"#!{PYTHON}\n" + "\n".join(MOCK_AGY.splitlines()[1:]) + "\n",
            encoding="utf-8",
        )
        wrapper.chmod(0o755)
        return wrapper

    def _invocation(
        self,
        result_path: Path | None = None,
        mode: str | None = "plan",
        extra_env: dict[str, str] | None = None,
        extra_args: list[str] | None = None,
        own_cwd: bool = False,
    ) -> tuple[list[str], dict[str, str], Path]:
        target = result_path or (self.root / "unit-result.md")
        env = os.environ.copy()
        # The default-argv assertions must not inherit an operator's opt-in,
        # and a per-run override would replace the registry row or the
        # preflight these cases rely on, so only a test that sets one gets it.
        for name in ("PRUN_WORKER", "PRUN_AGY_SANDBOX", "ANTIGRAVITY_DISPATCH_MODEL",
                     "ANTIGRAVITY_DISPATCH_EFFORT", "ANTIGRAVITY_PREFLIGHT"):
            env.pop(name, None)
        env.update(
            {
                "ANTIGRAVITY_BIN": str(self.mock),
                "ANTIGRAVITY_PREFLIGHT_TIMEOUT_SECONDS": "10",
                "MOCK_AGY_LOG": str(self.log),
                "MOCK_AGY_WORKER_TEXT": WORKER_RESULT_TEXT,
                "PRUN_SCRATCH_CWD": str(self.work),
                "TEMP": str(self.root),
                "TMP": str(self.root),
                "TMPDIR": str(self.root),
                # The dispatcher takes its model and effort from the registry,
                # so these cases name their own rather than the live one.
                "AGENT_MODELS_FILE": str(REGISTRY),
                # Every dispatch now consults the Agy meter, so without a
                # private snapshot these cases would read the operator's real
                # one and fail on a machine whose Gemini quota is spent.
                "AGY_QUOTA_CACHE": self._quota(gemini=1.0, second=1.0),
            }
        )
        if own_cwd:
            # Let the dispatcher create its own scratch directory, which is
            # the only case where an omitted --mode is allowed.
            env.pop("PRUN_SCRATCH_CWD", None)
        if extra_env:
            for key, value in extra_env.items():
                if value == "":
                    env.pop(key, None)
                else:
                    env[key] = value
        argv = [
            str(PYTHON),
            str(DISPATCH),
            "--prompt-file",
            str(self.prompt),
            "--result-file",
            str(target),
            "--unit-id",
            "unit_a",
        ]
        if mode is not None:
            argv += ["--mode", mode]
        if extra_args:
            argv += extra_args
        return argv, env, target

    def _run(self, **options) -> tuple[subprocess.CompletedProcess[str], Path]:
        argv, env, target = self._invocation(**options)
        result = subprocess.run(
            argv,
            cwd=self.root,
            env=env,
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
            timeout=30,
        )
        if result.stdout.startswith("STATE-DIR "):
            self.assertEqual((self._state_dir(result) / "dispatch-exit").read_bytes(),
                             f"{result.returncode}\n".encode())
        return result, target

    def test_concurrent_attempts_keep_distinct_exits_for_the_same_unit(self) -> None:
        quota = self._quota(1, 1)
        attempts = []
        for code in (70, 0):
            target = self.root / f"attempt-{code}.md"
            env = dict(os.environ, PRUN_WORKER="", TMPDIR=str(self.root), TMP=str(self.root), TEMP=str(self.root),
                       ANTIGRAVITY_BIN=str(self.mock), ANTIGRAVITY_PREFLIGHT="off",
                       AGY_QUOTA_CACHE=quota, AGENT_MODELS_FILE=str(REGISTRY),
                       MOCK_AGY_LOG=str(self.root / f"log-{code}"), MOCK_AGY_EXIT=str(code),
                       MOCK_AGY_WRITE_RESULT=str(target), MOCK_AGY_WORKER_TEXT=WORKER_RESULT_TEXT)
            proc = subprocess.Popen(
                [PYTHON, DISPATCH, "--unit-id", "shared", "--mode", "plan",
                 "--prompt-file", self.prompt, "--result-file", target],
                cwd=self.root, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            attempts.append((code, target, proc))
        states = set()
        for code, target, proc in attempts:
            output, errors = proc.communicate(timeout=30)
            self.assertEqual(proc.returncode, code, errors)
            state = Path(output.split("STATE-DIR ", 1)[1].strip())
            states.add(state)
            self.assertEqual((state / "dispatch-exit").read_bytes(), f"{code}\n".encode())
            self.assertTrue(target.samefile((state / "result-file").read_text().strip()))
        self.assertEqual(len(states), 2)

    def test_plan_dispatch_streams_and_atomically_publishes(self) -> None:
        result, target = self._run()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertRegex(result.stdout, r"^STATE-DIR .+\n$")
        self.assertIn("Conclusion: complete", target.read_text(encoding="utf-8"))

        args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("gemini-3.8-flash-high", args)
        self.assertIn("high", args)
        self.assertEqual(args[args.index("--mode") + 1], "plan")
        self.assertNotIn("--dangerously-skip-permissions", args)
        self.assertNotIn("--disable-slash-commands", args)
        self.assertNotIn("--sandbox", args)
        actual_cwd = Path((self.log / "cwd.txt").read_text(encoding="utf-8"))
        self.assertTrue(
            actual_cwd.samefile(self.work), f"{actual_cwd} != {self.work}"
        )
        relay = (self.log / "prompt.txt").read_text(encoding="utf-8")
        self.assertIn("Audit section 3", relay)
        self.assertIn("Never commit, push", relay)

        state_dir = Path(result.stdout.strip().split(" ", 1)[1])
        for name in (
            "timestamp",
            "pre-mtime",
            "result-file",
            "dispatch-pid",
            "python-interpreter",
            "worker-pid-unverified",
            "tail",
            "tail.stderr-tmp",
        ):
            self.assertTrue((state_dir / name).is_file(), name)

    def test_nested_dispatch_refused_before_state(self) -> None:
        result, target = self._run(extra_env={"PRUN_WORKER": "1"})
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("nested", result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertFalse(self.log.exists())
        self.assertFalse(target.exists())

    def test_default_mode_is_accept_edits_with_skip_permissions(self) -> None:
        result, _ = self._run(mode=None, own_cwd=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual((self.log / "worker").read_text(encoding="utf-8"), "1")
        args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertEqual(args[args.index("--mode") + 1], "accept-edits")
        self.assertIn("--dangerously-skip-permissions", args)
        state_dir = Path(result.stdout.strip().split(" ", 1)[1])
        actual_cwd = Path((self.log / "cwd.txt").read_text(encoding="utf-8"))
        self.assertTrue(actual_cwd.samefile(state_dir / "work"))

    def test_omitted_mode_with_caller_workspace_fails_before_launch(self) -> None:
        # Review finding: the unattended default must not reach a directory
        # the caller supplied, which could be the real checkout.
        for label, kwargs in (
            ("PRUN_SCRATCH_CWD", {}),
            ("--add-dir", {"own_cwd": True, "extra_args": ["--add-dir", str(self.work)]}),
        ):
            with self.subTest(label):
                if (self.log / "args.json").exists():
                    (self.log / "args.json").unlink()
                result, target = self._run(mode=None, **kwargs)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("explicit", result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertFalse(target.exists())
                self.assertFalse((self.log / "args.json").exists())

    def test_explicit_accept_edits_in_clone_keeps_unattended_permissions(self) -> None:
        result, _ = self._run(mode="accept-edits")
        self.assertEqual(result.returncode, 0, result.stderr)
        args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("--dangerously-skip-permissions", args)
        actual_cwd = Path((self.log / "cwd.txt").read_text(encoding="utf-8"))
        self.assertTrue(actual_cwd.samefile(self.work))

    def test_empty_add_dir_and_continue_from_fail_closed(self) -> None:
        # Review finding: an unset shell variable must not resolve to the
        # invocation directory or silently start a fresh conversation.
        for label, extra in (
            ("--add-dir", ["--add-dir", ""]),
            ("--add-dir-blank", ["--add-dir", "   "]),
            ("--continue-from", ["--continue-from", ""]),
            ("--continue-from-blank", ["--continue-from", " "]),
        ):
            with self.subTest(label):
                if (self.log / "args.json").exists():
                    (self.log / "args.json").unlink()
                result, target = self._run(extra_args=extra)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("non-empty", result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertFalse(target.exists())
                self.assertFalse((self.log / "args.json").exists())

    def test_sandbox_is_off_by_default_and_opt_in_via_env(self) -> None:
        # On Windows Agy's sandbox spawns an elevated admin broker
        # (agy --exebox-admin-broker), one UAC prompt per unit that runs a
        # command, so the dispatcher must not ask for it unless told to.
        result, _ = self._run(mode="accept-edits")
        self.assertEqual(result.returncode, 0, result.stderr)
        args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertNotIn("--sandbox", args)

        (self.log / "args.json").unlink()
        result, _ = self._run(
            result_path=self.root / "unit-result-sandbox.md",
            mode="accept-edits",
            extra_env={"PRUN_AGY_SANDBOX": "1"},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("--sandbox", args)
        self.assertIn("--dangerously-skip-permissions", args)

    def test_sandbox_env_spellings_are_case_and_whitespace_insensitive(self) -> None:
        for index, (value, expected) in enumerate(
            (("true", True), (" YES ", True), ("On", True), ("0", False), ("False", False), (" off", False))
        ):
            with self.subTest(value=value):
                if (self.log / "args.json").exists():
                    (self.log / "args.json").unlink()
                result, _ = self._run(
                    result_path=self.root / f"unit-result-spelling-{index}.md",
                    mode="plan",
                    extra_env={"PRUN_AGY_SANDBOX": value},
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
                self.assertEqual("--sandbox" in args, expected)
                self.assertEqual(args[args.index("--mode") + 1], "plan")
                self.assertNotIn("--dangerously-skip-permissions", args)

    def test_unrecognized_sandbox_env_fails_before_launch(self) -> None:
        for value in ("maybe", "sandbox"):
            with self.subTest(value):
                if (self.log / "args.json").exists():
                    (self.log / "args.json").unlink()
                result, target = self._run(extra_env={"PRUN_AGY_SANDBOX": value})
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("PRUN_AGY_SANDBOX", result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertFalse(target.exists())
                self.assertFalse((self.log / "args.json").exists())

    def test_plan_mode_carries_neither_accept_edits_nor_skip(self) -> None:
        result, _ = self._run(mode="plan")
        self.assertEqual(result.returncode, 0, result.stderr)
        args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertEqual(args[args.index("--mode") + 1], "plan")
        self.assertNotIn("--dangerously-skip-permissions", args)

    def test_conversation_id_is_recorded_from_init_event(self) -> None:
        result, _ = self._run()
        self.assertEqual(result.returncode, 0, result.stderr)
        state_dir = Path(result.stdout.strip().split(" ", 1)[1])
        recorded = (state_dir / "conversation-id").read_text(encoding="utf-8")
        self.assertEqual(recorded, "conv-fixed-0001\n")

    def test_no_init_event_conversation_id_writes_no_file(self) -> None:
        result, _ = self._run(extra_env={"MOCK_AGY_NO_INIT_CONVERSATION_ID": "1"})
        self.assertEqual(result.returncode, 0, result.stderr)
        state_dir = Path(result.stdout.strip().split(" ", 1)[1])
        self.assertFalse((state_dir / "conversation-id").exists())

    def test_add_dir_is_forwarded_for_each_directory(self) -> None:
        dir_a = self.root / "extra-a"
        dir_b = self.root / "extra-b"
        dir_a.mkdir()
        dir_b.mkdir()
        result, _ = self._run(
            extra_args=["--add-dir", str(dir_a), "--add-dir", str(dir_b)]
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        positions = [i for i, token in enumerate(args) if token == "--add-dir"]
        self.assertEqual(len(positions), 2)
        forwarded = {args[i + 1] for i in positions}
        self.assertEqual(forwarded, {str(dir_a.resolve()), str(dir_b.resolve())})

    def test_add_dir_rejects_missing_directory(self) -> None:
        missing = self.root / "does-not-exist"
        result, target = self._run(extra_args=["--add-dir", str(missing)])
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertFalse(target.exists())
        self.assertFalse((self.log / "args.json").exists())

    def test_continue_from_forwards_conversation_flag(self) -> None:
        first_result, _ = self._run()
        self.assertEqual(first_result.returncode, 0, first_result.stderr)
        first_state_dir = Path(first_result.stdout.strip().split(" ", 1)[1])
        recorded_id = (first_state_dir / "conversation-id").read_text(
            encoding="utf-8"
        ).strip()
        self.assertTrue(recorded_id)

        second_result, _ = self._run(
            result_path=self.root / "unit-result-continued.md",
            extra_args=["--continue-from", str(first_state_dir)],
        )
        self.assertEqual(second_result.returncode, 0, second_result.stderr)
        args = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertEqual(args[args.index("--conversation") + 1], recorded_id)

    def test_continue_from_missing_conversation_id_file_exits_before_launch(
        self,
    ) -> None:
        empty_dir = self.root / "state-without-id"
        empty_dir.mkdir()
        result, target = self._run(
            extra_args=["--continue-from", str(empty_dir)]
        )
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertFalse(target.exists())
        self.assertFalse((self.log / "args.json").exists())

        blank_id_dir = self.root / "state-with-blank-id"
        blank_id_dir.mkdir()
        (blank_id_dir / "conversation-id").write_text("\n", encoding="utf-8")
        result2, target2 = self._run(
            result_path=self.root / "unit-result-2.md",
            extra_args=["--continue-from", str(blank_id_dir)],
        )
        self.assertEqual(result2.returncode, 2)
        self.assertEqual(result2.stdout, "")
        self.assertFalse(target2.exists())

    def test_an_exhausted_second_group_falls_back_to_the_gemini_default(self) -> None:
        # The unit runs instead of failing, because the Gemini default is what
        # it would have used anyway. Seven units of the 2026-09-11 fan-out were
        # aimed at the Claude group and four died in a row on its 5-hour meter.
        result, target = self._run(
            extra_env={
                "AGY_QUOTA_CACHE": self._quota(gemini=0.86, second=0.0),
                "ANTIGRAVITY_DISPATCH_MODEL": "claude-opus-4-6-thinking",
                "MOCK_AGY_MODELS": "gemini-3.8-flash-high\nclaude-opus-4-6-thinking",
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("gemini-3.8-flash-high", argv)
        self.assertNotIn("claude-opus-4-6-thinking", argv)
        # Recorded rather than silent: the ledger must not read as though the
        # unit ran on the model the caller named.
        self.assertIn("MODEL-FALLBACK", result.stderr)
        self.assertIn("claude-and-gpt-quota-exhausted", result.stderr)
        state_dir = Path(result.stdout.split("STATE-DIR ", 1)[1].strip())
        self.assertEqual(
            (state_dir / "model").read_text(encoding="utf-8").strip(),
            "gemini-3.8-flash-high",
        )
        self.assertTrue(target.is_file())

    def test_a_named_gemini_model_is_not_escalated_when_its_group_empties(self) -> None:
        # Spending the smaller metered group on a model someone chose is that
        # person's call. An agent took it unasked once and left it at 60% in a
        # day. An unpinned unit routes on the meters instead; see below.
        result, target = self._run(
            extra_env={
                "AGY_QUOTA_CACHE": self._quota(gemini=0.0, second=1.0),
                "ANTIGRAVITY_DISPATCH_MODEL": "gemini-3.8-flash-high",
            }
        )
        self.assertEqual(result.returncode, 75, result.stderr)
        self.assertIn("ANTIGRAVITY_DISPATCH_MODEL", result.stderr)
        self.assertFalse((self.log / "args.json").is_file())
        self.assertIn("FALLBACK", target.read_text(encoding="utf-8"))

    def test_an_unpinned_unit_runs_on_the_group_with_the_freer_meter(self) -> None:
        # A unit is shallow work that either group handles, so on 2026-09-15 the
        # rule became "whichever meter has room". The Gemini five-hour bucket
        # was at 20% that afternoon while the second group had not been touched.
        result, target = self._run(
            extra_env={
                "AGY_QUOTA_CACHE": self._quota(gemini=0.2, second=1.0),
                "MOCK_AGY_MODELS": "gemini-3.8-flash-high\n" + self.module.SECOND_MODEL,
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn(self.module.SECOND_MODEL, argv)
        self.assertNotIn("--effort", argv)
        self.assertIn("MODEL-BALANCE", result.stderr)
        state_dir = Path(result.stdout.split("STATE-DIR ", 1)[1].strip())
        self.assertEqual(
            (state_dir / "model").read_text(encoding="utf-8").strip(),
            self.module.SECOND_MODEL,
        )
        self.assertIn("MODEL-BALANCE", (state_dir / "quota-note").read_text(encoding="utf-8"))
        self.assertTrue(target.is_file())

    def test_mixed_batch_keeps_family_upgrades_without_switching_pools(self) -> None:
        result, _ = self._run(
            extra_args=["--no-balance"],
            extra_env={
                "AGY_QUOTA_CACHE": self._quota(gemini=0.2, second=1.0),
                "MOCK_AGY_MODELS": "gemini-3.9-flash-high\n" + self.module.SECOND_MODEL,
            },
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("gemini-3.9-flash-high", argv)
        self.assertNotIn(self.module.SECOND_MODEL, argv)

    def test_mixed_batch_still_stops_on_exhaustion(self) -> None:
        result, _ = self._run(
            extra_args=["--no-balance"],
            extra_env={"AGY_QUOTA_CACHE": self._quota(gemini=0.0, second=1.0)},
        )
        self.assertEqual(result.returncode, 75, result.stderr)
        self.assertFalse((self.log / "args.json").is_file())

    def test_an_empty_gemini_group_moves_an_unpinned_unit_rather_than_stopping_it(self) -> None:
        # The lead here is under the margin, so only the empty own group moves
        # the unit. This is the case that used to exit 75 and stall a batch.
        result, target = self._run(
            extra_env={
                "AGY_QUOTA_CACHE": self._quota(gemini=0.0, second=0.1),
                "MOCK_AGY_MODELS": "gemini-3.8-flash-high\n" + self.module.SECOND_MODEL,
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn(self.module.SECOND_MODEL, argv)
        self.assertTrue(target.is_file())

    def test_both_groups_exhausted_stops_the_dispatch(self) -> None:
        result, _ = self._run(
            extra_env={"AGY_QUOTA_CACHE": self._quota(gemini=0.0, second=0.0)}
        )
        self.assertEqual(result.returncode, 75, result.stderr)
        self.assertIn("both Agy quota groups are exhausted", result.stderr)
        self.assertFalse((self.log / "args.json").is_file())

    def test_a_claude_model_is_dispatched_without_effort(self) -> None:
        # Agy rejects `--effort` for that group, so the unconditional flag made
        # the whole group unreachable.
        result, _ = self._run(
            extra_env={
                "AGY_QUOTA_CACHE": self._quota(gemini=0.86, second=0.6),
                "ANTIGRAVITY_DISPATCH_MODEL": "claude-opus-4-6-thinking",
                "MOCK_AGY_MODELS": "gemini-3.8-flash-high\nclaude-opus-4-6-thinking",
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("claude-opus-4-6-thinking", argv)
        self.assertNotIn("--effort", argv)

    def test_a_gemini_model_still_carries_effort(self) -> None:
        result, _ = self._run(
            extra_env={"AGY_QUOTA_CACHE": self._quota(gemini=0.86, second=0.6)}
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertEqual(argv[argv.index("--effort") + 1], "high")

    def test_an_unreadable_snapshot_does_not_gate_the_dispatch(self) -> None:
        # The gate exists to stop a known-empty group. A missing or malformed
        # snapshot is not that, and refusing on it would block work whenever
        # the readout is unavailable.
        missing = self.root / "no-such-quota.json"
        result, target = self._run(extra_env={"AGY_QUOTA_CACHE": str(missing)})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(target.is_file())

    def test_a_backend_failure_forces_a_refresh_past_the_readout_ttl(self) -> None:
        # The readout keeps a five-minute TTL, so an unforced refresh after a
        # quota death asks nothing and the next unit routes on the fraction
        # that was already wrong. That is the repeat this gate exists to stop.
        home = self.root / "home"
        (home / ".claude").mkdir(parents=True, exist_ok=True)
        calls = self.root / "refresh-calls.txt"
        stub = home / ".claude" / "agent-quota.py"
        stub.write_text(
            "import json, os, sys\n"
            "from pathlib import Path\n"
            "Path(os.environ['REFRESH_CALLS']).open('a', encoding='utf-8')"
            ".write(' '.join(sys.argv[1:]) + '\\n')\n"
            "cache = Path.home() / '.claude' / 'agy-quota-cache.json'\n"
            "cache.write_text(json.dumps({'usage': {'groups': ["
            "{'name': 'Gemini Models', 'buckets': [{'remaining_fraction': 0.9}]},"
            "{'name': 'Claude and GPT models', 'buckets': [{'remaining_fraction': 0.0}]}"
            "]}}), encoding='utf-8')\n",
            encoding="utf-8",
        )
        cache = home / ".claude" / "agy-quota-cache.json"
        cache.write_text(
            json.dumps(
                {
                    "usage": {
                        "groups": [
                            {
                                "name": "Gemini Models",
                                "buckets": [{"remaining_fraction": 0.9}],
                            },
                            {
                                "name": "Claude and GPT models",
                                "buckets": [{"remaining_fraction": 0.4}],
                            },
                        ]
                    }
                }
            ),
            encoding="utf-8",
        )
        result, _ = self._run(
            extra_env={
                # Empty removes the key, so the dispatcher reads the managed
                # snapshot under the fake home and may refresh it.
                "AGY_QUOTA_CACHE": "",
                "HOME": str(home),
                "USERPROFILE": str(home),
                "REFRESH_CALLS": str(calls),
                "ANTIGRAVITY_DISPATCH_MODEL": "claude-opus-4-6-thinking",
                "MOCK_AGY_MODELS": "gemini-3.8-flash-high\nclaude-opus-4-6-thinking",
                "MOCK_AGY_STATUS": "ERROR",
                "MOCK_AGY_ERROR": "Individual quota reached. Resets in 34m7s.",
            }
        )
        self.assertEqual(result.returncode, 70, result.stderr)
        self.assertIn("--force", calls.read_text(encoding="utf-8"))
        refreshed = json.loads(cache.read_text(encoding="utf-8"))
        second = refreshed["usage"]["groups"][1]["buckets"][0]["remaining_fraction"]
        self.assertEqual(second, 0.0)

    def test_nonzero_exit_publishes_fallback(self) -> None:
        result, target = self._run(extra_env={"MOCK_AGY_EXIT": "9"})
        self.assertEqual(result.returncode, 9)
        body = target.read_text(encoding="utf-8")
        self.assertIn("FALLBACK", body)
        self.assertIn("Agy exited with code 9", body)

    def test_missing_result_event_publishes_fallback(self) -> None:
        result, target = self._run(extra_env={"MOCK_AGY_NO_RESULT": "1"})
        self.assertEqual(result.returncode, 70)
        self.assertIn("without a final result", target.read_text(encoding="utf-8"))

    def test_unavailable_model_fails_before_task_and_publishes_fallback(self) -> None:
        result, target = self._run(
            extra_env={"MOCK_AGY_MODELS": "gemini-3.1-pro-high"}
        )
        self.assertEqual(result.returncode, 70)
        self.assertFalse((self.log / "prompt.txt").exists())
        self.assertIn("unavailable", target.read_text(encoding="utf-8"))

    def test_worker_written_result_is_kept_and_response_stored_beside(self) -> None:
        # A live unit wrote its trace table to the result file and then replied
        # with a one-line summary; the dispatcher replaced the table with the
        # summary. The worker's file must win and the response must land beside it.
        target = self.root / "unit-result.md"
        result, target = self._run(
            result_path=target,
            extra_env={
                "MOCK_AGY_WRITE_RESULT": str(target),
                "MOCK_AGY_RESPONSE": "done",
            },
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        body = target.read_text(encoding="utf-8")
        self.assertIn("Conclusion: worker-written", body)
        self.assertIn("| a | 1 |", body)
        beside = self.root / "unit-result.response.md"
        self.assertEqual(beside.read_text(encoding="utf-8"), "done\n")
        self.assertNotIn("FALLBACK", body)

    def test_error_status_publishes_fallback_with_the_backend_error(self) -> None:
        # Agy exits 0 after a quota stop and still fills the ERROR event's
        # response with the model's opening narration. Four units of one
        # 2026-09-11 fan-out published that narration as their result.
        narration = (
            "I will begin by reading the required documents in order, "
            "starting with the plan file, and then work through each section.\n"
        )
        result, target = self._run(
            extra_env={
                "MOCK_AGY_STATUS": "ERROR",
                "MOCK_AGY_ERROR": "Individual quota reached. Resets in 34m7s.",
                "MOCK_AGY_RESPONSE": narration,
            }
        )
        self.assertEqual(result.returncode, 70, result.stderr)
        body = target.read_text(encoding="utf-8")
        lines = body.splitlines()
        self.assertIn("FALLBACK", lines[0])
        # Assert on the header, not anywhere in the body: publish_fallback
        # embeds the captured tail, which carries the same error text, so a
        # body-wide search passes even when the reason never reaches the reader.
        conclusion = next(x for x in lines if x.startswith("Conclusion:"))
        self.assertIn("ERROR", conclusion)
        self.assertIn("Individual quota reached", conclusion)
        self.assertIn("Individual quota reached", result.stderr)
        self.assertNotEqual(lines[0], narration.splitlines()[0])

    def test_error_status_keeps_worker_result_and_exits_nonzero(self) -> None:
        # The stream-interrupted case: the worker had written its result before
        # the run was cut short, so that file must survive while the dispatcher
        # still exits non-zero and records that stop for the monitor.
        target = self.root / "unit-result.md"
        result, target = self._run(
            result_path=target,
            extra_env={
                "MOCK_AGY_WRITE_RESULT": str(target),
                "MOCK_AGY_STATUS": "ERROR",
                "MOCK_AGY_ERROR": "The stream was interrupted.",
                "MOCK_AGY_RESPONSE": "partial narration before the stop",
            },
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(target.read_text(encoding="utf-8"), WORKER_RESULT_TEXT)
        beside = self.root / "unit-result.response.md"
        self.assertEqual(
            beside.read_text(encoding="utf-8"),
            "partial narration before the stop\n",
        )
        self.assertIn("The stream was interrupted.", result.stderr)

    def test_trailing_status_free_result_event_cannot_erase_an_error(self) -> None:
        # A second result event that omits the field must not read as "no
        # verdict"; otherwise the quota stop republishes the narration.
        result, target = self._run(
            extra_env={
                "MOCK_AGY_STATUS": "ERROR",
                "MOCK_AGY_ERROR": "Individual quota reached.",
                "MOCK_AGY_RESPONSE": "narration long enough to clear the floor",
                "MOCK_AGY_TRAILING_RESULT_WITHOUT_STATUS": "1",
            }
        )
        self.assertEqual(result.returncode, 70, result.stderr)
        self.assertIn("FALLBACK", target.read_text(encoding="utf-8").splitlines()[0])

    def test_nonzero_exit_keeps_a_worker_written_result(self) -> None:
        # The hard-exit path shares the worker-result branch, so a crash after
        # the worker published must not replace its file with a FALLBACK.
        target = self.root / "unit-result.md"
        result, target = self._run(
            result_path=target,
            extra_env={
                "MOCK_AGY_WRITE_RESULT": str(target),
                "MOCK_AGY_EXIT": "9",
                "MOCK_AGY_RESPONSE": "partial narration before the crash",
            },
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(target.read_text(encoding="utf-8"), WORKER_RESULT_TEXT)
        beside = self.root / "unit-result.response.md"
        self.assertEqual(
            beside.read_text(encoding="utf-8").strip(),
            "partial narration before the crash",
        )

    def test_success_status_publishes_normally(self) -> None:
        result, target = self._run(extra_env={"MOCK_AGY_STATUS": "SUCCESS"})
        self.assertEqual(result.returncode, 0, result.stderr)
        body = target.read_text(encoding="utf-8")
        self.assertIn("Conclusion: complete", body)
        self.assertNotIn("FALLBACK", body)

    def test_result_event_without_status_publishes_normally(self) -> None:
        # An Agy build that omits the field has to keep working.
        result, target = self._run()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Conclusion: complete", target.read_text(encoding="utf-8"))
        state_dir = Path(result.stdout.strip().split(" ", 1)[1])
        events = [
            json.loads(line)
            for line in (state_dir / "tail").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        final = [event for event in events if event.get("event") == "result"][-1]
        self.assertNotIn("status", final["result"])

    def test_existing_result_is_never_overwritten(self) -> None:
        target = self.root / "existing.md"
        target.write_text("keep me\n", encoding="utf-8")
        result, _ = self._run(result_path=target)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(target.read_text(encoding="utf-8"), "keep me\n")
        self.assertEqual(result.stdout, "")

    def test_unpinned_unit_floats_to_newest_gemini_model(self) -> None:
        result, target = self._run(
            extra_env={
                "MOCK_AGY_MODELS": (
                    "gemini-4-argon-high\n"
                    "gemini-3.8-flash-high\n"
                    "gemini-3.9-flash-high\n"
                    "claude-sonnet-4-6"
                ),
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("gemini-3.9-flash-high", argv)
        self.assertNotIn("gemini-4-argon-high", argv)
        self.assertEqual(argv[argv.index("--effort") + 1], "high")
        state_dir = Path(result.stdout.split("STATE-DIR ", 1)[1].strip())
        self.assertEqual(
            (state_dir / "model").read_text(encoding="utf-8").strip(),
            "gemini-3.9-flash-high",
        )
        self.assertIn(
            "MODEL-RESOLVE from=gemini-3.8-flash-high to=gemini-3.9-flash-high reason=newest-in-family",
            result.stderr,
        )
        self.assertTrue(target.is_file())

    def test_an_unlisted_flash_family_does_not_move_a_unit_to_argon(self) -> None:
        # Argon cost about four times Flash per run on the Agy meter, so a
        # default unit stops rather than spend Argon quota nobody chose.
        result, target = self._run(
            extra_env={"MOCK_AGY_MODELS": "gemini-4-argon-high\ngemini-4.1-argon-high"}
        )
        self.assertEqual(result.returncode, 70, result.stderr)
        self.assertNotIn("MODEL-FALLBACK", result.stderr)
        self.assertFalse((self.log / "args.json").is_file())
        self.assertIn("FALLBACK", target.read_text(encoding="utf-8"))

    def test_balanced_unit_floats_to_newest_claude_model(self) -> None:
        result, target = self._run(
            extra_env={
                "AGY_QUOTA_CACHE": self._quota(gemini=0.2, second=1.0),
                "MOCK_AGY_MODELS": (
                    "claude-opus-5-5-high\n"
                    "claude-sonnet-5-5-high\n"
                    "claude-sonnet-5-6-medium\n"
                    "claude-sonnet-5-6-high"
                ),
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("claude-sonnet-5-6-high", argv)
        self.assertNotIn("--effort", argv)
        state_dir = Path(result.stdout.split("STATE-DIR ", 1)[1].strip())
        self.assertEqual(
            (state_dir / "model").read_text(encoding="utf-8").strip(),
            "claude-sonnet-5-6-high",
        )
        self.assertIn(
            "MODEL-RESOLVE from=claude-sonnet-5-5-high to=claude-sonnet-5-6-high reason=newest-in-family",
            result.stderr,
        )
        self.assertTrue(target.is_file())

    def test_an_unlisted_second_template_falls_back_to_gemini(self) -> None:
        # Agy 1.2.16 retired claude-sonnet-4-6 for slugs that carry the effort
        # tier, so the old template matched nothing and every balanced unit
        # failed its preflight. A balanced unit now runs on the Gemini default
        # instead, and the saved trail says why.
        result, target = self._run(
            extra_env={
                "AGY_QUOTA_CACHE": self._quota(gemini=0.2, second=1.0),
                "MOCK_AGY_MODELS": (
                    "gemini-4-argon-high\n"
                    "gemini-3.8-flash-high\n"
                    "gemini-3.9-flash-high\n"
                    "claude-sonnet-9-0-renamed"
                ),
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("gemini-3.9-flash-high", argv)
        self.assertNotIn("gemini-4-argon-high", argv)
        self.assertEqual(argv[argv.index("--effort") + 1], "high")
        self.assertIn(
            f"MODEL-FALLBACK from={self.module.SECOND_MODEL} to=gemini-3.9-flash-high "
            "reason=template-unlisted",
            result.stderr,
        )
        state_dir = Path(result.stdout.split("STATE-DIR ", 1)[1].strip())
        self.assertEqual(
            (state_dir / "model").read_text(encoding="utf-8").strip(),
            "gemini-3.9-flash-high",
        )
        note = (state_dir / "quota-note").read_text(encoding="utf-8").splitlines()
        self.assertTrue(note[0].startswith("MODEL-BALANCE"))
        self.assertEqual(
            note[1],
            f"MODEL-FALLBACK from={self.module.SECOND_MODEL} to=gemini-3.9-flash-high "
            "reason=template-unlisted",
        )
        self.assertTrue(target.is_file())

    def test_a_fallback_into_an_empty_gemini_group_stops_before_launch(self) -> None:
        # The router chose the second group because Gemini was empty; falling
        # back to Gemini must not skip the quota gate it just passed.
        result, target = self._run(
            extra_env={
                "AGY_QUOTA_CACHE": self._quota(gemini=0.0, second=1.0),
                "MOCK_AGY_MODELS": "gemini-3.8-flash-high\nclaude-sonnet-9-0-renamed",
            }
        )
        self.assertEqual(result.returncode, self.module.QUOTA_EXHAUSTED_EXIT, result.stderr)
        self.assertIn("MODEL-FALLBACK", result.stderr)
        self.assertFalse((self.log / "args.json").is_file())
        # The saved trail explains both steps even though the unit stopped.
        state_dir = Path(result.stdout.split("STATE-DIR ", 1)[1].strip())
        note = (state_dir / "quota-note").read_text(encoding="utf-8").splitlines()
        self.assertTrue(note[0].startswith("MODEL-BALANCE"))
        self.assertTrue(note[1].startswith("MODEL-FALLBACK"))
        self.assertIn("reason=template-unlisted", note[1])
        self.assertIn("FALLBACK", target.read_text(encoding="utf-8"))

    def test_effort_follows_a_resolved_tier_other_than_high(self) -> None:
        # The strict mock rejects a conflicting --effort, as Agy 1.2.16 does.
        for listing, tier in (
            ("gemini-3.9-flash-medium\ngemini-3.9-flash-low", "medium"),
            ("gemini-3.9-flash-xhigh", "xhigh"),
        ):
            with self.subTest(tier=tier):
                result, target = self._run(
                    result_path=self.root / f"unit-result-{tier}.md",
                    extra_env={"MOCK_AGY_MODELS": listing},
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
                self.assertIn(f"gemini-3.9-flash-{tier}", argv)
                self.assertEqual(argv[argv.index("--effort") + 1], tier)
                self.assertTrue(target.is_file())

    def test_newest_in_family_copies_have_the_same_code(self) -> None:
        # The two skills deploy separately, so each carries its own copy. The
        # docstring is prose that each copy words for itself, so the code is
        # compared as a syntax tree without it.
        reviewer = ROOT / "skills" / "implement-review" / "scripts" / "dispatch-gemini.py"

        def helper(path: Path) -> str:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            func = next(
                node
                for node in tree.body
                if isinstance(node, ast.FunctionDef) and node.name == "newest_in_family"
            )
            if (
                func.body
                and isinstance(func.body[0], ast.Expr)
                and isinstance(func.body[0].value, ast.Constant)
                and isinstance(func.body[0].value.value, str)
            ):
                func.body = func.body[1:]
            return ast.dump(func)

        self.assertEqual(helper(DISPATCH), helper(reviewer))

    def test_an_unlisted_named_model_still_fails_the_preflight(self) -> None:
        # The fallback covers the shipped template only; a model the caller
        # named is a choice, so its absence is reported rather than replaced.
        result, target = self._run(
            extra_env={
                "ANTIGRAVITY_DISPATCH_MODEL": "claude-sonnet-5-5-high",
                "MOCK_AGY_MODELS": "gemini-3.8-flash-high\nclaude-sonnet-9-0-renamed",
            }
        )
        self.assertEqual(result.returncode, 70, result.stderr)
        self.assertIn("unavailable", result.stderr)
        self.assertNotIn("MODEL-FALLBACK", result.stderr)
        self.assertFalse((self.log / "args.json").is_file())
        self.assertIn("FALLBACK", target.read_text(encoding="utf-8"))

    def test_named_model_is_never_floated(self) -> None:
        result, target = self._run(
            extra_env={
                "ANTIGRAVITY_DISPATCH_MODEL": "claude-sonnet-4-6",
                "MOCK_AGY_MODELS": "claude-sonnet-4-6\nclaude-sonnet-4-7",
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("claude-sonnet-4-6", argv)
        self.assertNotIn("claude-sonnet-4-7", argv)
        self.assertNotIn("MODEL-RESOLVE", result.stderr)
        state_dir = Path(result.stdout.split("STATE-DIR ", 1)[1].strip())
        self.assertEqual(
            (state_dir / "model").read_text(encoding="utf-8").strip(),
            "claude-sonnet-4-6",
        )
        self.assertTrue(target.is_file())

    def test_model_fallback_path_floats_to_newest_gemini(self) -> None:
        result, target = self._run(
            extra_env={
                "AGY_QUOTA_CACHE": self._quota(gemini=0.86, second=0.0),
                "ANTIGRAVITY_DISPATCH_MODEL": "claude-opus-4-6-thinking",
                "MOCK_AGY_MODELS": (
                    "gemini-3.8-flash-high\n"
                    "gemini-3.9-flash-high\n"
                    "claude-opus-4-6-thinking"
                ),
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("gemini-3.9-flash-high", argv)
        self.assertNotIn("claude-opus-4-6-thinking", argv)
        self.assertEqual(argv[argv.index("--effort") + 1], "high")
        self.assertIn("MODEL-FALLBACK", result.stderr)
        self.assertIn(
            "MODEL-RESOLVE from=gemini-3.8-flash-high to=gemini-3.9-flash-high reason=newest-in-family",
            result.stderr,
        )
        state_dir = Path(result.stdout.split("STATE-DIR ", 1)[1].strip())
        self.assertEqual(
            (state_dir / "model").read_text(encoding="utf-8").strip(),
            "gemini-3.9-flash-high",
        )
        # The saved trail explains the gap between the routed template and
        # the model that ran.
        note = (state_dir / "quota-note").read_text(encoding="utf-8").splitlines()
        self.assertTrue(note[0].startswith("MODEL-FALLBACK from=claude-opus-4-6-thinking"))
        self.assertEqual(
            note[1],
            "MODEL-RESOLVE from=gemini-3.8-flash-high to=gemini-3.9-flash-high reason=newest-in-family",
        )
        self.assertTrue(target.is_file())

    def test_preflight_off_keeps_constant_model(self) -> None:
        result, target = self._run(
            extra_env={
                "ANTIGRAVITY_PREFLIGHT": "off",
                "MOCK_AGY_MODELS": "gemini-3.9-flash-high",
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("gemini-3.8-flash-high", argv)
        self.assertNotIn("gemini-3.9-flash-high", argv)
        self.assertNotIn("MODEL-RESOLVE", result.stderr)
        state_dir = Path(result.stdout.split("STATE-DIR ", 1)[1].strip())
        self.assertEqual(
            (state_dir / "model").read_text(encoding="utf-8").strip(),
            "gemini-3.8-flash-high",
        )
        self.assertTrue(target.is_file())

    def test_user_named_default_model_is_not_floated(self) -> None:
        result, target = self._run(
            extra_env={
                "ANTIGRAVITY_DISPATCH_MODEL": "gemini-3.8-flash-high",
                "MOCK_AGY_MODELS": "gemini-3.8-flash-high\ngemini-3.9-flash-high",
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertIn("gemini-3.8-flash-high", argv)
        self.assertNotIn("gemini-3.9-flash-high", argv)
        self.assertNotIn("MODEL-RESOLVE", result.stderr)
        state_dir = Path(result.stdout.split("STATE-DIR ", 1)[1].strip())
        self.assertEqual(
            (state_dir / "model").read_text(encoding="utf-8").strip(),
            "gemini-3.8-flash-high",
        )
        self.assertTrue(target.is_file())


    # -- the registry decides the model, and the log proves it took effect --

    def _state_dir(self, result: subprocess.CompletedProcess[str]) -> Path:
        return Path(result.stdout.split("STATE-DIR ", 1)[1].strip())

    def test_the_registry_sets_the_default_model_and_effort_of_a_real_dispatch(self) -> None:
        # Values the script never names: a literal left in it would show here.
        registry = write_registry(
            self.root,
            "other-registry.json",
            worker_model="gemini-9.9-spark",
            worker_effort="low",
        )
        result, target = self._run(
            extra_env={
                "AGENT_MODELS_FILE": str(registry),
                "MOCK_AGY_MODELS": "gemini-9.9-spark-low",
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertEqual(argv[argv.index("--model") + 1], "gemini-9.9-spark-low")
        self.assertEqual(argv[argv.index("--effort") + 1], "low")
        self.assertEqual(
            (self._state_dir(result) / "model").read_text(encoding="utf-8").strip(),
            "gemini-9.9-spark-low",
        )
        self.assertNotIn("MODEL-MISMATCH", result.stderr)
        self.assertTrue(target.is_file())

    def test_an_unreadable_registry_stops_the_dispatch_before_a_launch(self) -> None:
        missing = self.root / "no-such-registry.json"
        broken = self.root / "broken-registry.json"
        broken.write_text("{not json", encoding="utf-8")
        for path in (missing, broken):
            with self.subTest(path=path.name):
                result, target = self._run(extra_env={"AGENT_MODELS_FILE": str(path)})
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("registry", result.stderr)
                self.assertIn(str(path), result.stderr)
                self.assertNotIn("STATE-DIR", result.stdout)
                self.assertFalse(self.log.exists(), "Agy was launched")
                self.assertFalse(target.exists())

    def test_the_effort_override_outranks_the_registry(self) -> None:
        result, _ = self._run(
            extra_env={
                "ANTIGRAVITY_DISPATCH_MODEL": "gemini-9.9-spark",
                "ANTIGRAVITY_DISPATCH_EFFORT": "medium",
                "MOCK_AGY_MODELS": "gemini-9.9-spark",
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertEqual(argv[argv.index("--model") + 1], "gemini-9.9-spark")
        self.assertEqual(argv[argv.index("--effort") + 1], "medium")
        record = (self._state_dir(result) / "model-actual").read_text(encoding="utf-8")
        self.assertIn("status=ok", record)

    def test_an_effort_override_alone_moves_the_registry_slug_to_that_tier(self) -> None:
        result, target = self._run(
            extra_env={
                "ANTIGRAVITY_DISPATCH_EFFORT": "low",
                "MOCK_AGY_MODELS": "gemini-3.8-flash-high\ngemini-3.8-flash-low",
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertEqual(argv[argv.index("--model") + 1], "gemini-3.8-flash-low")
        self.assertEqual(argv[argv.index("--effort") + 1], "low")
        self.assertNotIn("MODEL-MISMATCH", result.stderr)
        self.assertTrue(target.is_file())

    def test_an_effort_override_alone_moves_the_second_group_slug_too(self) -> None:
        result, _ = self._run(
            extra_env={
                "ANTIGRAVITY_DISPATCH_EFFORT": "low",
                "AGY_QUOTA_CACHE": self._quota(gemini=0.0, second=1.0),
                "MOCK_AGY_MODELS": (
                    "gemini-3.8-flash-high\n"
                    "claude-sonnet-5-5-high\n"
                    "claude-sonnet-5-5-low"
                ),
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertEqual(argv[argv.index("--model") + 1], "claude-sonnet-5-5-low")
        self.assertNotIn("--effort", argv)
        self.assertNotIn("MODEL-MISMATCH", result.stderr)

    def test_an_effort_override_that_names_no_tier_leaves_the_slug_alone(self) -> None:
        result, _ = self._run(
            extra_env={
                "ANTIGRAVITY_DISPATCH_EFFORT": "bogus",
            }
        )
        self.assertNotEqual(result.returncode, 0)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertEqual(argv[argv.index("--model") + 1], "gemini-3.8-flash-high")

    def test_an_effort_override_for_an_unlisted_tier_follows_the_floated_slug(self) -> None:
        # The low template is unlisted, so preflight floats it to high; the
        # effort must follow, or Agy rejects the pair.
        result, target = self._run(
            extra_env={
                "ANTIGRAVITY_DISPATCH_EFFORT": "low",
                "MOCK_AGY_MODELS": "gemini-3.8-flash-high",
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertEqual(argv[argv.index("--model") + 1], "gemini-3.8-flash-high")
        self.assertEqual(argv[argv.index("--effort") + 1], "high")
        self.assertNotIn("MODEL-MISMATCH", result.stderr)
        self.assertNotRegex(
            target.read_text(encoding="utf-8").splitlines()[0], r"\(FALLBACK, "
        )

    def test_an_agy_exit_before_it_reads_a_large_prompt_keeps_its_exit_code(self) -> None:
        # The prompt overfills the pipe and the mock exits 2 on the conflicting
        # effort before reading it; the broken pipe must not replace that code.
        self.prompt.write_text("x" * 1_000_000 + "\n", encoding="utf-8")
        result, target = self._run(extra_env={"ANTIGRAVITY_DISPATCH_EFFORT": "bogus"})
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("Agy exited with code 2", result.stderr)
        self.assertRegex(
            target.read_text(encoding="utf-8").splitlines()[0], r"\(FALLBACK, "
        )

    def test_a_registry_without_a_second_model_never_balances_into_that_group(self) -> None:
        registry = write_registry(self.root, "no-second.json", second_model=None)
        result, _ = self._run(
            extra_env={
                "AGENT_MODELS_FILE": str(registry),
                "AGY_QUOTA_CACHE": self._quota(gemini=0.2, second=1.0),
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        self.assertEqual(argv[argv.index("--model") + 1], "gemini-3.8-flash-high")
        self.assertNotIn("MODEL-BALANCE", result.stderr)

    def test_each_run_passes_a_log_file_inside_its_state_dir(self) -> None:
        result, _ = self._run()
        self.assertEqual(result.returncode, 0, result.stderr)
        argv = json.loads((self.log / "args.json").read_text(encoding="utf-8"))
        log_path = Path(argv[argv.index("--log-file") + 1])
        self.assertEqual(log_path.parent, self._state_dir(result))
        self.assertTrue(log_path.is_file())

    def test_the_effective_model_is_recorded_beside_the_request(self) -> None:
        result, _ = self._run()
        self.assertEqual(result.returncode, 0, result.stderr)
        # The mock log carries the pre-auth noise line before the label, and the
        # label is what counts.
        record = (self._state_dir(result) / "model-actual").read_text(encoding="utf-8")
        self.assertEqual(
            record.strip(),
            "requested=gemini-3.8-flash-high high "
            "actual=gemini-3.8-flash-high high status=ok",
        )
        self.assertNotIn("MODEL-MISMATCH", result.stderr)
        self.assertNotIn("MODEL-UNVERIFIED", result.stderr)

    def test_a_different_model_in_the_log_is_flagged_and_recorded(self) -> None:
        result, target = self._run(extra_env={"MOCK_AGY_LABEL": "Gemini 4 Argon (High)"})
        # The unit still ran; the flag is for the coordinator to read.
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(target.is_file())
        self.assertIn("MODEL-MISMATCH", result.stderr)
        self.assertIn("requested=gemini-3.8-flash-high high", result.stderr)
        self.assertIn("actual=gemini-4-argon-high high", result.stderr)
        record = (self._state_dir(result) / "model-actual").read_text(encoding="utf-8")
        self.assertIn("status=mismatch", record)
        self.assertIn("actual=gemini-4-argon-high high", record)

    def test_a_different_effort_in_the_log_is_flagged_too(self) -> None:
        result, _ = self._run(extra_env={"MOCK_AGY_LABEL": "Gemini 3.8 Flash (Low)"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("MODEL-MISMATCH", result.stderr)
        record = (self._state_dir(result) / "model-actual").read_text(encoding="utf-8")
        self.assertIn("status=mismatch", record)

    def test_a_label_without_a_tier_is_unverified_not_a_mismatch(self) -> None:
        # The label names the requested family and no effort tier: that does
        # not show which effort ran, and it does not show a different one.
        result, _ = self._run(extra_env={"MOCK_AGY_LABEL": "Gemini 3.8 Flash"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("MODEL-UNVERIFIED", result.stderr)
        self.assertNotIn("MODEL-MISMATCH", result.stderr)
        record = (self._state_dir(result) / "model-actual").read_text(encoding="utf-8")
        self.assertIn("status=unknown", record)

    def test_a_newer_version_of_the_family_is_not_a_mismatch(self) -> None:
        # The dispatcher floats the template to the newest listed member, and
        # the log names that member; the family and tier are what must agree.
        result, _ = self._run(
            extra_env={"MOCK_AGY_MODELS": "gemini-3.8-flash-high\ngemini-3.9-flash-high"}
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        record = (self._state_dir(result) / "model-actual").read_text(encoding="utf-8")
        self.assertIn("requested=gemini-3.9-flash-high high", record)
        self.assertIn("status=ok", record)
        self.assertNotIn("MODEL-MISMATCH", result.stderr)

    def test_a_log_with_no_model_label_is_unverified(self) -> None:
        result, target = self._run(extra_env={"MOCK_AGY_NO_LABEL": "1"})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(target.is_file())
        self.assertIn("MODEL-UNVERIFIED", result.stderr)
        self.assertNotIn("MODEL-MISMATCH", result.stderr)
        record = (self._state_dir(result) / "model-actual").read_text(encoding="utf-8")
        self.assertIn("status=unknown", record)

    def test_the_second_group_is_checked_against_the_tier_its_slug_names(self) -> None:
        # Agy takes no --effort for these models and applies the slug's tier.
        extra = {
            "AGY_QUOTA_CACHE": self._quota(gemini=0.2, second=1.0),
            "MOCK_AGY_MODELS": "gemini-3.8-flash-high\n" + self.module.SECOND_MODEL,
        }
        result, _ = self._run(extra_env=extra)
        self.assertEqual(result.returncode, 0, result.stderr)
        record = (self._state_dir(result) / "model-actual").read_text(encoding="utf-8")
        self.assertIn(f"requested={self.module.SECOND_MODEL} high", record)
        self.assertIn("status=ok", record)
        extra["MOCK_AGY_LABEL"] = "Claude Sonnet 5.5 (Low)"
        result, _ = self._run(extra_env=extra, result_path=self.root / "second.md")
        self.assertIn("MODEL-MISMATCH", result.stderr)

    def test_a_named_model_the_resolver_cannot_parse_is_compared_by_name(self) -> None:
        extra = {
            "ANTIGRAVITY_DISPATCH_MODEL": "gpt-oss-120b-medium",
            "MOCK_AGY_MODELS": "gpt-oss-120b-medium",
            "MOCK_AGY_LABEL": "GPT-OSS 120B (Medium)",
        }
        result, _ = self._run(extra_env=extra)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("MODEL-MISMATCH", result.stderr)
        extra["MOCK_AGY_LABEL"] = "Gemini 3.8 Flash (High)"
        result, _ = self._run(extra_env=extra, result_path=self.root / "second.md")
        self.assertIn("MODEL-MISMATCH", result.stderr)

    def _pid_alive(self, name: str) -> bool:
        pid = int((self.log / name).read_text(encoding="utf-8").strip())
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False

    @unittest.skipIf(os.name == "nt", "POSIX signals")
    def test_a_stop_signal_to_the_dispatcher_alone_ends_the_worker_tree(self) -> None:
        for signum, hung_up in ((signal.SIGTERM, False), (signal.SIGHUP, True)):
            with self.subTest(signum.name):
                self.log = self.root / f"log-{signum.name}"
                argv, env, target = self._invocation(
                    result_path=self.root / f"{signum.name}.md",
                    extra_env={"MOCK_AGY_STALL": "after_init", "MOCK_AGY_SPAWN_CHILD": "1"},
                )
                with subprocess.Popen(
                    argv, cwd=self.root, env=env, text=True,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    preexec_fn=lambda sig=signum: signal.signal(sig, signal.SIG_DFL),
                ) as proc:
                    try:
                        state = Path(proc.stdout.readline().strip().split(" ", 1)[1])
                        tail = state / "tail"
                        deadline = time.monotonic() + 10
                        while not (tail.is_file() and b"conversation_id" in tail.read_bytes()):
                            self.assertLess(time.monotonic(), deadline, "worker never became ready")
                            time.sleep(0.02)
                        if hung_up:
                            proc.stderr.close()  # a hangup can take the caller's pipe with it
                        proc.send_signal(signum)
                        proc.wait(timeout=15)
                        # A killed grandchild lingers until init reaps it.
                        deadline = time.monotonic() + 5
                        for name in ("pid.txt", "child.pid"):
                            while self._pid_alive(name) and time.monotonic() < deadline:
                                time.sleep(0.02)
                            self.assertFalse(self._pid_alive(name), f"{name} outlived the dispatcher")
                    finally:
                        proc.kill()
                        for name in ("pid.txt", "child.pid"):
                            if (self.log / name).is_file() and self._pid_alive(name):
                                os.kill(int((self.log / name).read_text()), signal.SIGKILL)
                    code = 128 + signum
                    if hung_up:
                        self.assertNotEqual(proc.returncode, 0)
                    else:
                        self.assertEqual(proc.returncode, code, proc.stderr.read())
                self.assertEqual((state / "dispatch-exit").read_text(), f"{code}\n")
                self.assertIn(signum.name, target.read_text(encoding="utf-8").splitlines()[1])
                self.assertEqual(
                    (state / "conversation-id").read_text().strip(), "conv-fixed-0001"
                )

    @unittest.skipIf(os.name == "nt", "POSIX signals")
    def test_a_stop_signal_outranks_a_worker_that_succeeded(self) -> None:
        result, target = self._run(
            extra_env={"MOCK_AGY_SIGNAL_PARENT": str(int(signal.SIGTERM))}
        )
        self.assertEqual(result.returncode, 128 + signal.SIGTERM, result.stderr)
        self.assertRegex(target.read_text(encoding="utf-8").splitlines()[0], r"\(FALLBACK, ")

    @unittest.skipIf(os.name == "nt", "POSIX process-tree reaper")
    def test_an_idle_unit_is_reaped_with_its_children_and_gets_a_fallback(self) -> None:
        result, target = self._run(
            extra_env={
                "MOCK_AGY_STALL": "after_init",
                "MOCK_AGY_SPAWN_CHILD": "1",
                "PRUN_STALL_THRESHOLD": "1",
            }
        )
        self.assertEqual(result.returncode, 124, result.stderr)
        self.assertIn("reaped after 1s", result.stderr)
        first_line = target.read_text(encoding="utf-8").splitlines()[0]
        self.assertRegex(first_line, r"^# unit_a result \(FALLBACK, ")
        self.assertFalse(self._pid_alive("pid.txt"))
        self.assertFalse(self._pid_alive("child.pid"))
        conversation_id = (
            self._state_dir(result) / "conversation-id"
        ).read_text(encoding="utf-8").strip()
        self.assertEqual(conversation_id, "conv-fixed-0001")

    @unittest.skipIf(os.name == "nt", "POSIX process-tree reaper")
    def test_the_idle_reaper_keeps_a_result_the_worker_wrote(self) -> None:
        target = self.root / "unit-result.md"
        result, target = self._run(
            result_path=target,
            extra_env={
                "MOCK_AGY_STALL": "after_init",
                "MOCK_AGY_WRITE_RESULT": str(target),
                "PRUN_STALL_THRESHOLD": "1",
            },
        )
        self.assertEqual(result.returncode, 124, result.stderr)
        self.assertEqual(target.read_text(encoding="utf-8"), WORKER_RESULT_TEXT)

    @unittest.skipIf(os.name == "nt", "POSIX process-tree reaper")
    def test_a_unit_that_keeps_streaming_is_not_reaped(self) -> None:
        result, target = self._run(
            extra_env={
                "MOCK_AGY_STREAM_SECONDS": "2.5",
                "PRUN_STALL_THRESHOLD": "1",
            }
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("FALLBACK", target.read_text(encoding="utf-8"))

    @unittest.skipIf(os.name == "nt", "POSIX process-tree reaper")
    def test_a_cli_that_never_reads_a_large_prompt_is_still_reaped(self) -> None:
        self.prompt.write_text("x" * 1_000_000 + "\n", encoding="utf-8")
        result, target = self._run(
            extra_env={
                "MOCK_AGY_STALL": "before_stdin",
                "PRUN_STALL_THRESHOLD": "1",
            }
        )
        self.assertEqual(result.returncode, 124, result.stderr)
        self.assertFalse(self._pid_alive("pid.txt"))
        # The reap broke the pipe, so no stdin failure is reported.
        self.assertNotIn("stdin failure", result.stderr)
        self.assertNotIn("stdin failure", target.read_text(encoding="utf-8"))

    def test_a_malformed_stall_threshold_fails_before_launch(self) -> None:
        for value in ("0", "abc", "-5"):
            with self.subTest(value=value):
                result, _ = self._run(
                    result_path=self.root / f"unit-result-stall-{value}.md",
                    extra_env={"PRUN_STALL_THRESHOLD": value},
                )
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("PRUN_STALL_THRESHOLD", result.stderr)
                self.assertFalse((self.log / "pid.txt").exists())

    def test_reaper_helpers_match_the_grok_dispatcher(self) -> None:
        grok = ROOT / "skills" / "prun" / "scripts" / "dispatch-task-grok.py"
        names = ("descendant_pids", "terminate_process_tree", "_pid_alive", "StreamTracker")

        def strip_docstrings(node: ast.AST) -> None:
            for item in ast.walk(node):
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    if (
                        item.body
                        and isinstance(item.body[0], ast.Expr)
                        and isinstance(item.body[0].value, ast.Constant)
                        and isinstance(item.body[0].value.value, str)
                    ):
                        item.body = item.body[1:]

        def extract(path: Path) -> dict[str, str]:
            tree = ast.parse(path.read_text(encoding="utf-8"))
            found: dict[str, str] = {}
            for node in tree.body:
                if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name in names:
                    strip_docstrings(node)
                    found[node.name] = ast.dump(node)
            return found

        self.assertEqual(extract(DISPATCH), extract(grok))

    def _load_grok_module(self):
        grok_path = ROOT / "skills" / "prun" / "scripts" / "dispatch-task-grok.py"
        spec = importlib.util.spec_from_file_location("dispatch_task_grok", grok_path)
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def _skip_bootstrap_lines(self, prompt_text: str) -> list[str]:
        lines = prompt_text.splitlines()
        start = next(i for i, line in enumerate(lines) if "bootstrap" in line.lower())
        end = next(
            i for i in range(start, len(lines)) if "never commit" in lines[i].lower()
        )
        return lines[start:end]

    def test_worker_preamble_carries_the_same_skip_bootstrap_statement_as_grok(self) -> None:
        grok = self._load_grok_module()
        grok_lines = self._skip_bootstrap_lines(grok.build_prompt("TASK", "unit_a"))
        agy_lines = self._skip_bootstrap_lines(self.module.build_prompt("TASK", "unit_a"))
        self.assertTrue(grok_lines)
        self.assertEqual(agy_lines, grok_lines)

    def test_prompt_relay_keeps_original_prompt_unchanged_after_preamble(self) -> None:
        original = "Line one of unit task.\nLine two with details.\n"
        self.prompt.write_text(original, encoding="utf-8")
        result, _ = self._run()
        self.assertEqual(result.returncode, 0, result.stderr)
        relay = (self.log / "prompt.txt").read_text(encoding="utf-8")
        expected_tail = f"--- UNIT REQUEST ---\n{original.rstrip()}\n--- END UNIT REQUEST ---\n"
        self.assertIn("prun, /vet, native subagents", relay)
        self.assertTrue(relay.endswith(expected_tail))
        grok = self._load_grok_module()
        grok_lines = self._skip_bootstrap_lines(grok.build_prompt("TASK", "unit_a"))
        prefix = relay[: -len(expected_tail)]
        for line in grok_lines:
            self.assertIn(line, prefix)

    def test_relocated_worker_result_from_file_url_is_adopted(self) -> None:
        sibling = self.root / "mistyped-uuid" / "unit-result.md"
        sibling.parent.mkdir()
        target = self.root / "expected-uuid" / "unit-result.md"
        target.parent.mkdir()
        response = (
            "# unit_a result\n"
            "Conclusion: wrote full table to the result file.\n"
            f"Files: [unit-result.md]({sibling.as_uri()})\n"
            "Open items: none\n"
            "Verification: mock\n"
        )
        result, target = self._run(
            result_path=target,
            extra_env={
                "MOCK_AGY_WRITE_RESULT": str(sibling),
                "MOCK_AGY_RESPONSE": response,
            },
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(target.read_text(encoding="utf-8"), WORKER_RESULT_TEXT)
        self.assertEqual(sibling.read_text(encoding="utf-8"), WORKER_RESULT_TEXT)
        beside = target.parent / "unit-result.response.md"
        self.assertEqual(beside.read_text(encoding="utf-8"), response)
        self.assertIn(
            f"dispatch-task-agy: RESULT-RELOCATED {sibling} -> {target.resolve()}",
            result.stderr,
        )

    def test_relocated_worker_result_percent_decodes_and_handles_failed_runs(self) -> None:
        sibling = self.root / "my sibling dir" / "unit-result.md"
        sibling.parent.mkdir()
        target = self.root / "expected-dir" / "unit-result.md"
        target.parent.mkdir()
        response = (
            "# unit_a result\n"
            "Conclusion: interrupted after writing result.\n"
            f"Files: [unit-result.md]({sibling.as_uri()})\n"
            "Open items: stream stopped\n"
            "Verification: mock\n"
        )
        self.assertIn("%20", sibling.as_uri())
        result, target = self._run(
            result_path=target,
            extra_env={
                "MOCK_AGY_WRITE_RESULT": str(sibling),
                "MOCK_AGY_RESPONSE": response,
                "MOCK_AGY_STATUS": "ERROR",
                "MOCK_AGY_ERROR": "The stream was interrupted.",
            },
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(target.read_text(encoding="utf-8"), WORKER_RESULT_TEXT)
        beside = target.parent / "unit-result.response.md"
        self.assertEqual(beside.read_text(encoding="utf-8"), response)
        self.assertIn(
            f"dispatch-task-agy: RESULT-RELOCATED {sibling} -> {target.resolve()}",
            result.stderr,
        )

    def test_relocated_result_older_than_launch_is_not_adopted(self) -> None:
        old_file = self.root / "stale-uuid" / "unit-result.md"
        old_file.parent.mkdir()
        old_file.write_text(WORKER_RESULT_TEXT, encoding="utf-8")
        old_time = time.time() - 60
        os.utime(old_file, (old_time, old_time))
        target = self.root / "unit-result.md"
        response = (
            "# unit_a result\n"
            "Conclusion: complete\n"
            f"Files: [unit-result.md]({old_file.as_uri()})\n"
            "Open items: none\n"
            "Verification: mock\n"
        )
        result, target = self._run(
            result_path=target,
            extra_env={"MOCK_AGY_RESPONSE": response},
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(target.read_text(encoding="utf-8"), response)
        self.assertFalse((self.root / "unit-result.response.md").exists())
        self.assertNotIn("RESULT-RELOCATED", result.stderr)

    def test_relocated_result_with_different_basename_is_not_adopted(self) -> None:
        other_file = self.root / "other-uuid" / "other-name.md"
        other_file.parent.mkdir()
        target = self.root / "unit-result.md"
        response = (
            "# unit_a result\n"
            "Conclusion: complete\n"
            f"Files: [other-name.md]({other_file.as_uri()})\n"
            "Open items: none\n"
            "Verification: mock\n"
        )
        result, target = self._run(
            result_path=target,
            extra_env={
                "MOCK_AGY_WRITE_RESULT": str(other_file),
                "MOCK_AGY_RESPONSE": response,
            },
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(target.read_text(encoding="utf-8"), response)
        self.assertFalse((self.root / "unit-result.response.md").exists())
        self.assertNotIn("RESULT-RELOCATED", result.stderr)

    def test_relocated_result_skips_another_units_result(self) -> None:
        # Round 1 (Codex): a reply that cites a peer's result first.
        peer = self.root / "peer-uuid" / "unit-result.md"
        peer.parent.mkdir()
        record = self.root / "prun-task-peer" / "result-file"
        record.parent.mkdir()
        # Recorded through a symlink, as the Codex dispatcher records /var/...
        (self.root / "logical").symlink_to(self.root)
        record.write_text(f"{self.root / 'logical' / 'peer-uuid' / 'unit-result.md'}\n",
                          encoding="utf-8")
        sibling = self.root / "mistyped-uuid" / "unit-result.md"
        sibling.parent.mkdir()
        target = self.root / "expected-uuid" / "unit-result.md"
        target.parent.mkdir()
        response = (
            "# unit_a result\n"
            f"Files: compared with {peer.as_uri()}; wrote {sibling.as_uri()}.\n"
            "Conclusion: complete\n"
            "Open items: none\n"
            "Verification: mock\n"
        )
        peer.write_text("peer result\n", encoding="utf-8")
        later = time.time() + 60  # the peer finished during this run
        os.utime(peer, (later, later))
        result, target = self._run(
            result_path=target,
            extra_env={
                "MOCK_AGY_WRITE_RESULT": str(sibling),
                "MOCK_AGY_RESPONSE": response,
            },
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(target.read_text(encoding="utf-8"), WORKER_RESULT_TEXT)

    @unittest.skipIf(os.name == "nt", "plain drive paths are not read; Windows replies cite file:/// links")
    def test_relocated_plain_path_skips_older_or_empty_candidates(self) -> None:
        empty_file = self.root / "empty-uuid" / "unit-result.md"
        empty_file.parent.mkdir()
        empty_file.write_text("", encoding="utf-8")
        sibling = self.root / "plain-uuid" / "unit-result.md"
        sibling.parent.mkdir()
        target = self.root / "unit-result.md"
        response = (
            "# unit_a result\n"
            f"Files: {empty_file}, {sibling}.\n"
            "Conclusion: complete\n"
            "Open items: none\n"
            "Verification: mock\n"
        )
        result, target = self._run(
            result_path=target,
            extra_env={
                "MOCK_AGY_WRITE_RESULT": str(sibling),
                "MOCK_AGY_RESPONSE": response,
            },
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(target.read_text(encoding="utf-8"), WORKER_RESULT_TEXT)
        beside = self.root / "unit-result.response.md"
        self.assertEqual(beside.read_text(encoding="utf-8"), response)
        self.assertIn(
            f"dispatch-task-agy: RESULT-RELOCATED {sibling} -> {target.resolve()}",
            result.stderr,
        )


if __name__ == "__main__":
    unittest.main()
