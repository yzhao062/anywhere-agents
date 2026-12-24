"""Claude cache selection and the forced refresh path of the shared Agy readout.

`agent-quota.py` keeps a five-minute TTL on both the snapshot and the last
attempt, which is right for a statusline that renders on every turn. A prun
dispatcher whose run just died on a quota limit holds newer evidence than that
snapshot, so it asks for the refresh anyway. Without the force flag the call
returns having queried nothing, and the next unit of the batch routes on the
fraction that was already wrong (2026-09-11).
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
QUOTA = ROOT / "scripts" / "agent-quota.py"
PYTHON = Path(sys.executable).resolve()

USAGE_PAYLOAD = {
    "status": "SUCCESS",
    "command": {
        "name": "usage",
        "data": {
            "groups": [
                {
                    "name": "Gemini Models",
                    "buckets": [{"id": "gemini-5h", "remaining_fraction": 0.42}],
                },
                {
                    "name": "Claude and GPT models",
                    "buckets": [{"id": "3p-5h", "remaining_fraction": 0.0}],
                },
            ]
        },
    },
}

MOCK_AGY = (
    "import json, os, sys\n"
    "from pathlib import Path\n"
    "Path(os.environ['MOCK_AGY_CALLS']).open('a', encoding='utf-8')"
    ".write(' '.join(sys.argv[1:]) + '\\n')\n"
    f"print(json.dumps({USAGE_PAYLOAD!r}))\n"
)


def load_quota_module():
    spec = importlib.util.spec_from_file_location("agent_quota", QUOTA)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ClaudeCacheTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        self.status = home / ".claude" / "rate-limits-cache.json"
        self.signal = home / ".vibesignal" / "claude-quota.json"
        env = mock.patch.dict(os.environ, {
            "HOME": str(home), "USERPROFILE": str(home),
            "CLAUDE_RL_CACHE": "", "VIBECODING_SIGNAL_DIR": "",
        })
        env.start()
        self.addCleanup(env.stop)
        clock = mock.patch("time.time", return_value=100000)
        clock.start()
        self.addCleanup(clock.stop)

    def write(self, path, ts, used, **extra):
        path.parent.mkdir(exist_ok=True)
        limits = {"seven_day": {"used_percentage": used, "resets_at": 120000}}
        limits.update(extra)
        path.write_text(json.dumps({"ts": ts, "rate_limits": limits}), encoding="utf-8")

    def test_newer_signal_wins_as_one_snapshot_even_if_status_file_written_last(self):
        self.write(self.signal, 99880, 11)
        self.write(self.status, 13600, 6, five_hour={"used_percentage": 50})
        row = load_quota_module().claude_row()
        self.assertIn("7d 89% left", row)
        self.assertIn("[2m ago]", row)
        self.assertIn("VibeSignal", row)
        self.assertNotIn("5h ", row)

    def test_newer_status_and_tie_keep_status(self):
        self.write(self.status, 99930, 20)
        for ts in (99000, 99930):
            self.write(self.signal, ts, 10)
            self.assertIn("7d 80% left", load_quota_module().claude_row())

    def test_signal_only_custom_directory_and_explicit_status_override(self):
        custom = self.signal.parent.with_name("custom") / self.signal.name
        self.write(custom, 99990, 0)
        os.environ["VIBECODING_SIGNAL_DIR"] = str(custom.parent)
        self.assertIn("7d 100% left", load_quota_module().claude_row())
        self.write(self.status, 99900, 20)
        os.environ["CLAUDE_RL_CACHE"] = str(self.status)
        self.assertIn("7d 80% left", load_quota_module().claude_row())

    def test_bad_or_expired_snapshot_cannot_hide_usable_data(self):
        for good, bad in ((self.signal, self.status), (self.status, self.signal)):
            self.write(good, 99900, 20)
            bad.parent.mkdir(exist_ok=True)
            for text in ("{", "null", '{"ts":99999,"rate_limits":{}}'):
                bad.write_text(text, encoding="utf-8")
                self.assertIn("7d 80% left", load_quota_module().claude_row())
            for ts, used in ((110000, 1), (99999, -1), (99999, 101), (99999, True)):
                self.write(bad, ts, used)
                self.assertIn("7d 80% left", load_quota_module().claude_row())
            self.write(bad, 99999, 10, seven_day={"used_percentage": 1, "resets_at": 99999})
            self.assertIn("7d 80% left", load_quota_module().claude_row())


class ForcedRefreshTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.cache = self.root / "agy-quota-cache.json"
        self.calls = self.root / "agy-calls.txt"
        self.mock = self._write_mock()
        self._set_env("AGY_QUOTA_CACHE", str(self.cache))
        self._set_env("ANTIGRAVITY_BIN", str(self.mock))
        self._set_env("MOCK_AGY_CALLS", str(self.calls))
        # A snapshot young enough that the ordinary TTL declines to refresh.
        self.cache.write_text(
            json.dumps({"cached_at": 0, "usage": {"groups": []}}), encoding="utf-8"
        )
        self.module = load_quota_module()

    def _set_env(self, name: str, value: str) -> None:
        previous = os.environ.get(name)

        def restore() -> None:
            if previous is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = previous

        self.addCleanup(restore)
        os.environ[name] = value

    def _write_mock(self) -> Path:
        script = self.root / "mock_agy.py"
        script.write_text(MOCK_AGY, encoding="utf-8")
        if os.name == "nt":
            wrapper = self.root / "agy.cmd"
            wrapper.write_text(f'@"{PYTHON}" "{script}" %*\r\n', encoding="utf-8")
            return wrapper
        wrapper = self.root / "agy"
        wrapper.write_text(f'#!/bin/sh\nexec "{PYTHON}" "{script}" "$@"\n', encoding="utf-8")
        wrapper.chmod(0o755)
        return wrapper

    def _queries(self) -> int:
        if not self.calls.is_file():
            return 0
        return len(
            [line for line in self.calls.read_text(encoding="utf-8").splitlines() if line]
        )

    def test_a_fresh_snapshot_declines_an_ordinary_refresh(self) -> None:
        self.assertEqual(self.module._refresh_agy_cache(), 0)
        self.assertEqual(self._queries(), 0)

    def test_force_queries_past_the_snapshot_ttl(self) -> None:
        self.assertEqual(self.module._refresh_agy_cache(force=True), 0)
        self.assertEqual(self._queries(), 1)
        cached = json.loads(self.cache.read_text(encoding="utf-8"))
        groups = {g["name"]: g for g in cached["usage"]["groups"]}
        self.assertEqual(
            groups["Claude and GPT models"]["buckets"][0]["remaining_fraction"], 0.0
        )

    def test_force_also_passes_the_recent_attempt_marker(self) -> None:
        # The attempt marker is the second TTL, and a dispatcher that just hit
        # the limit has to get past both of them.
        Path(self.module.AGY_QUOTA_ATTEMPT).write_text(
            json.dumps({"ts": self.module.time.time()}), encoding="utf-8"
        )
        self.assertEqual(self.module._refresh_agy_cache(force=True), 0)
        self.assertEqual(self._queries(), 1)

    def test_the_command_line_accepts_the_force_flag(self) -> None:
        result = subprocess.run(
            [str(PYTHON), str(QUOTA), "--refresh-agy", "--force"],
            capture_output=True,
            text=True,
            env=os.environ.copy(),
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self._queries(), 1)


if __name__ == "__main__":
    unittest.main()
