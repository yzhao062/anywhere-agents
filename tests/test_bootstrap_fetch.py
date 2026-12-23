"""A failed fetch must never read as a successful one, in either entry point.

Offline. Real git talks to a local upstream through a ``url.insteadOf`` rewrite
in the fixture HOME, a wrapper around git fails one chosen operation, and curl
(or ``Invoke-WebRequest``) is a stand-in that fails unless a test says
otherwise. Every run happens in a temporary consumer with a temporary home.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _quiet_spawn  # noqa: E402,F401  installs a windowless spawn default on Windows
import test_bootstrap_preflight as preflight  # noqa: E402  shell discovery


ROOT = Path(__file__).resolve().parents[1]
REAL_GIT = shutil.which("git")
REPO_URL = "https://github.com/example/repo.git"
DEFAULT_URL = "https://github.com/yzhao062/anywhere-agents.git"
# Written by every run, successful or not, so not part of the deployed config.
RUN_REPORTS = (".agent-config/last-run.json", ".agent-config/banner.txt")

GIT_SHIM = """#!/bin/sh
op=''
for a in "$@"; do
  case "$a" in
    clone|pull) op=$a; break ;;
    remote|sparse-checkout) op=$a ;;
    set-url) [ "$op" = remote ] && { op=set-url; break; } ;;
    init|set) [ "$op" = sparse-checkout ] && { op=sparse-$a; break; } ;;
  esac
  last=$a
done
if [ -n "$op" ]; then
  case " ${FAIL_GIT:-} " in
    *" $op "*)
      # A killed clone can leave a half-written destination behind.
      if [ "$op" = clone ]; then for last in "$@"; do :; done; mkdir -p "$last/.git"; fi
      echo "fatal: injected $op failure" >&2
      exit 128 ;;
  esac
fi
exec "$REAL_GIT" "$@"
"""

CURL_SHIM = """#!/bin/sh
echo "$*" >> "$CURL_LOG"
[ "${CURL_RC:-22}" = 0 ] || exit "${CURL_RC:-22}"
[ -n "${NO_DOWNLOAD:-}" ] && exit 0
out=''
prev=''
for a in "$@"; do
  [ "$prev" = -o ] && out=$a
  prev=$a
done
printf '%s' "${CURL_BODY:-}" > "$out"
"""

POWERSHELL_WRAPPER = """function Start-Sleep { param($Seconds)\n  if (-not $env:SKIP_WAIT) { Microsoft.PowerShell.Utility\\Start-Sleep -Seconds $Seconds }\n}
function Invoke-WebRequest {
  param([switch]$UseBasicParsing, [string]$Uri, [string]$OutFile)
  Add-Content -LiteralPath $env:CURL_LOG -Value $Uri
  if ($env:CURL_RC -ne '0') { throw 'injected download failure' }
  if ($env:NO_DOWNLOAD) { return }
  [System.IO.File]::WriteAllText($OutFile, [string]$env:CURL_BODY)
}
function git {
  $op = ''
  foreach ($a in $args) {
    if ($a -ceq 'clone' -or $a -ceq 'pull') { $op = $a; break }
    if ($a -ceq 'remote' -or $a -ceq 'sparse-checkout') { $op = $a; continue }
    if ($op -ceq 'remote' -and $a -ceq 'set-url') { $op = 'set-url'; break }
    if ($op -ceq 'sparse-checkout' -and ($a -ceq 'init' -or $a -ceq 'set')) { $op = "sparse-$a"; break }
  }
  if ($op -and (($env:FAIL_GIT -split ' ') -ccontains $op)) {
    if ($op -ceq 'clone') {
      New-Item -ItemType Directory -Force -Path (Join-Path $args[$args.Count - 1] '.git') | Out-Null
    }
    $global:LASTEXITCODE = 128
    return
  }
  & $env:REAL_GIT @args
}
"""


def _write(path: Path, text: str, *, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    if executable:
        path.chmod(0o755)


class Consumer:
    """One temporary upstream, consumer project and home directory."""

    def __init__(self, tmp: Path, entrypoint: str, shell: str | None, *, root_agents: bool = True):
        self.entrypoint = entrypoint
        self.shell = shell
        self.upstream = tmp / "upstream"
        self.work = tmp / "work"
        self.home = tmp / "home"
        self.stubs = tmp / "stubs"
        self.curl_log = tmp / "curl.log"
        self.work.mkdir()
        self.home.mkdir()
        _write(tmp / "pylib" / "yaml.py", "# stand-in, so no run reaches pip\n")
        _write(self.stubs / "git", GIT_SHIM, executable=True)
        _write(self.stubs / "curl", CURL_SHIM, executable=True)
        _write(tmp / "invoke.ps1", POWERSHELL_WRAPPER
               + "& '%s'\n" % str(ROOT / "bootstrap" / "bootstrap.ps1").replace("'", "''")
               + "if (-not $?) { exit $LASTEXITCODE }\nexit 0\n")
        self.wrapper = tmp / "invoke.ps1"

        env = {
            key: value for key, value in os.environ.items()
            if not key.upper().startswith(("GIT_", "AGENT_", "ANYWHERE_AGENTS_", "CODEX_", "GROK_"))
        }
        # On Windows the shell needs its own tool directories from PATH.
        tail = env.get("PATH", "") if os.name == "nt" else os.pathsep.join(("/usr/bin", "/bin"))
        env.update(
            PATH=os.pathsep.join((str(self.stubs), tail)),
            HOME=str(self.home),
            USERPROFILE=str(self.home),
            APPDATA=str(self.home / "AppData" / "Roaming"),
            XDG_CONFIG_HOME=str(self.home / ".config"),
            GIT_CONFIG_NOSYSTEM="1",
            REAL_GIT=str(REAL_GIT).replace("\\", "/"),
            CURL_LOG=str(self.curl_log).replace("\\", "/"),
            CURL_RC="22",
            ANYWHERE_AGENTS_PYTHON=str(sys.executable).replace("\\", "/"),
            ANYWHERE_AGENTS_CODEX_AUTO_UPDATE="off",
            ANYWHERE_AGENTS_GROK_AUTO_UPDATE="off",
            AGENT_MODELS_SYNC="off",
            PYTHONPATH=str(tmp / "pylib"),
            PYTHONDONTWRITEBYTECODE="1",
            PIP_NO_INDEX="1",
        )
        self.env = env

        uri = self.upstream.as_uri()
        _write(self.home / ".gitconfig",
               "[user]\n\tname = fixture\n\temail = fixture@example.invalid\n"
               "[init]\n\tdefaultBranch = main\n"
               f'[url "{uri}"]\n\tinsteadOf = {REPO_URL}\n\tinsteadOf = {DEFAULT_URL}\n')
        self.upstream.mkdir()
        self.git("init", "-q")
        self.git("config", "uploadpack.allowFilter", "true")
        scripts = self.upstream / "scripts"
        _write(scripts / "compose_packs.py",
               "from pathlib import Path\n"
               "Path('AGENTS.md').write_bytes(b'composed: ' + "
               "Path('.agent-config/AGENTS.md').read_bytes())\n")
        for name in ("render_banner.py", "pack_identity.py"):
            shutil.copy2(ROOT / "scripts" / name, scripts / name)
        for name in ("bootstrap.sh", "bootstrap.ps1"):
            (self.upstream / "bootstrap").mkdir(exist_ok=True)
            shutil.copy2(ROOT / "bootstrap" / name, self.upstream / "bootstrap" / name)
        _write(self.upstream / "skills" / "demo" / "SKILL.md", "demo\n")
        _write(self.upstream / "user" / "keep", "keep\n")
        _write(self.upstream / ".claude" / "commands" / "demo.md", "demo\n")
        self.publish("v1", root_agents=root_agents)

    def git(self, *args: str, cwd: Path | None = None) -> str:
        return subprocess.run(
            [REAL_GIT, *args], cwd=str(cwd or self.upstream), env=self.env, check=True,
            capture_output=True, text=True, timeout=preflight.SUBPROCESS_TIMEOUT,
        ).stdout.strip()

    def publish(self, version: str, *, root_agents: bool = True) -> None:
        if root_agents:
            _write(self.upstream / "AGENTS.md", f"rules {version}\n")
        _write(self.upstream / "scripts" / "guard.py", f"# guard {version}\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", version)

    def start(self, upstream: str | None = "example/repo", **env: str) -> subprocess.Popen:
        run_env = dict(self.env, **env)
        if upstream is not None:
            run_env["AGENT_CONFIG_UPSTREAM"] = upstream
        if self.entrypoint == "bash":
            command = [preflight.BASH, str(ROOT / "bootstrap" / "bootstrap.sh")]
        else:
            command = [self.shell, "-NoProfile", "-NonInteractive",
                       "-ExecutionPolicy", "Bypass", "-File", str(self.wrapper)]
        return subprocess.Popen(
            command, cwd=str(self.work), env=run_env, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )

    @staticmethod
    def finish(process: subprocess.Popen) -> subprocess.CompletedProcess:
        try:
            out, err = process.communicate(timeout=preflight.SUBPROCESS_TIMEOUT)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise
        return subprocess.CompletedProcess(process.args, process.returncode, out, err)

    def run(self, upstream: str | None = "example/repo", **env: str) -> subprocess.CompletedProcess:
        return self.finish(self.start(upstream, **env))

    def read(self, relative: str) -> str:
        return (self.work / relative).read_text(encoding="utf-8-sig")

    def ledger(self) -> dict:
        return json.loads(self.read(".agent-config/last-run.json"))

    def deployed(self, *, without_cache: bool = False) -> dict:
        """Bytes of everything a run deploys, in the project and in the home."""
        found = {}
        for base, label in ((self.work, ""), (self.home / ".claude" / "hooks", "home-hooks/")):
            for path in base.rglob("*"):
                relative = path.relative_to(base).as_posix()
                if not path.is_file() or ".git" in relative.split("/") or relative in RUN_REPORTS:
                    continue
                if without_cache and relative.startswith(".agent-config/repo/"):
                    continue
                found[label + relative] = path.read_bytes()
        return found

    def leftovers(self) -> list:
        config = self.work / ".agent-config"
        return sorted(p.name for p in config.iterdir()
                      if p.name.startswith((".fetch.", "fetch.lock", "last-run.json.")))


class _FetchContract:
    entrypoint = "bash"

    def shell_path(self) -> str | None:
        return None

    def consumer(self, **kwargs) -> Consumer:
        if not REAL_GIT:
            self.skipTest("git not available")
        tmp = Path(tempfile.mkdtemp(prefix="aa-fetch-")).resolve()
        self.addCleanup(shutil.rmtree, tmp, True)
        return Consumer(tmp, self.entrypoint, self.shell_path(), **kwargs)

    def assert_fetched(self, consumer: Consumer, result) -> None:
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        steps = {step["phase"]: step for step in consumer.ledger()["steps"]}
        self.assertEqual(steps["fetch"]["status"], "ok")
        self.assertIs(consumer.ledger()["completed"], True)
        self.assertEqual(consumer.leftovers(), [])

    def assert_fetch_failed(self, consumer: Consumer, result, reason: str, rc: int | None = None) -> None:
        self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
        ledger = consumer.ledger()
        self.assertEqual([s["phase"] for s in ledger["steps"]], ["preflight", "fetch"])
        step = ledger["steps"][-1]
        self.assertEqual(step["status"], "failed")
        self.assertIn(reason, step["reason"])
        if rc is not None:
            self.assertEqual(step["rc"], rc)
        self.assertIs(ledger["completed"], False)
        self.assertEqual(ledger["last_phase"], "fetch")
        self.assertIn("fetch failed", result.stderr)
        self.assertEqual(consumer.leftovers(), [])

    def assert_nothing_deployed(self, consumer: Consumer) -> None:
        self.assertFalse((consumer.work / ".agent-config" / "repo").exists())
        self.assertFalse((consumer.work / ".agent-config" / "AGENTS.md").exists())
        for name in ("AGENTS.md", "CLAUDE.md", ".claude", ".gitignore"):
            self.assertFalse((consumer.work / name).exists(), name)
        self.assertFalse((consumer.home / ".claude").exists())

    # -- success -------------------------------------------------------------

    def test_cold_then_warm_success_takes_agents_md_from_the_checkout(self) -> None:
        consumer = self.consumer()
        for version in ("v1", "v2"):
            if version == "v2":
                consumer.publish(version)
            self.assert_fetched(consumer, consumer.run())
            self.assertEqual(consumer.read(".agent-config/AGENTS.md"), f"rules {version}\n")
            self.assertEqual(consumer.read(".agent-config/repo/AGENTS.md"), f"rules {version}\n")
            self.assertEqual(consumer.read("AGENTS.md"), f"composed: rules {version}\n")
            self.assertEqual(
                (consumer.home / ".claude" / "hooks" / "guard.py").read_text(), f"# guard {version}\n")
        repo = consumer.work / ".agent-config" / "repo"
        self.assertEqual(consumer.git("rev-parse", "--is-shallow-repository", cwd=repo), "true")
        self.assertEqual(consumer.git("config", "core.sparseCheckout", cwd=repo), "true")
        self.assertFalse(consumer.curl_log.exists(), "the raw download was not needed")

    # -- failure -------------------------------------------------------------

    def test_cold_failure_leaves_nothing_behind(self) -> None:
        # curl answers 22 and git answers 128, with no cache at all.
        consumer = self.consumer()
        result = consumer.run(FAIL_GIT="clone")
        self.assert_fetch_failed(consumer, result, "git clone", 128)
        self.assert_nothing_deployed(consumer)

    def test_refused_settings_merge_records_only_the_affected_phase(self) -> None:
        for shared, failed, rc in ((".claude", "project_files", 1), ("user", "user_files", 0)):
            with self.subTest(failed=failed):
                consumer = self.consumer()
                shutil.copy2(ROOT / "scripts" / "merge_settings.py", consumer.upstream / "scripts")
                _write(consumer.upstream / shared / "settings.json", '{"permissions": {}}')
                consumer.publish("v2")
                root = consumer.home if shared == "user" else consumer.work
                target = root / ".claude" / "settings.json"
                _write(target, "{")
                result = consumer.run()
                self.assertEqual(result.returncode, rc, result.stdout + result.stderr)
                self.assertEqual(target.read_text(), "{")
                ledger = consumer.ledger()
                self.assertIs(ledger["completed"], False)
                steps = {step["phase"]: step["status"] for step in ledger["steps"]}
                for phase in ("project_files", "user_files"):
                    self.assertEqual(steps[phase], "failed" if phase == failed else "ok")
                self.assertIn(failed, consumer.read(".agent-config/banner.txt"))

    def test_warm_failure_keeps_the_last_usable_config(self) -> None:
        # The same two failures against a cache that a good run filled.
        consumer = self.consumer()
        self.assert_fetched(consumer, consumer.run())
        before = consumer.deployed()
        consumer.publish("v2")
        result = consumer.run(FAIL_GIT="pull")
        self.assert_fetch_failed(consumer, result, "git pull", 128)
        self.assertEqual(consumer.deployed(), before)
        banner = consumer.read(".agent-config/banner.txt")
        self.assertIn("bootstrap exited 1 at fetch", banner)
        self.assertIn(consumer.ledger()["run_id"], banner)
        # The next good run recovers without any manual step.
        self.assert_fetched(consumer, consumer.run())
        self.assertEqual(consumer.read("AGENTS.md"), "composed: rules v2\n")

    def test_every_cold_git_operation_is_checked(self) -> None:
        for op, reason in (("sparse-init", "sparse-checkout init"), ("sparse-set", "sparse-checkout set")):
            with self.subTest(op=op):
                consumer = self.consumer()
                self.assert_fetch_failed(consumer, consumer.run(FAIL_GIT=op), reason, 128)
                self.assert_nothing_deployed(consumer)

    def test_every_warm_git_operation_is_checked(self) -> None:
        consumer = self.consumer()
        self.assert_fetched(consumer, consumer.run())
        consumer.publish("v2")
        for op, reason in (("set-url", "set-url"), ("pull", "git pull"), ("sparse-set", "sparse-checkout set")):
            with self.subTest(op=op):
                before = consumer.deployed(without_cache=True)
                self.assert_fetch_failed(consumer, consumer.run(FAIL_GIT=op), reason, 128)
                self.assertEqual(consumer.read(".agent-config/repo/AGENTS.md"), "rules v1\n")
                self.assertEqual(consumer.deployed(without_cache=True), before)

    def test_an_unreachable_upstream_fails_without_injection(self) -> None:
        consumer = self.consumer()
        hidden = consumer.upstream.with_name("unreachable")
        consumer.upstream.rename(hidden)
        self.assert_fetch_failed(consumer, consumer.run(), "git clone")
        self.assert_nothing_deployed(consumer)
        hidden.rename(consumer.upstream)
        self.assert_fetched(consumer, consumer.run())
        before = consumer.deployed()
        consumer.upstream.rename(hidden)
        self.assert_fetch_failed(consumer, consumer.run(), "git pull")
        self.assertEqual(consumer.deployed(), before)

    # -- the raw download, used only when the checkout has no AGENTS.md ------

    def test_download_fallback_publishes_only_a_successful_body(self) -> None:
        consumer = self.consumer(root_agents=False)
        self.assert_fetch_failed(consumer, consumer.run(), "AGENTS.md download")
        self.assert_nothing_deployed(consumer)
        self.assert_fetch_failed(consumer, consumer.run(CURL_RC="0", CURL_BODY=""), "AGENTS.md")
        self.assert_nothing_deployed(consumer)
        self.assert_fetched(consumer, consumer.run(CURL_RC="0", CURL_BODY="raw rules"))
        self.assertEqual(consumer.read(".agent-config/AGENTS.md"), "raw rules")
        before = consumer.deployed()
        self.assert_fetch_failed(consumer, consumer.run(), "AGENTS.md download")
        self.assert_fetch_failed(consumer, consumer.run(CURL_RC="0", NO_DOWNLOAD="1"), "AGENTS.md")
        self.assertEqual(consumer.deployed(), before)

    # -- concurrency ---------------------------------------------------------

    def test_concurrent_refreshes_both_succeed(self) -> None:
        consumer = self.consumer()
        for version in ("v1", "v2"):  # cold cache, then warm
            if version == "v2":
                consumer.publish(version)
            running = [consumer.start(), consumer.start()]
            for result in [consumer.finish(process) for process in running]:
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(consumer.read(".agent-config/AGENTS.md"), f"rules {version}\n")
            self.assertEqual(consumer.read(".agent-config/upstream"), "example/repo")
            self.assertIs(consumer.ledger()["completed"], True)
            repo = consumer.work / ".agent-config" / "repo"
            self.assertEqual(consumer.git("status", "--porcelain", cwd=repo), "")
            self.assertEqual(consumer.leftovers(), [])

    def test_timeout_keeps_another_fetch_lock(self) -> None:
        consumer = self.consumer()
        lock = consumer.work / ".agent-config" / "fetch.lock"
        _write(lock, "other session")
        _write(consumer.stubs / "sleep", "#!/bin/sh\nexit 0\n", executable=True)
        result = consumer.run(SKIP_WAIT="1")
        self.assertEqual(lock.read_text(), "other session")
        self.assertFalse((lock.parent / "upstream").exists())
        lock.unlink()
        self.assert_fetch_failed(consumer, result, "fetch.lock")
        self.assert_nothing_deployed(consumer)

    # -- damaged caches and upstream changes ---------------------------------

    def test_a_damaged_cache_never_reaches_the_consumer_repository(self) -> None:
        consumer = self.consumer()
        consumer.git("init", "-q", cwd=consumer.work)
        consumer.git("remote", "add", "origin", "https://example.invalid/mine.git", cwd=consumer.work)
        _write(consumer.work / "mine.txt", "tracked work\n")
        consumer.git("add", "mine.txt", cwd=consumer.work)
        consumer.git("commit", "-q", "-m", "mine", cwd=consumer.work)
        (consumer.work / ".agent-config" / "repo" / ".git").mkdir(parents=True)
        config = (consumer.work / ".git" / "config").read_bytes()

        self.assert_fetch_failed(consumer, consumer.run(), "git remote set-url")
        self.assertEqual((consumer.work / ".git" / "config").read_bytes(), config)
        self.assertEqual(consumer.read("mine.txt"), "tracked work\n")

    def test_a_directory_that_is_not_a_clone_is_left_alone(self) -> None:
        consumer = self.consumer()
        _write(consumer.work / ".agent-config" / "repo" / "notes.txt", "keep me\n")
        self.assert_fetch_failed(consumer, consumer.run(), "move it aside")
        self.assertEqual(consumer.read(".agent-config/repo/notes.txt"), "keep me\n")
        self.assertEqual(os.listdir(consumer.work / ".agent-config" / "repo"), ["notes.txt"])

    def test_a_failed_upstream_change_keeps_the_persisted_upstream(self) -> None:
        consumer = self.consumer()
        self.assert_fetched(consumer, consumer.run())
        result = consumer.run(upstream="other/repo", FAIL_GIT="pull")
        self.assert_fetch_failed(consumer, result, "git pull")
        self.assertEqual(consumer.read(".agent-config/upstream"), "example/repo")

    def test_a_cold_failure_remembers_the_requested_upstream(self) -> None:
        consumer = self.consumer()
        self.assert_fetch_failed(consumer, consumer.run(FAIL_GIT="clone"), "git clone")
        self.assertEqual(consumer.read(".agent-config/upstream"), "example/repo")

    def test_legacy_migration_replaces_the_cache_only_after_a_good_clone(self) -> None:
        consumer = self.consumer()
        self.assert_fetched(consumer, consumer.run())
        _write(consumer.work / ".agent-config" / "upstream", "yzhao062/agent-config")
        _write(consumer.work / ".agent-config" / "repo" / "old-cache-marker", "old\n")
        before = consumer.deployed()

        result = consumer.run(upstream=None, FAIL_GIT="clone")
        self.assert_fetch_failed(consumer, result, "git clone")
        self.assertEqual(consumer.deployed(), before)

        self.assert_fetched(consumer, consumer.run(upstream=None))
        self.assertEqual(consumer.read(".agent-config/upstream"), "yzhao062/anywhere-agents")
        self.assertFalse((consumer.work / ".agent-config" / "repo" / "old-cache-marker").exists())
        self.assertTrue((consumer.work / ".agent-config" / "bootstrap.sh").is_file())


@unittest.skipIf(not preflight.BASH, "bash not available")
class BashFetchTests(_FetchContract, unittest.TestCase):
    def test_no_python_for_project_merge_leaves_existing_settings_intact(self) -> None:
        consumer = self.consumer()
        shutil.copy2(ROOT / "scripts" / "merge_settings.py", consumer.upstream / "scripts")
        _write(consumer.upstream / ".claude" / "settings.json", '{"permissions": {}}')
        consumer.publish("v2")
        _write(consumer.work / ".claude" / "settings.json", '{"local": true}')
        _write(consumer.work / "agent-config.yaml", "packs: []\n")
        result = consumer.run(ANYWHERE_AGENTS_PYTHON="", PATH=preflight._stripped_env(consumer.stubs)["PATH"])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("no Python to merge .claude/settings.json", result.stderr)
        self.assertEqual(consumer.read(".claude/settings.json"), '{"local": true}')
        ledger = consumer.ledger()
        self.assertIs(ledger["completed"], False)
        steps = {step["phase"]: step["status"] for step in ledger["steps"]}
        self.assertEqual(steps["project_files"], "failed")
        self.assertEqual(steps["user_files"], "ok")

    def test_only_a_dead_bash_owner_can_be_reclaimed(self) -> None:
        consumer = self.consumer()
        lock = consumer.work / ".agent-config" / "fetch.lock"
        _write(consumer.stubs / "sleep", "#!/bin/sh\nexit 0\n", executable=True)
        # Git Bash uses MSYS process IDs, which can differ from Win32 PIDs.
        with subprocess.Popen([preflight.BASH, "-c", 'echo "$$"; read -r done'],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                              env=consumer.env) as proc:
            try:
                pid = int(proc.stdout.readline())
                owner = lock / f"bash-{pid}"
                owner.mkdir(parents=True)
                result = consumer.run()
                self.assertEqual(result.returncode, 1)
                self.assertTrue(owner.is_dir())
                self.assertIsNone(proc.poll())
            finally:
                proc.communicate("\n", timeout=preflight.SUBPROCESS_TIMEOUT)
        self.assert_fetched(consumer, consumer.run())

    def test_mkdir_success_without_creating_the_lock_does_not_claim_it(self) -> None:
        consumer = self.consumer()
        lock = consumer.work / ".agent-config" / "fetch.lock"
        lock.mkdir(parents=True)
        # Reproduce Ubuntu 26.04 mkdir returning zero to a losing contender.
        _write(consumer.stubs / "mkdir",
               '#!/bin/sh\ncase "$*" in *fetch.lock) exit 0 ;; esac\nexec /bin/mkdir "$@"\n',
               executable=True)
        _write(consumer.stubs / "sleep", "#!/bin/sh\nexit 0\n", executable=True)
        result = consumer.run()
        lock.rmdir()
        self.assert_fetch_failed(consumer, result, "fetch.lock")
        self.assert_nothing_deployed(consumer)

    def test_mkdir_with_verbose_output_disabled_can_still_lock(self) -> None:
        consumer = self.consumer()
        _write(consumer.stubs / "mkdir",
               '#!/bin/sh\n[ "$1" = -v ] && shift\nexec /bin/mkdir "$@"\n',
               executable=True)
        _write(consumer.stubs / "sleep", "#!/bin/sh\nexit 0\n", executable=True)
        self.assert_fetched(consumer, consumer.run())


class PowerShellFetchTests(_FetchContract, unittest.TestCase):
    entrypoint = "powershell"

    def shell_path(self) -> str | None:
        if not preflight.POWERSHELL:
            self.skipTest("pwsh/powershell not available")
        return preflight.POWERSHELL


if __name__ == "__main__":
    unittest.main()
