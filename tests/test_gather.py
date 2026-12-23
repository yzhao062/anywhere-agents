"""Contract tests for prun's gather.{sh,ps1}.

Validates the result-collector contract in skills/prun/references/state-recovery.md. Key regression:
gather must fire on a result file that already exists + is non-empty + stable
when it starts (a unit that finished BEFORE gather began) -- the prun fix for
the auto-watch startup-snapshot race. Also: empty files are ignored, missing
files time out (exit 2), a FALLBACK first-line header reports FALLBACK and exits
3, and the schema is GATHER-START / LANDED / FALLBACK / TIMEOUT.

bash runs on Linux (Spark/CI); powershell on Windows. bash is skipped on Windows
because Git Bash does not resolve backslash Windows temp paths passed as args.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

# tests/ is on sys.path under `unittest discover -s tests` but not under
# `python -m unittest tests.<module>`, which validate.yml uses for the
# Sentinel redaction smoke. Put it there before the sibling import.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _quiet_spawn  # noqa: E402,F401  installs a windowless spawn default on Windows


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "skills" / "prun" / "scripts"
GATHER_SH = SCRIPTS_DIR / "gather.sh"
GATHER_PS1 = SCRIPTS_DIR / "gather.ps1"

BASH = shutil.which("bash")
PS_SHELL = shutil.which("pwsh") or shutil.which("powershell")


def _temp_dir():
    if sys.version_info >= (3, 10):
        return tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    return tempfile.TemporaryDirectory()


def _has_line(lines, kind, path):
    """True when a `<kind> <abs-path>` line names this file.

    Compares the prefix and the file name only: on Windows, Resolve-Path and
    Path.resolve() can spell the same temp directory differently.
    """
    return any(line.startswith(kind + " ") and line.rstrip().endswith(path.name)
               for line in lines)


class _GatherContractMixin:
    SHELL_KIND: str = ""

    def _run_gather(self, files, timeout_s="6", poll="1", window="0",
                    proc_timeout=30.0):
        if self.SHELL_KIND == "bash":
            cmd = [BASH, str(GATHER_SH)] + [str(f) for f in files]
        else:
            cmd = [PS_SHELL, "-NoProfile", "-ExecutionPolicy", "Bypass",
                   "-File", str(GATHER_PS1)] + [str(f) for f in files]
        env = os.environ.copy()
        env["AGENT_CONFIG_GATHER_TIMEOUT"] = timeout_s
        env["PRUN_GATHER_POLL"] = poll
        env["PRUN_GATHER_STABLE_WINDOW"] = window
        return subprocess.run(cmd, capture_output=True, text=True, env=env,
                              check=False, timeout=proc_timeout)

    def test_live_attempt_with_unconfirmed_result_keeps_waiting(self) -> None:
        with _temp_dir() as td:
            state = Path(td)
            result = state / "draft.md"
            result.write_text("partial")
            (state / "result-file").write_bytes(f"{result}\n".encode())
            (state / "dispatch-pid").write_text(str(os.getpid()))
            r = self._run_gather([state], timeout_s="2")
            self.assertEqual(r.returncode, 2, r.stdout)
            self.assertIn("TIMEOUT remaining=1", r.stdout)

    def test_live_attempt_before_result_path_keeps_waiting(self) -> None:
        with _temp_dir() as td:
            state = Path(td)
            (state / "dispatch-pid").write_text(str(os.getpid()))
            r = self._run_gather([state], timeout_s="2")
            self.assertEqual(r.returncode, 2, r.stdout)
            self.assertIn("TIMEOUT remaining=1", r.stdout)

    def test_missing_result_path_does_not_hide_exit(self) -> None:
        with _temp_dir() as td:
            zero, error = Path(td) / "zero", Path(td) / "error"
            zero.mkdir()
            error.mkdir()
            (zero / "dispatch-exit").write_bytes(b"0\n")
            (error / "dispatch-exit").write_bytes(b"70\n")
            (error / "result-file").touch()
            r = self._run_gather([zero, error])
            self.assertEqual(r.returncode, 3, r.stdout)
            for state in (zero, error):
                self.assertTrue(_has_line(r.stdout.splitlines(), "FAILED", state), r.stdout)

    def test_terminal_failures_do_not_wait_for_quiet_files(self) -> None:
        with _temp_dir() as td:
            states = []
            for label in ("FAILED", "UNVERIFIED", "FALLBACK"):
                state = Path(td) / label
                state.mkdir()
                states.append(state)
                result = state / f"{label}.md"
                result.write_text("# u result (FALLBACK, missing)\n" if label == "FALLBACK" else "partial")
                (state / "result-file").write_bytes(f"{result}\n".encode())
                if label != "UNVERIFIED":
                    (state / "dispatch-exit").write_bytes(b"70\n")
            r = self._run_gather(states, timeout_s="2", window="60")
            self.assertEqual(r.returncode, 3, r.stdout)
            for state in states:
                self.assertTrue(_has_line(r.stdout.splitlines(), state.name, state / f"{state.name}.md"), r.stdout)

    def test_gather_by_attempt_uses_exit_evidence(self) -> None:
        with _temp_dir() as td:
            states = []
            files = {}
            for name, code in (("partial", 70), ("legacy", None), ("success", 0),
                               ("bad", "0\n70"), ("lost", 0)):
                state = Path(td) / name
                state.mkdir()
                states.append(state)
                result = Path(td) / f"{name}.md"
                files[name] = result
                if name != "lost":
                    result.write_text("result\n", encoding="utf-8")
                (state / "result-file").write_bytes(f"{result}\n".encode())
                if code is not None:
                    (state / "dispatch-exit").write_bytes(f"{code}\n".encode())
            r = self._run_gather(states)
            self.assertEqual(r.returncode, 3, r.stdout)
            lines = r.stdout.splitlines()
            for name, label in (("partial", "FAILED"), ("bad", "FAILED"), ("legacy", "UNVERIFIED"),
                                ("success", "DONE"), ("lost", "FAILED")):
                self.assertTrue(_has_line(lines, label, files[name]), r.stdout)

    def test_fires_on_preexisting_complete_file(self) -> None:
        # B1 regression: file exists with content before gather starts.
        with _temp_dir() as td:
            f = Path(td) / "r.md"
            f.write_text("# result\nConclusion: done\n", encoding="utf-8")
            r = self._run_gather([f])
            self.assertEqual(r.returncode, 0,
                             f"must collect a pre-existing complete file\n{r.stdout}\n{r.stderr}")
            self.assertIn("LANDED", r.stdout)

    def test_multiple_files_all_fire(self) -> None:
        with _temp_dir() as td:
            f1 = Path(td) / "a.md"; f1.write_text("a\n", encoding="utf-8")
            f2 = Path(td) / "b.md"; f2.write_text("b\n", encoding="utf-8")
            r = self._run_gather([f1, f2])
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.count("LANDED"), 2,
                             f"both files must report LANDED:\n{r.stdout}")

    def test_empty_file_is_not_landed(self) -> None:
        # Non-empty requirement: an empty (touched) file must not fire -> timeout.
        with _temp_dir() as td:
            f = Path(td) / "empty.md"
            f.write_text("", encoding="utf-8")
            r = self._run_gather([f], timeout_s="3")
            self.assertEqual(r.returncode, 2, f"empty file must not land:\n{r.stdout}")
            self.assertIn("TIMEOUT", r.stdout)

    def test_missing_file_times_out(self) -> None:
        with _temp_dir() as td:
            f = Path(td) / "never.md"
            r = self._run_gather([f], timeout_s="3")
            self.assertEqual(r.returncode, 2, r.stdout)
            self.assertIn("TIMEOUT remaining=1", r.stdout)

    def test_no_args_exits_two(self) -> None:
        r = self._run_gather([])
        self.assertEqual(r.returncode, 2, r.stderr)

    def test_quiet_window_is_honored(self) -> None:
        # With a nonzero stable window, gather must WAIT the window before firing
        # rather than fire instantly (as window=0 would). This exercises the real
        # quiet-window code path that the other tests (window=0) skip, so a
        # regression that ignored the window is caught. Deterministic: the file is
        # written once (fixed mtime), no mid-window-write race.
        with _temp_dir() as td:
            f = Path(td) / "r.md"
            f.write_text("body\n", encoding="utf-8")
            start = time.monotonic()
            r = self._run_gather([f], timeout_s="30", poll="1", window="4",
                                 proc_timeout=40)
            elapsed = time.monotonic() - start
            self.assertEqual(r.returncode, 0, f"{r.stdout}\n{r.stderr}")
            self.assertIn("LANDED", r.stdout)
            # window=4 -> LANDED only after the file has been quiet ~4s; window=0
            # would have fired in well under 1s.
            self.assertGreaterEqual(
                elapsed, 3.0,
                f"gather fired in {elapsed:.1f}s; the quiet window was not honored",
            )

    def test_start_line_schema(self) -> None:
        with _temp_dir() as td:
            f = Path(td) / "r.md"; f.write_text("x\n", encoding="utf-8")
            r = self._run_gather([f])
            self.assertTrue(r.stdout.startswith("GATHER-START count=1 timeout="),
                            f"first line schema:\n{r.stdout}")

    def test_fallback_result_reports_fallback_and_exits_three(self) -> None:
        with _temp_dir() as td:
            f = Path(td) / "u1.md"
            f.write_text("# u1 result (FALLBACK, Agy wrote no final result)\nbody\n",
                         encoding="utf-8")
            r = self._run_gather([f])
            self.assertEqual(r.returncode, 3, f"{r.stdout}\n{r.stderr}")
            lines = r.stdout.splitlines()
            self.assertTrue(_has_line(lines, "FALLBACK", f), r.stdout)
            self.assertFalse(any(line.startswith("LANDED ") for line in lines), r.stdout)

    def test_mixed_done_and_fallback_exits_three(self) -> None:
        with _temp_dir() as td:
            f_ok = Path(td) / "u1.md"
            f_ok.write_text("# u1 result\nConclusion: ok\n", encoding="utf-8")
            f_fb = Path(td) / "u2.md"
            f_fb.write_text("# u2 result (FALLBACK, Agy wrote no final result)\n",
                            encoding="utf-8")
            r = self._run_gather([f_ok, f_fb])
            self.assertEqual(r.returncode, 3, f"{r.stdout}\n{r.stderr}")
            lines = r.stdout.splitlines()
            self.assertTrue(_has_line(lines, "LANDED", f_ok), r.stdout)
            self.assertTrue(_has_line(lines, "FALLBACK", f_fb), r.stdout)
            self.assertEqual(sum(line.startswith("LANDED ") for line in lines), 1, r.stdout)
            self.assertEqual(sum(line.startswith("FALLBACK ") for line in lines), 1, r.stdout)

    def test_fallback_text_on_second_line_is_done(self) -> None:
        with _temp_dir() as td:
            f = Path(td) / "u1.md"
            f.write_text(
                "# u1 result\n# u1 result (FALLBACK, mentioned in body)\n",
                encoding="utf-8",
            )
            r = self._run_gather([f])
            self.assertEqual(r.returncode, 0, f"{r.stdout}\n{r.stderr}")
            lines = r.stdout.splitlines()
            self.assertTrue(_has_line(lines, "LANDED", f), r.stdout)
            self.assertFalse(any(line.startswith("FALLBACK ") for line in lines), r.stdout)


@unittest.skipIf(
    sys.platform.startswith("win"),
    "bash skipped on Windows: Git Bash does not resolve backslash Windows temp "
    "paths passed as args. CI Linux + Spark cover this lane.",
)
@unittest.skipUnless(BASH, "bash not on PATH")
class GatherBashTests(_GatherContractMixin, unittest.TestCase):
    SHELL_KIND = "bash"


@unittest.skipUnless(
    PS_SHELL and sys.platform.startswith("win"),
    "PowerShell gather tests are Windows-only.",
)
class GatherPowerShellTests(_GatherContractMixin, unittest.TestCase):
    SHELL_KIND = "powershell"


class GatherScriptsTracked(unittest.TestCase):
    def test_sh_exists(self) -> None:
        self.assertTrue(GATHER_SH.exists(), f"missing: {GATHER_SH}")

    def test_ps1_exists(self) -> None:
        self.assertTrue(GATHER_PS1.exists(), f"missing: {GATHER_PS1}")


if __name__ == "__main__":
    unittest.main()
