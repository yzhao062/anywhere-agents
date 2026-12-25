"""Exercise the prun Claude dispatcher with a local CLI and session transcript."""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "prun" / "scripts"
PROMPT = "Check module α.\nReturn the verification command."
RESPONSE = "# unit_a result\nConclusion: checks passed"
SUCCESS = {"type": "result", "subtype": "success", "is_error": False, "result": RESPONSE}

FAKE_CLAUDE = r"""#!/usr/bin/env python3
import json
import os
import subprocess
import sys
import time
from pathlib import Path

root = Path(__file__).parent
case = json.loads((root / "case.json").read_text())
args = sys.argv[1:]
record = dict(args=args, cwd=os.getcwd(), env=dict(os.environ), stdin=sys.stdin.read(),
              pid=os.getpid(), parent=os.getppid(), group=os.getpgrp())
with (root / "calls").open("a") as log:
    print(json.dumps(record), file=log)
sid = args[args.index("--session-id") + 1]
if case.get("model"):
    project = Path(os.environ["CLAUDE_CONFIG_DIR"]) / "projects" / "test"
    project.mkdir(parents=True, exist_ok=True)
    turn = dict(type="assistant", message=dict(model=case["model"]), effort=case["effort"])
    (project / (sid + ".jsonl")).write_text(json.dumps(turn) + "\n")
if "written" in case:
    Path(case["target"]).write_text(case["written"])
print(json.dumps(dict(type="system", subtype="init", session_id=sid)), flush=True)
if case.get("stall"):
    time.sleep(30)
if case.get("hold"):
    child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
    (root / "pids.tmp").write_text(f"{os.getpid()} {child.pid}")
    (root / "pids.tmp").replace(root / "pids")
    deadline = time.monotonic() + 30
    while not (root / "release").exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    child.kill()
    child.wait()
if "signal_parent" in case:
    os.kill(os.getppid(), case["signal_parent"])
if case["event"]:
    print(json.dumps(case["event"]))
sys.exit(case.get("code", 0))
"""


@unittest.skipIf(os.name == "nt", "The fake Claude CLI uses a POSIX shebang.")
class DispatchTaskClaudeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="prun-claude-test-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.dispatcher = SCRIPTS / "dispatch-task-claude.py"
        self.calls = self.root / "calls"
        self.result = self.root / "unit result.md"
        self.prompt = self.root / "prompt.md"
        self.prompt.write_text(PROMPT, encoding="utf-8")
        cli = self.root / "claude"
        cli.write_text(FAKE_CLAUDE)
        cli.chmod(0o700)
        registry = {
            "schema": 1,
            "families": {name: {"model": f"{name}-test", "effort": "low"}
                         for name in ("claude", "codex", "agy")},
            "roles": {
                "worker": {"claude": {"model": "worker-test"}},
                "prun-worker": {"claude": {"model": "unit-test", "effort": "medium"}},
            },
        }
        registry_file = self.root / "registry.json"
        registry_file.write_text(json.dumps(registry))
        self.env = {
            "PATH": os.pathsep.join((str(self.root), str(Path(sys.executable).parent), os.defpath)),
            "HOME": str(self.root), "TMPDIR": str(self.root), "PYTHONUTF8": "1",
            "CLAUDE_BIN": str(cli), "CLAUDE_CONFIG_DIR": str(self.root / "config"),
            "AGENT_MODELS_FILE": str(registry_file),
        }

    def command(self, *args, event=SUCCESS, model="unit-test", effort="medium", **case):
        case.update(event=event, model=model, effort=effort, target=str(self.result))
        (self.root / "case.json").write_text(json.dumps(case))
        return [sys.executable, self.dispatcher, "--unit-id", "unit_a",
                "--prompt-file", self.prompt, "--result-file", self.result, *args]

    def dispatch(self, *args, **case):
        return subprocess.run(
            self.command(*args, **case),
            cwd=self.root, env=self.env, stdin=subprocess.DEVNULL,
            capture_output=True, text=True, timeout=15,
        )

    def hold(self, **options):
        """Start a dispatch and return once its worker and grandchild are running."""
        ready = self.root / "pids"
        ready.unlink(missing_ok=True)
        proc = subprocess.Popen(
            self.command(hold=True), cwd=self.root, env=self.env, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, **options,
        )

        def stop():
            (self.root / "release").touch()
            proc.kill()
            proc.wait()
            proc.stdout.close()
            proc.stderr.close()

        self.addCleanup(stop)
        deadline = time.monotonic() + 10
        while not ready.exists():
            self.assertIsNone(proc.poll(), "dispatcher exited before its worker was ready")
            self.assertLess(time.monotonic(), deadline, "worker never became ready")
            time.sleep(0.02)
        pids = [int(pid) for pid in ready.read_text().split()]
        return proc, pids

    def assert_gone(self, pid):
        # A killed grandchild lingers until init reaps it.
        deadline = time.monotonic() + 5
        while True:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return
            self.assertLess(time.monotonic(), deadline, f"process {pid} outlived the dispatcher")
            time.sleep(0.02)

    def state(self, proc):
        self.assertRegex(proc.stdout, r"^STATE-DIR /[^\n]+$", proc.stderr)
        return Path(proc.stdout.strip().split(" ", 1)[1])

    def monitor(self, state, expected):
        proc = subprocess.run(
            ["bash", SCRIPTS / "monitor.sh", state],
            env={**self.env, "PRUN_MONITOR_STABLE_WINDOW": "0"},
            capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(proc.returncode, 0 if expected == "done" else 3, proc.stderr)
        self.assertIn(f"UNIT {state.name} {expected}", proc.stdout)

    def test_nested_dispatch_refused_before_state(self):
        self.env["PRUN_WORKER"] = "1"
        proc = self.dispatch()
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("nested", proc.stderr)
        self.assertEqual(proc.stdout, "")
        self.assertFalse(self.calls.exists())
        self.assertFalse(self.result.exists())

    def test_headless_scratch_worker_and_ledger(self):
        self.env.update(
            CLAUDECODE="1", CLAUDE_CODE_SESSION_ID="parent", CLAUDE_CODE_EFFORT_LEVEL="low",
            CLAUDE_CODE_OAUTH_TOKEN="subscription", CLAUDE_CODE_USE_BEDROCK="1",
            ANTHROPIC_BASE_URL="https://test.invalid",
            CLAUDE_CODE_GIT_BASH_PATH="/custom/bash",
            GIT_DIR="/parent/.git", GIT_WORK_TREE="/parent", AWS_PROFILE="parent",
            ANTHROPIC_MODEL="interactive-test", ANTHROPIC_API_KEY="private-value",
            OTHER_TOKEN="private-value",
            PRUN_KEEP_ENV="ALLOWED_TOKEN", ALLOWED_TOKEN="allowed",
        )
        proc = self.dispatch()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        state = self.state(proc)
        call = json.loads(self.calls.read_text())
        self.assertIn(state, Path(call["cwd"]).parents)
        self.assertEqual(call["group"], os.getpgrp(), "worker must receive dispatch group signals")
        self.assertEqual(call["stdin"].count(PROMPT), 1)
        self.assertIn("prun, /vet, native subagents", call["stdin"])
        args = call["args"]
        self.assertNotIn(PROMPT, " ".join(args))
        self.assertIn("-p", args)
        self.assertIn("--strict-mcp-config", args)
        self.assertIn("--verbose", args)
        self.assertIn("--include-partial-messages", args)
        for flag, value in (
            ("--model", "unit-test"), ("--effort", "medium"),
            ("--output-format", "stream-json"), ("--setting-sources", "project,local"),
            ("--permission-mode", "bypassPermissions"),
            ("--session-id", (state / "session-id").read_text().strip()),
        ):
            self.assertEqual(args[args.index(flag) + 1], value, flag)
        mcp = Path(args[args.index("--mcp-config") + 1])
        self.assertEqual(json.loads(mcp.read_text()), {"mcpServers": {}})
        blocked = " ".join(args[args.index("--disallowedTools") + 1:]).split(" --", 1)[0]
        self.assertTrue({"Agent", "Task", "Workflow"} <= set(blocked.replace(",", " ").split()))
        env = call["env"]
        self.assertEqual(env["PRUN_WORKER"], "1")
        self.assertEqual(env["CLAUDE_CODE_EFFORT_LEVEL"], "medium")
        self.assertEqual(env["CLAUDE_CODE_OAUTH_TOKEN"], "subscription")
        self.assertEqual(env["CLAUDE_CODE_GIT_BASH_PATH"], "/custom/bash")
        self.assertEqual(args[args.index("--tools") + 1], "default")
        self.assertNotIn("CLAUDE_CODE_USE_BEDROCK", env)
        self.assertNotIn("ANTHROPIC_BASE_URL", env)
        self.assertEqual(env["ALLOWED_TOKEN"], "allowed")
        for name in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "GIT_DIR", "GIT_WORK_TREE",
                     "AWS_PROFILE", "ANTHROPIC_MODEL", "ANTHROPIC_API_KEY", "OTHER_TOKEN"):
            self.assertNotIn(name, env)
        withheld = (state / "env-withheld").read_text()
        self.assertIn("OTHER_TOKEN", withheld)
        self.assertNotIn("private-value", withheld)
        self.assertEqual((state / "model").read_text().strip(), "unit-test")
        self.assertEqual((state / "model-actual").read_text().strip(),
                         "requested=unit-test medium actual=unit-test medium status=ok")
        self.assertEqual(Path((state / "result-file").read_text().strip()), self.result)
        self.assertEqual(int((state / "dispatch-pid").read_text()), call["parent"])
        self.assertEqual(int((state / "worker-pid-unverified").read_text()), call["pid"])
        self.assertEqual(json.loads((state / "tail").read_text().splitlines()[-1]), SUCCESS)
        self.assertEqual(self.result.read_text().strip(), RESPONSE)
        self.monitor(state, "done")

    def test_plan_mode_never_launches_a_write_capable_worker(self):
        proc = self.dispatch("--mode", "plan")
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("plan", proc.stderr)
        self.assertEqual(proc.stdout, "")
        self.assertFalse(self.calls.exists())
        self.assertFalse(self.result.exists())

    def test_clone_requires_explicit_mode(self):
        clone = self.root / "unit clone"
        clone.mkdir()
        self.env["PRUN_SCRATCH_CWD"] = str(clone)
        self.assertEqual(self.dispatch().returncode, 2)
        self.assertFalse(self.calls.exists())
        proc = self.dispatch("--mode", "accept-edits")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(self.calls.read_text())["cwd"], str(clone))

    def test_deployed_dispatcher_uses_consumer_registry_and_workflow_defaults(self):
        deployed = self.root / ".claude" / "skills" / "prun" / "scripts"
        source = self.root / ".agent-config" / "repo"
        for directory in (deployed, source / "scripts", source / "user"):
            directory.mkdir(parents=True)
        self.dispatcher = deployed / "dispatch-task-claude.py"
        for name in (self.dispatcher.name, "dispatch-task-agy.py"):
            shutil.copyfile(SCRIPTS / name, deployed / name)
        shutil.copyfile(ROOT / "scripts" / "agent_models.py", source / "scripts" / "agent_models.py")
        data = json.loads(Path(self.env.pop("AGENT_MODELS_FILE")).read_text())
        del data["roles"]["prun-worker"]["claude"]
        data["roles"]["interactive"] = {"claude": {"effort": "high"}}
        (source / "user" / "agent-models.json").write_text(json.dumps(data))
        proc = self.dispatch(model="worker-test", effort="high")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        args = json.loads(self.calls.read_text())["args"]
        self.assertEqual(args[args.index("--model") + 1], "worker-test")
        self.assertEqual(args[args.index("--effort") + 1], "high")
        self.assertIn("status=ok", (self.state(proc) / "model-actual").read_text())

    def test_existing_result_and_missing_registry_prevent_launch(self):
        self.result.write_text("prior work")
        self.assertEqual(self.dispatch().returncode, 2)
        self.assertEqual(self.result.read_text(), "prior work")
        self.result = self.root / "fresh.md"
        self.env["AGENT_MODELS_FILE"] = str(self.root / "missing.json")
        self.assertEqual(self.dispatch().returncode, 2)
        self.assertFalse(self.calls.exists())

    def test_model_reports_use_transcript_evidence(self):
        for model, effort, status in (
            ("other-test", "medium", "mismatch"), ("unit-test", "low", "mismatch"),
            ("unit-test", None, "unknown"), (None, None, "unknown"),
        ):
            with self.subTest(model=model, effort=effort):
                self.result = self.root / f"{model}-{effort}.md"
                proc = self.dispatch(model=model, effort=effort)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn(f"status={status}", (self.state(proc) / "model-actual").read_text())
                warning = "MODEL-MISMATCH" if status == "mismatch" else "MODEL-UNVERIFIED"
                self.assertIn(warning, proc.stderr)

    def test_failure_never_publishes_narration_as_a_success(self):
        for name, options, code in (
            ("exit", {"code": 7}, 7),
            ("backend", {"event": dict(SUCCESS, is_error=True)}, 70),
            ("turns", {"event": dict(SUCCESS, subtype="error_max_turns")}, 70),
            ("incomplete", {"event": None}, 70),
            ("short", {"event": dict(SUCCESS, result="ok")}, 70),
        ):
            with self.subTest(name=name):
                self.result = self.root / f"{name}.md"
                proc = self.dispatch(**options)
                self.assertEqual(proc.returncode, code, proc.stderr)
                self.assertTrue(self.result.read_text().startswith("# unit_a result (FALLBACK, "))

    def test_worker_result_survives_success_and_failure(self):
        for code, event, expected in (
            (0, dict(SUCCESS, result="done"), 0),
            (8, SUCCESS, 8),
            (0, dict(SUCCESS, is_error=True), 70),
        ):
            with self.subTest(expected=expected):
                self.result = self.root / f"worker-{expected}.md"
                proc = self.dispatch(code=code, written="worker's findings", event=event)
                self.assertEqual(proc.returncode, expected, proc.stderr)
                state = self.state(proc)
                self.assertEqual((state / "dispatch-exit").read_bytes(), f"{expected}\n".encode())
                self.monitor(state, "failed(dispatch-exit)" if expected else "done")
                self.assertEqual(self.result.read_text(), "worker's findings")
                sibling = self.result.with_suffix(".response.md")
                self.assertEqual(sibling.read_text().strip(), event["result"])

    def test_silent_worker_is_reaped_before_wall_clock_limit(self):
        self.env["PRUN_STALL_THRESHOLD"] = "1"
        proc = self.dispatch(stall=True)
        self.assertEqual(proc.returncode, 124, proc.stderr)
        self.assertIn("without tail growth", proc.stderr)
        self.monitor(self.state(proc), "failed(fallback)")

    def test_timeout_is_visible_to_monitor(self):
        self.env["CLAUDE_DISPATCH_TIMEOUT_SECONDS"] = "1"
        proc = self.dispatch(stall=True)
        self.assertEqual(proc.returncode, 124, proc.stderr)
        self.monitor(self.state(proc), "failed(fallback)")

    def test_a_stop_signal_to_the_dispatcher_alone_ends_the_worker_tree(self):
        for signum, hung_up in ((signal.SIGTERM, False), (signal.SIGHUP, True)):
            with self.subTest(signum.name):
                self.result = self.root / f"{signum.name}.md"
                proc, pids = self.hold(
                    preexec_fn=lambda sig=signum: signal.signal(sig, signal.SIG_DFL)
                )
                if hung_up:
                    proc.stderr.close()  # a hangup can take the caller's pipe with it
                proc.send_signal(signum)
                proc.wait(timeout=15)
                for pid in pids:
                    self.assert_gone(pid)
                state = Path(proc.stdout.read().strip().split(" ", 1)[1])
                code = 128 + signum
                if hung_up:
                    self.assertNotEqual(proc.returncode, 0)
                else:
                    self.assertEqual(proc.returncode, code, proc.stderr.read())
                self.assertEqual((state / "dispatch-exit").read_text(), f"{code}\n")
                self.assertIn(signum.name, self.result.read_text().splitlines()[1])
                self.monitor(state, "failed(fallback)")

    def test_a_stop_signal_outranks_a_worker_that_succeeded(self):
        for name, options, status in (
            ("response", {}, "failed(fallback)"),
            ("written", {"written": "worker's findings"}, "failed(dispatch-exit)"),
        ):
            with self.subTest(name):
                self.result = self.root / f"{name}.md"
                proc = self.dispatch(signal_parent=signal.SIGTERM, **options)
                self.assertEqual(proc.returncode, 128 + signal.SIGTERM, proc.stderr)
                state = self.state(proc)
                self.assertEqual((state / "dispatch-exit").read_text(), f"{proc.returncode}\n")
                self.monitor(state, status)

    def test_an_ignored_hangup_stays_ignored(self):
        proc, _ = self.hold(preexec_fn=lambda: signal.signal(signal.SIGHUP, signal.SIG_IGN))
        proc.send_signal(signal.SIGHUP)
        (self.root / "release").touch()
        _, errors = proc.communicate(timeout=15)
        self.assertEqual(proc.returncode, 0, errors)
        self.assertEqual(self.result.read_text().strip(), RESPONSE)


if __name__ == "__main__":
    unittest.main()
