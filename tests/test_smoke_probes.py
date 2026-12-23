"""Run both smoke entry points with disposable Git, HOME and CLI fixtures."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
BASH = shutil.which("bash")
SKILLS = ("implement-review", "my-router", "ci-mockup-figure", "readme-polish", "prun")
INSTALL = r"""
mkdir -p agents .agent-config .claude/commands .agents/skills "$HOME/.claude/hooks"
touch AGENTS.md .agent-config/AGENTS.md .agent-config/bootstrap.sh
echo 'GENERATED FILE' >CLAUDE.md
cp CLAUDE.md agents/codex.md
touch "$HOME/.claude/hooks/guard.py" "$HOME/.claude/hooks/session_bootstrap.py" "$HOME/.claude/statusline.py"
echo '{"statusLine":{"command":"~/.claude/statusline.py"}}' >"$HOME/.claude/settings.json"
for skill in $ROSTER; do
    touch ".claude/commands/$skill.md"
    mkdir -p ".claude/skills/$skill"
    touch ".claude/skills/$skill/SKILL.md"
    ln -s "../../.claude/skills/$skill" ".agents/skills/$skill"
done
if [ "$BREAK_LINK" = yes ]; then
    unlink .agents/skills/my-router
    ln -s ../../skills/deleted .agents/skills/my-router
fi
"""
CLI = r"""#!/usr/bin/env bash
set -eu
if [[ $0 = */claude ]]; then
    mode=$CLAUDE_TEST
    prompt=$2
else
    mode=$CODEX_TEST
    [[ $1 = exec && $2 = -o ]]
    prompt=$4
    echo 'implement-review'
    echo "$ROSTER"
    if [[ $mode = trace ]]; then exit 0; fi
    exec >"$3"
fi
if [[ $mode = error ]]; then
    echo 'error reading implement-review and my-router' >&2
    exit 17
fi
if [[ $prompt = *'/vet is an alias'* ]]; then
    if [[ $mode = formatted ]]; then echo '`implement-review`.'; exit 0; fi
    if [[ $mode = prose ]]; then echo 'missing implement-review'; else echo implement-review; fi
else
    names=$ROSTER
    if [[ $mode = substring ]]; then names=${names/my-router/my-router-old}; fi
    if [[ $mode = formatted ]]; then
        printf '`%s`, ' $names
        echo '`extra`.'
        exit 0
    fi
    echo "${names// /, }"
    if [[ $mode = late ]]; then exit 17; fi
fi
"""


@unittest.skipUnless(BASH and shutil.which("git") and os.name == "posix", "POSIX Bash and Git")
class SmokeProbes(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.bin = self.repo / "bin"
        self.bin.mkdir()
        for cmd in ("bash cat chmod cp diff dirname env git grep ln mkdir mktemp od readlink "
                    "rm sed sh tail touch tr uname unlink basename").split():
            (self.bin / cmd).symlink_to(shutil.which(cmd))
        subprocess.run(["git", "init", "-q", str(self.repo)], check=True)
        (self.repo / "AGENTS.md").write_text("vet is the alias for `implement-review`\n")
        for name in SKILLS[:2]:
            path = self.repo / "skills" / name
            path.mkdir(parents=True)
            (path / "SKILL.md").touch()

    def probe(self, remote, claude, codex, broken=False):
        for name, mode in (("claude", claude), ("codex", codex)):
            cli = self.bin / name
            cli.unlink(missing_ok=True)
            if mode:
                cli.write_text(CLI)
                cli.chmod(0o755)
        env = dict(PATH=str(self.bin), HOME=str(self.repo / "home"), INSTALL_CMD=INSTALL,
                   CLAUDE_TEST=claude, CODEX_TEST=codex, BREAK_LINK="yes" if broken else "no",
                   ROSTER=" ".join(SKILLS if remote else SKILLS[:2]))
        if remote:
            # Exercise the ssh 'bash -s' path, without exposing host-local CLIs.
            source = (ROOT / "scripts/remote-smoke.sh").read_text().replace("/usr/local/bin", "/missing")
            cmd = [BASH, "-s"]
        else:
            source = ""
            cmd = [BASH, str(ROOT / "scripts/pre-push-smoke.sh")]
        return subprocess.run(cmd, input=source, cwd=self.repo, env=env, capture_output=True, text=True)

    def test_host_outcomes(self):
        for remote in (False, True):
            for claude, codex, c, x in [
                ("ok", "ok", "PASS", "PASS"), ("", "", "SKIP", "SKIP"),
                ("ok", "", "PASS", "SKIP"), ("", "ok", "SKIP", "PASS"),
                ("error", "ok", "FAIL", "PASS"), ("ok", "error", "PASS", "FAIL"),
                ("late", "late", "FAIL", "FAIL"), ("prose", "trace", "FAIL", "FAIL"),
                ("substring", "substring", "FAIL", "FAIL"),
                ("formatted", "formatted", "PASS", "PASS"),
            ]:
                with self.subTest(remote=remote, claude=claude, codex=codex):
                    result = self.probe(remote, claude, codex)
                    self.assertIn(f"Summary: Claude={c} Codex={x}", result.stdout, result.stderr)
                    self.assertEqual(result.returncode, int("FAIL" in (c, x)))

    def test_workflow_probes(self):
        import yaml

        scripts = self.repo / "scripts"
        scripts.mkdir()
        shutil.copy(ROOT / "scripts/remote-smoke.sh", scripts)
        (scripts / "agent_models.py").write_text("print('status=ok')\n")
        cli = self.bin / "claude"
        cli.write_text(CLI)
        cli.chmod(0o755)
        jobs = yaml.safe_load((ROOT / ".github/workflows/real-agent-smoke.yml").read_text())["jobs"]
        for job, filename, good, bad in [
            ("codex-config-smoke", "codex-config-response.txt", "`implement-review`.", "missing implement-review"),
            ("codex-smoke", "codex-response.txt", "implement-review, `my-router`.", "implement-review, my-router-old"),
            ("claude-smoke", None, "formatted", "prose"),
            ("claude-smoke", None, "ok", "substring"),
        ]:
            for response in (good, bad):
                with self.subTest(job=job, response=response):
                    if filename:
                        (self.repo / filename).write_text(response)
                    result = subprocess.run(
                        [BASH, "-c", jobs[job]["steps"][-1]["run"]], cwd=self.repo,
                        env=dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ["PATH"],
                                 CLAUDE_TEST=response, ROSTER=" ".join(SKILLS[:2])),
                        capture_output=True, text=True,
                    )
                    self.assertEqual(result.returncode, int(response == bad), result.stderr + result.stdout)

    def test_broken_native_link(self):
        result = self.probe(True, "", "", broken=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("my-router", result.stdout)
