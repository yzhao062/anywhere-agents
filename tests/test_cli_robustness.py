"""Tests for v0.5.8 Item 2: generator fallback on compose abort.

Covers:
- composer success → behavior unchanged (generator still runs; no recovery msg)
- composer failure (non-zero rc) → generator still runs; rc preserved; recovery
  message printed to stderr
- generator error does not suppress the composer's original rc
- bootstrap.ps1 rc preservation (BootstrapScriptRcPreservationTests)
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
import uuid
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch, call, MagicMock

# tests/ is on sys.path under `unittest discover -s tests` but not under
# `python -m unittest tests.<module>`, which validate.yml uses for the
# Sentinel redaction smoke. Put it there before the sibling import.
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _quiet_spawn  # noqa: E402,F401  installs a windowless spawn default on Windows
from _isolated_cwd import enter_isolated_cwd, leave_isolated_cwd  # noqa: E402
from test_bootstrap_fetch import Consumer  # noqa: E402
from test_bootstrap_preflight import SUBPROCESS_TIMEOUT  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages" / "pypi"))
sys.path.insert(0, str(ROOT / "scripts"))

from anywhere_agents import cli  # noqa: E402


def setUpModule() -> None:
    # `_bootstrap_main` creates a relative `.agent-config/`, which a patched
    # `Path.cwd` does not redirect, so no test here may run from the caller's.
    enter_isolated_cwd()


def tearDownModule() -> None:
    leave_isolated_cwd()


def _make_project(tmp: str) -> Path:
    """Return a minimal bootstrapped project directory."""
    project = Path(tmp)
    # Minimal .agent-config/repo/scripts/compose_packs.py presence
    repo_scripts = project / ".agent-config" / "repo" / "scripts"
    repo_scripts.mkdir(parents=True)
    (repo_scripts / "compose_packs.py").write_text("# stub")
    (repo_scripts / "generate_agent_configs.py").write_text("# stub")
    return project


def _offline_env(base: Path) -> dict[str, str]:
    """An environment with a temporary home and no route to the network."""
    home = base / "home"
    home.mkdir(exist_ok=True)
    env = {
        key: value for key, value in os.environ.items()
        if not key.upper().startswith(
            ("GIT_", "AGENT_", "ANYWHERE_AGENTS_", "CODEX_", "GROK_"))
    }
    proxies = ["HTTP_PROXY", "HTTPS_PROXY"]
    if os.name != "nt":  # Windows names are case-insensitive
        proxies += ["http_proxy", "https_proxy"]
    env.update(dict.fromkeys(proxies, "http://127.0.0.1:9"))
    env.pop("NO_PROXY", None)
    env.pop("no_proxy", None)
    env.update(
        HOME=str(home),
        USERPROFILE=str(home),
        APPDATA=str(home / "AppData" / "Roaming"),
        XDG_CONFIG_HOME=str(home / ".config"),
        GIT_CONFIG_NOSYSTEM="1",
        GIT_ALLOW_PROTOCOL="file",
        ANYWHERE_AGENTS_PYTHON=sys.executable,
        ANYWHERE_AGENTS_CODEX_AUTO_UPDATE="off",
        ANYWHERE_AGENTS_GROK_AUTO_UPDATE="off",
        AGENT_MODELS_SYNC="off",
        PYTHONDONTWRITEBYTECODE="1",
        PIP_NO_INDEX="1",
    )
    return env


def _make_offline_project(
    tmp: str, composer_rc: int
) -> tuple[Path, Path, dict[str, str]]:
    """Use the same offline Git origin and isolated home as both fetch suites."""
    consumer = Consumer(Path(tmp).resolve(), "bash", None)
    scripts = consumer.upstream / "scripts"
    (scripts / "compose_packs.py").write_text(f"raise SystemExit({composer_rc})\n", encoding="utf-8")
    (scripts / "generate_agent_configs.py").write_text(
        "from pathlib import Path\nPath('.generator_ran').touch()\n", encoding="utf-8")
    consumer.publish("stub composer and generator")
    root = consumer.work
    consumer.git("clone", "-q", consumer.upstream.as_uri(), str(root / ".agent-config/repo"))
    env = dict(consumer.env, AGENT_CONFIG_UPSTREAM="example/repo", GIT_ALLOW_PROTOCOL="file",
               PATH=os.environ["PATH"])
    return root, root / ".generator_ran", env


def _shell_run(root: Path, rc: int, compose: str = "failed"):
    """A stand-in for ``subprocess.run`` that records what a bootstrap would."""
    def run(cmd, **kwargs):
        (root / ".agent-config" / "last-run.json").write_text(
            json.dumps({
                "run_id": uuid.uuid4().hex,
                "steps": [{"phase": "compose", "status": compose}],
            }),
            encoding="utf-8",
        )
        return MagicMock(returncode=rc)
    return run


class TestInvokeComposerWithGenFallback(unittest.TestCase):
    """Unit tests for _invoke_composer_with_gen_fallback."""

    def test_composer_success_generator_runs(self) -> None:
        """rc=0 path: generator still runs; returns 0."""
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_project(tmp)
            gen_calls: list[list[str]] = []

            def fake_run(cmd, **kwargs):
                m = MagicMock()
                if "compose_packs" in " ".join(cmd):
                    m.returncode = 0
                elif "generate_agent_configs" in " ".join(cmd):
                    gen_calls.append(cmd)
                    m.returncode = 0
                else:
                    m.returncode = 0
                return m

            with patch("subprocess.run", side_effect=fake_run):
                rc = cli._invoke_composer_with_gen_fallback(project)

        self.assertEqual(rc, 0)
        self.assertEqual(len(gen_calls), 1, "generator should run exactly once on success")

    def test_composer_failure_generator_still_runs(self) -> None:
        """rc!=0 path: generator still runs; original rc preserved."""
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_project(tmp)
            gen_calls: list[list[str]] = []

            def fake_run(cmd, **kwargs):
                m = MagicMock()
                if "compose_packs" in " ".join(cmd):
                    m.returncode = 1
                elif "generate_agent_configs" in " ".join(cmd):
                    gen_calls.append(cmd)
                    m.returncode = 0
                else:
                    m.returncode = 0
                return m

            err_buf = io.StringIO()
            with patch("subprocess.run", side_effect=fake_run):
                with redirect_stderr(err_buf):
                    rc = cli._invoke_composer_with_gen_fallback(project)

        self.assertEqual(rc, 1, "composer rc must be preserved")
        self.assertEqual(len(gen_calls), 1, "generator must run even after composer failure")
        err_out = err_buf.getvalue()
        self.assertIn("pack composition did not complete", err_out,
                      "recovery message should appear on stderr")

    def test_composer_failure_rc_preserved_over_generator_success(self) -> None:
        """Generator success must not convert composer rc=2 into rc=0."""
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_project(tmp)

            def fake_run(cmd, **kwargs):
                m = MagicMock()
                if "compose_packs" in " ".join(cmd):
                    m.returncode = 2
                else:
                    m.returncode = 0
                return m

            with patch("subprocess.run", side_effect=fake_run):
                rc = cli._invoke_composer_with_gen_fallback(project)

        self.assertEqual(rc, 2)

    def test_generator_failure_does_not_mask_composer_success(self) -> None:
        """If generator fails but composer succeeded, return 0 (composer rc)."""
        with tempfile.TemporaryDirectory() as tmp:
            project = _make_project(tmp)

            def fake_run(cmd, **kwargs):
                m = MagicMock()
                if "compose_packs" in " ".join(cmd):
                    m.returncode = 0
                else:
                    # generator fails
                    m.returncode = 3
                return m

            with patch("subprocess.run", side_effect=fake_run):
                rc = cli._invoke_composer_with_gen_fallback(project)

        self.assertEqual(rc, 0)

    def test_no_generator_script_does_not_crash(self) -> None:
        """If generate_agent_configs.py is absent, fallback returns composer rc silently."""
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            # Only compose_packs.py present, no generator
            repo_scripts = project / ".agent-config" / "repo" / "scripts"
            repo_scripts.mkdir(parents=True)
            (repo_scripts / "compose_packs.py").write_text("# stub")

            def fake_run(cmd, **kwargs):
                m = MagicMock()
                m.returncode = 0
                return m

            with patch("subprocess.run", side_effect=fake_run):
                rc = cli._invoke_composer_with_gen_fallback(project)

        self.assertEqual(rc, 0)

    def test_pack_add_callsite_uses_gen_fallback(self) -> None:
        """_pack_add_v0_5 in-project path calls _invoke_composer_with_gen_fallback, not _invoke_composer."""
        import inspect
        src = inspect.getsource(cli._pack_add_v0_5)
        # The step-4c composer call must now go through the fallback wrapper.
        self.assertIn("_invoke_composer_with_gen_fallback", src,
                      "_pack_add_v0_5 must use _invoke_composer_with_gen_fallback")

    def test_pack_update_callsite_uses_gen_fallback(self) -> None:
        """_pack_update_v0_5 calls _invoke_composer_with_gen_fallback."""
        import inspect
        src = inspect.getsource(cli._pack_update)
        self.assertIn("_invoke_composer_with_gen_fallback", src,
                      "_pack_update must use _invoke_composer_with_gen_fallback")


class BootstrapScriptRcPreservationTests(unittest.TestCase):
    """Script-level tests for bootstrap.ps1 exit-code preservation.

    Verifies that when the composer exits with a non-1 exit code (e.g. 7),
    bootstrap.ps1 preserves that exact code as the script's own exit code,
    AND still runs the generator script before exiting.

    The project scaffold comes from ``_make_offline_project``: a cache cloned
    from an offline origin, a temporary home, and stub composer and generator.

    Each test is skipped gracefully when pwsh/powershell is not on PATH.
    """

    @classmethod
    def _find_powershell(cls) -> str | None:
        """Return the first usable PowerShell executable name, or None."""
        for exe in ("pwsh", "powershell"):
            if shutil.which(exe):
                return exe
        return None

    def test_ps1_preserves_composer_exit_and_runs_generator(self) -> None:
        ps = self._find_powershell()
        if ps is None:
            self.skipTest("PowerShell not available on PATH")
        for code in (0, 7):
            with self.subTest(code=code), tempfile.TemporaryDirectory() as tmp:
                root, sentinel, env = _make_offline_project(tmp, composer_rc=code)
                result = subprocess.run(
                    [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                     str(ROOT / "bootstrap/bootstrap.ps1")],
                    cwd=root, env=env, capture_output=True, text=True, timeout=SUBPROCESS_TIMEOUT,
                )
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                self.assertTrue(sentinel.is_file(), result.stdout + result.stderr)


class BootstrapMainFallThroughTests(unittest.TestCase):
    """v0.5.8: Gap A — _bootstrap_main falls through to wheel-side recovery
    when bootstrap.sh exits non-zero.

    The pre-fix behavior was: rc != 0 → early return, never reaching the
    post-bootstrap reconcile (pack verify --fix --yes).  The fix makes the
    reconcile always run.
    """

    # Minimal project scaffold used across tests.
    def _make_bootstrap_project(self, tmp: str) -> Path:
        root = Path(tmp)
        (root / ".agent-config").mkdir(parents=True, exist_ok=True)
        return root

    def test_bootstrap_failure_falls_through_to_wheel_recovery(self) -> None:
        """Gap A: bootstrap.sh rc=1 → reconcile runs → rc=0 (recovery succeeded).

        Mock: choose_script returns a fake script name; urllib retrieves OK;
        subprocess records a failed composition and returns rc=1; main(pack verify --fix --yes)
        returns 0 (recovery succeeded).  _bootstrap_main must return 0 and log
        a recovery message.

        The evidence check requires .agent-config/repo/scripts/compose_packs.py
        to exist before crediting recovery, so we create it here to simulate a
        successful clone.
        """
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bootstrap_project(tmp)
            # Create the clone sentinel so the evidence check credits recovery.
            sentinel = root / ".agent-config" / "repo" / "scripts" / "compose_packs.py"
            sentinel.parent.mkdir(parents=True, exist_ok=True)
            sentinel.write_text("# stub\n")
            log_lines: list[str] = []

            with patch("anywhere_agents.cli.choose_script", return_value=("bootstrap.sh", ["bash"])), \
                 patch("anywhere_agents.cli.bootstrap_url", return_value="http://fake/bootstrap.sh"), \
                 patch("urllib.request.urlretrieve"), \
                 patch("subprocess.run", side_effect=_shell_run(root, 1)), \
                 patch("anywhere_agents.cli.main", return_value=0) as mock_main, \
                 patch("anywhere_agents.cli.log", side_effect=lambda msg: log_lines.append(msg)), \
                 patch("pathlib.Path.cwd", return_value=root):
                rc = cli._bootstrap_main([])

            self.assertEqual(rc, 0, "_bootstrap_main must return 0 when wheel-side recovery succeeds.")
            mock_main.assert_called_once()
            call_args = mock_main.call_args[0][0]
            self.assertIn("pack", call_args)
            self.assertIn("verify", call_args)
            self.assertIn("--fix", call_args)
            # Recovery message must be logged.
            recovery_logged = any(
                "recovery" in line.lower() or "wheel" in line.lower()
                for line in log_lines
            )
            self.assertTrue(
                recovery_logged,
                f"Expected a wheel-recovery log line; got: {log_lines}",
            )

    def test_bootstrap_failure_with_recovery_failure_preserves_bootstrap_rc(self) -> None:
        """Gap A: bootstrap.sh rc=1, reconcile rc=2 → _bootstrap_main returns 1.

        The original bootstrap failure category (rc=1) is preserved, not the
        reconcile's rc (2).
        """
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bootstrap_project(tmp)
            log_lines: list[str] = []

            with patch("anywhere_agents.cli.choose_script", return_value=("bootstrap.sh", ["bash"])), \
                 patch("anywhere_agents.cli.bootstrap_url", return_value="http://fake/bootstrap.sh"), \
                 patch("urllib.request.urlretrieve"), \
                 patch("subprocess.run", side_effect=_shell_run(root, 1)), \
                 patch("anywhere_agents.cli.main", return_value=2), \
                 patch("anywhere_agents.cli.log", side_effect=lambda msg: log_lines.append(msg)), \
                 patch("pathlib.Path.cwd", return_value=root):
                rc = cli._bootstrap_main([])

            self.assertEqual(
                rc, 1,
                "_bootstrap_main must return the bootstrap rc (1) when both bootstrap and "
                f"recovery fail, not the recovery rc (2). Got rc={rc}.",
            )
            # Both failures must be logged.
            all_log = "\n".join(log_lines)
            self.assertIn("1", all_log, "Bootstrap rc=1 must appear in log output.")

    def test_bootstrap_success_runs_reconcile_as_today(self) -> None:
        """Gap A: bootstrap.sh rc=0 → reconcile still runs (existing behavior preserved)."""
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bootstrap_project(tmp)

            with patch("anywhere_agents.cli.choose_script", return_value=("bootstrap.sh", ["bash"])), \
                 patch("anywhere_agents.cli.bootstrap_url", return_value="http://fake/bootstrap.sh"), \
                 patch("urllib.request.urlretrieve"), \
                 patch("subprocess.run", return_value=MagicMock(returncode=0)), \
                 patch("anywhere_agents.cli.main", return_value=0) as mock_main, \
                 patch("anywhere_agents.cli.log"), \
                 patch("pathlib.Path.cwd", return_value=root):
                rc = cli._bootstrap_main([])

            self.assertEqual(rc, 0)
            mock_main.assert_called_once()

    def test_bootstrap_success_with_reconcile_failure_preserves_reconcile_rc(self) -> None:
        """Gap A rc-matrix: bootstrap.sh rc=0, reconcile rc=2 → returns 2.

        When bootstrap succeeds but the post-bootstrap reconcile fails, the
        reconcile rc is returned with a warning.  This is the existing semantics
        (bootstrap_rc == 0 path), and this test pins the one previously untested
        quadrant of the rc matrix.
        """
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bootstrap_project(tmp)
            log_lines: list[str] = []

            with patch("anywhere_agents.cli.choose_script", return_value=("bootstrap.sh", ["bash"])), \
                 patch("anywhere_agents.cli.bootstrap_url", return_value="http://fake/bootstrap.sh"), \
                 patch("urllib.request.urlretrieve"), \
                 patch("subprocess.run", return_value=MagicMock(returncode=0)), \
                 patch("anywhere_agents.cli.main", return_value=2), \
                 patch("anywhere_agents.cli.log", side_effect=lambda msg: log_lines.append(msg)), \
                 patch("pathlib.Path.cwd", return_value=root):
                rc = cli._bootstrap_main([])

            self.assertEqual(
                rc, 2,
                f"Must return reconcile rc=2 when bootstrap succeeds but reconcile fails. Got rc={rc}.",
            )
            # A warning about the reconcile failure must be logged.
            warning_logged = any(
                "reconcile" in line.lower() or "verify" in line.lower()
                for line in log_lines
            )
            self.assertTrue(
                warning_logged,
                f"Expected a reconcile-failure warning in logs; got: {log_lines}",
            )

    def test_bootstrap_failure_with_no_clone_preserves_bootstrap_rc(self) -> None:
        """Regression: bootstrap rc=7, rule_packs=[], no user config, no clone.

        When the bootstrap subprocess exits non-zero and the project has no
        .agent-config/repo/ (reconcile returns 0 from the "nothing to repair"
        branch), _bootstrap_main must return the original bootstrap rc (7),
        not 0.  Crediting "recovery" without a project clone is a false success.

        Scenario: valid opt-out project (rule_packs: []), no user config, no
        .agent-config/repo/.  Mock bootstrap subprocess rc=7; reconcile returns 0
        (nothing to repair).  Expected: _bootstrap_main returns 7.
        """
        with tempfile.TemporaryDirectory() as tmp:
            root = self._make_bootstrap_project(tmp)
            # No .agent-config/repo/ created — simulates a failed clone.
            log_lines: list[str] = []

            with patch("anywhere_agents.cli.choose_script", return_value=("bootstrap.sh", ["bash"])), \
                 patch("anywhere_agents.cli.bootstrap_url", return_value="http://fake/bootstrap.sh"), \
                 patch("urllib.request.urlretrieve"), \
                 patch("subprocess.run", side_effect=_shell_run(root, 7)), \
                 patch("anywhere_agents.cli.main", return_value=0), \
                 patch("anywhere_agents.cli.log", side_effect=lambda msg: log_lines.append(msg)), \
                 patch("pathlib.Path.cwd", return_value=root):
                rc = cli._bootstrap_main([])

            self.assertEqual(
                rc, 7,
                f"_bootstrap_main must preserve bootstrap rc=7 when no project clone exists. Got rc={rc}.\n"
                f"Logs: {log_lines}",
            )
            # The log must explain that no clone was found.
            clone_absent_logged = any(
                "clone" in line.lower() or "absent" in line.lower() or "preserving" in line.lower()
                for line in log_lines
            )
            self.assertTrue(
                clone_absent_logged,
                f"Expected a 'no clone / preserving rc' log line; got: {log_lines}",
            )


class BootstrapMainShellFailureTests(unittest.TestCase):
    """Which shell failures the heal pass may turn into success.

    The real bootstrap script runs through ``_bootstrap_main``; only the
    download and the heal pass are stand-ins.
    """

    RUNNER = textwrap.dedent("""\
        import shutil, sys, urllib.request
        from pathlib import Path
        sys.path.insert(0, sys.argv[1])
        from anywhere_agents import cli
        source = Path(sys.argv[2])
        urllib.request.urlretrieve = lambda url, dest: shutil.copyfile(
            source / Path(dest).name, dest)
        if "--real-heal" not in sys.argv:
            cli.main = lambda argv: print("HEAL-PASS") or 0
        sys.exit(cli._bootstrap_main([]))
    """)

    def _run(self, root: Path, env: dict[str, str], *options: str):
        return subprocess.run(
            [sys.executable, "-c", self.RUNNER,
             str(ROOT / "packages" / "pypi"), str(ROOT / "bootstrap"), *options],
            cwd=str(root), env=env, capture_output=True, text=True,
            timeout=SUBPROCESS_TIMEOUT,
        )

    def _assert_propagated(self, result, root: Path) -> None:
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        self.assertNotIn("HEAL-PASS", result.stdout)
        self.assertNotIn("recovery succeeded", result.stderr)
        self.assertEqual(
            (root / "AGENTS.md").read_text(encoding="utf-8"), "# newer rules\n")

    def test_fetch_failure_is_returned_without_a_heal_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, _sentinel, env = _make_offline_project(tmp, composer_rc=0)
            (root / "AGENTS.md").write_text("# newer rules\n", encoding="utf-8")
            (root.parent / "upstream").rename(root.parent / "unreachable.git")
            result = self._run(root, env)
            self.assertIn("fetch failed: git pull", result.stderr)
            self._assert_propagated(result, root)

    @unittest.skipIf(os.name == "nt", "the git stand-in is a POSIX script")
    def test_too_old_git_is_returned_without_a_heal_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, _sentinel, env = _make_offline_project(tmp, composer_rc=0)
            (root / "AGENTS.md").write_text("# newer rules\n", encoding="utf-8")
            stubs = root.parent / "stubs"
            stubs.mkdir(exist_ok=True)
            (stubs / "git").write_text(
                "#!/bin/sh\necho 'git version 2.20.0'\n", encoding="utf-8")
            (stubs / "git").chmod(0o755)
            env["PATH"] = str(stubs) + os.pathsep + env["PATH"]
            result = self._run(root, env)
            self.assertIn("too old", result.stderr)
            self._assert_propagated(result, root)

    @unittest.skipUnless(os.name == "posix", "POSIX signals")
    def test_killed_bootstrap_returns_shell_signal_status(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with patch("urllib.request.urlretrieve"), \
                 patch("subprocess.run", return_value=MagicMock(returncode=-15)), \
                 patch("anywhere_agents.cli.main") as heal, \
                 patch("anywhere_agents.cli._render_banner_report"), \
                 patch("pathlib.Path.cwd", return_value=root):
                self.assertEqual(cli._bootstrap_main([]), 143)
                heal.assert_not_called()

    def test_generator_only_does_not_heal_a_failed_composition(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, _, env = _make_offline_project(tmp, composer_rc=7)
            (root / "agent-config.yaml").write_text("packs: []\n", encoding="utf-8")
            (root / "AGENTS.md").write_text("# old rules\n", encoding="utf-8")
            env.pop("PYTHONPATH", None)  # The wheel needs real PyYAML.
            result = self._run(root, env, "--real-heal")
            self.assertEqual(result.returncode, 7, result.stdout + result.stderr)
            self.assertIn("was not repaired", result.stderr)
            self.assertNotIn("recovery succeeded", result.stderr)

    def test_composer_failure_still_reaches_the_heal_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root, _sentinel, env = _make_offline_project(tmp, composer_rc=7)
            result = self._run(root, env)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("HEAL-PASS", result.stdout)

    def test_only_a_composition_failed_by_this_run_is_recoverable(self) -> None:
        stale = json.dumps({
            "run_id": "earlier",
            "steps": [{"phase": "compose", "status": "failed"}],
        })
        cases = {
            "no record from this run": lambda root: (
                lambda cmd, **kw: MagicMock(returncode=1)),
            "a later step failed": lambda root: _shell_run(root, 1, compose="ok"),
        }
        for label, shell in cases.items():
            with self.subTest(label), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                (root / ".agent-config").mkdir()
                (root / ".agent-config" / "last-run.json").write_text(
                    stale, encoding="utf-8")
                (root / "AGENTS.md").write_text("# rules\n", encoding="utf-8")
                with patch("anywhere_agents.cli.choose_script",
                           return_value=("bootstrap.sh", ["bash"])), \
                     patch("urllib.request.urlretrieve"), \
                     patch("subprocess.run", side_effect=shell(root)), \
                     patch("anywhere_agents.cli.main") as heal, \
                     patch("anywhere_agents.cli.log"), \
                     patch("anywhere_agents.cli._render_banner_report"), \
                     patch("pathlib.Path.cwd", return_value=root):
                    rc = cli._bootstrap_main([])
                self.assertEqual(rc, 1)
                heal.assert_not_called()


class OfflineRepairTests(unittest.TestCase):
    """A direct ``pack verify --fix`` runs no shell bootstrap and keeps working
    offline from the project's rule-pack cache."""

    def _fix_offline(self, tmp: str, *, cached: bool, encoding: str):
        base = Path(tmp).resolve()
        root = base / "project"
        config = root / ".agent-config"
        (config / "repo" / "scripts").mkdir(parents=True)
        (config / "repo" / "scripts" / "compose_packs.py").write_text(
            "# stub\n", encoding="utf-8")
        (config / "AGENTS.md").write_text("# upstream rules\n", encoding="utf-8")
        if cached:
            ref = cli._bundled_default_for_name("agent-style")["source"]["ref"]
            body = b"# cached writing rules\n"
            entry = config / "rule-packs" / f"agent-style-{ref}.md"
            entry.parent.mkdir()
            entry.write_bytes(body)
            entry.with_name(entry.name + ".sha256").write_text(
                hashlib.sha256(body).hexdigest(), encoding="utf-8")
        env = _offline_env(base)
        env["PYTHONPATH"] = str(ROOT / "packages" / "pypi")
        env["PYTHONIOENCODING"] = encoding + ":strict"
        result = subprocess.run(
            [sys.executable, "-m", "anywhere_agents.cli",
             "pack", "verify", "--fix", "--yes"],
            cwd=str(root), env=env, capture_output=True, encoding=encoding,
            timeout=SUBPROCESS_TIMEOUT,
        )
        return root, result

    def test_cached_rule_pack_deploys_offline(self) -> None:
        for encoding in ("utf-8", "cp1252"):
            with self.subTest(encoding=encoding), tempfile.TemporaryDirectory() as tmp:
                root, result = self._fix_offline(tmp, cached=True, encoding=encoding)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn("using cached", result.stderr)
                self.assertIn("missing", result.stdout)
                self.assertIn(
                    "# cached writing rules",
                    (root / "AGENTS.md").read_text(encoding="utf-8"))

    def test_missing_cache_fails_offline(self) -> None:
        for encoding in ("utf-8", "cp1252"):
            with self.subTest(encoding=encoding), tempfile.TemporaryDirectory() as tmp:
                root, result = self._fix_offline(tmp, cached=False, encoding=encoding)
                self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertNotIn("Traceback", result.stderr)
                self.assertNotIn("nothing to repair", result.stdout)
                self.assertFalse((root / "AGENTS.md").exists())


class BootstrapMainBannerRenderTests(unittest.TestCase):
    """The wheel re-renders the session banner report after its heal pass.

    The bootstrap script renders when it exits, before ``pack verify --fix``
    can change the pack state, and a project whose clone predates the
    renderer never had a report at all. So ``_bootstrap_main`` renders once
    more through the wheel's own copy, with the exit code it is about to
    return, and a render failure never changes that code.
    """

    def _run_bootstrap_main(self, root: Path, bootstrap_rc: int, fix_rc: int):
        renders: list[tuple[Path, int]] = []
        with patch("anywhere_agents.cli.choose_script", return_value=("bootstrap.sh", ["bash"])), \
             patch("anywhere_agents.cli.bootstrap_url", return_value="http://fake/bootstrap.sh"), \
             patch("urllib.request.urlretrieve"), \
             patch("subprocess.run", side_effect=_shell_run(root, bootstrap_rc)), \
             patch("anywhere_agents.cli.main", return_value=fix_rc), \
             patch("anywhere_agents.cli.log"), \
             patch("anywhere_agents.cli._render_banner_report",
                   side_effect=lambda r, rc: renders.append((r, rc))), \
             patch("pathlib.Path.cwd", return_value=root):
            rc = cli._bootstrap_main([])
        return rc, renders

    def test_renders_once_with_the_final_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".agent-config").mkdir()
            (root / "AGENTS.md").write_text("# composed\n", encoding="utf-8")
            rc, renders = self._run_bootstrap_main(root, bootstrap_rc=0, fix_rc=0)
            self.assertEqual(rc, 0)
            self.assertEqual(renders, [(root, 0)])
            # A failed bootstrap that the heal pass recovered renders with the
            # recovered code; the ledger the script wrote still says what
            # failed, and the renderer reads that.
            rc, renders = self._run_bootstrap_main(root, bootstrap_rc=1, fix_rc=0)
            self.assertEqual(rc, 0)
            self.assertEqual(renders, [(root, 0)])
            rc, renders = self._run_bootstrap_main(root, bootstrap_rc=1, fix_rc=2)
            self.assertEqual(rc, 1)
            self.assertEqual(renders, [(root, 1)])

    def test_render_is_a_subprocess_over_the_bundled_copy(self) -> None:
        """The render runs the wheel's render_banner.py as a subprocess with
        --root and --bootstrap-rc, discards its output, and a raising
        subprocess does not propagate."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            calls: list[list[str]] = []
            with patch("subprocess.run", side_effect=lambda cmd, **kw: calls.append(cmd) or MagicMock(returncode=0)):
                cli._render_banner_report(root, 3)
            self.assertEqual(len(calls), 1)
            cmd = calls[0]
            self.assertEqual(cmd[0], sys.executable)
            self.assertEqual(Path(cmd[1]).name, "render_banner.py")
            self.assertEqual(Path(cmd[1]).parent, cli._bundled_composer_path().parent)
            self.assertEqual(cmd[2:], ["--root", str(root), "--bootstrap-rc", "3"])
            with patch("subprocess.run", side_effect=OSError("no interpreter")), \
                 patch("anywhere_agents.cli.log"):
                cli._render_banner_report(root, 0)  # must not raise

    def test_bundled_renderer_runs_standalone_against_a_consumer_root(self) -> None:
        """The vendored pair works from the wheel directory alone: the
        renderer imports pack_identity beside itself and publishes a report
        whose metadata names the ledger's run_id."""
        renderer = cli._bundled_renderer_path()
        self.assertIsNotNone(renderer, "render_banner.py is not vendored beside the composer")
        self.assertTrue((renderer.parent / "pack_identity.py").exists())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / ".agent-config").mkdir()
            (root / ".agent-config" / "last-run.json").write_text(
                '{"run_id": "wheel-run-1", "completed": true, "last_phase": "generate", "steps": []}',
                encoding="utf-8",
            )
            env = dict(os.environ, HOME=tmp, USERPROFILE=tmp)
            result = subprocess.run(
                [sys.executable, str(renderer), "--root", str(root), "--bootstrap-rc", "0"],
                capture_output=True, text=True, check=False, env=env, timeout=120,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            report = (root / ".agent-config" / "banner.txt").read_text(encoding="utf-8")
            self.assertTrue(report.startswith("<!-- anywhere-agents banner "), report[:80])
            self.assertIn("run_id=wheel-run-1", report.splitlines()[0])
            self.assertEqual(len(report.rstrip("\n").splitlines()), 8)


if __name__ == "__main__":
    unittest.main()
