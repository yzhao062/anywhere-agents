# Contributing

`anywhere-agents` is a highly personalized harness for Claude Code and Codex. It reflects the maintainer’s daily workflow. Before trying a change, [review the settings that affect other projects](https://anywhere-agents.readthedocs.io/en/latest/install/#user-settings-and-permissions).

## What lands upstream

- Reproducible bugs in bootstrap, the CLIs, packs, hooks, skills or tests on Linux, macOS or Windows 11
- Documentation fixes, including broken links and unclear examples
- Compatibility fixes for Claude Code, Codex and GitHub Actions

## What to keep in your project or fork

Keep your own writing rules and team conventions in `AGENTS.local.md`. Put a project skill in `skills/<name>/SKILL.md`. The [router](https://anywhere-agents.readthedocs.io/en/latest/skills/my-router/) can select it by description.

Use a fork for additional lead agents, new bundled skills, different shared defaults or new interfaces. The two supported leads can already ask other agents to review a change or handle a subtask.

## How to fork and customize

1. Fork [anywhere-agents](https://github.com/yzhao062/anywhere-agents) and review `AGENTS.md`, `user/settings.json`, `.claude/settings.json` and `user/agent-models.json`.
2. Edit your defaults in the fork. In the Bootstrap section of `AGENTS.md`, replace `yzhao062/anywhere-agents` with your `OWNER/REPO` in both script URLs. Run `python scripts/generate_agent_configs.py --root .` and update the URL expectations in `tests/test_repo.py`. Keep private settings and credentials out of version control.
3. In a consumer project, [download the script from your fork](https://anywhere-agents.readthedocs.io/en/latest/install/#raw-shell) and pass `OWNER/REPO` to it on the first run. Verify `.agent-config/upstream`.
4. Review upstream changes before merging them into your fork, especially changes to permissions and hooks.

## Filing a bug

Open an issue with:

1. **Platform** (OS version, Claude Code or Codex version, shell)
2. **Reproduction steps** (exact commands, starting state)
3. **Expected behavior** (what should have happened)
4. **Actual behavior** (what happened, with relevant error output and secrets removed)
5. **Workaround** (if any)

## Submitting a PR

1. Fork, branch from `main`
2. Keep changes minimal and focused on a single concern
3. Run existing tests: `python -B -m unittest discover -s tests -p "test_*.py" -v`
4. Add tests for behavior changes
5. Open a PR describing the bug or clear improvement

PRs that introduce features out of scope (see above) will be closed with a pointer to fork.

## Pre-push hook (recommended for maintainers)

A pre-push hook in `.githooks/pre-push` runs `scripts/pre-push-smoke.sh` when a push includes changes to agent-critical files (`AGENTS.md`, `bootstrap/`, `scripts/`, `skills/`). `pre-push-smoke.sh` validates the **current checkout** (not the published package): it regenerates the per-agent files and diffs against the committed versions, then runs `claude -p` / `codex exec` in the repo root to confirm each agent actually sees the shipped skill roster.

Enable it once per clone:

```bash
git config core.hooksPath .githooks
```

Pure doc / test / CI-workflow changes skip the smoke automatically and push fast. Use `git push --no-verify` for emergency bypass; the smoke must then pass via the equivalent pre-release checks in `RELEASING.md` or the CI `real-agent-smoke.yml` workflow.

Prerequisites on the pushing machine: `bash`, `python` (for the generator-determinism diff), and optionally `claude` / `codex` on `PATH` for the agent-roster checks. Agent calls are skipped gracefully if the corresponding CLI is missing — useful for maintainers who only have one agent configured on a given machine. (The separate `scripts/remote-smoke.sh` has different prerequisites — `pipx` / `npx` / `curl` — because it tests the published install path, not the current checkout.)

## Console windows flashing during Windows test runs

A process launched as a background task owns no console, so every console child it spawns asks Windows for one, and that one is shown. A suite that spawns shells continuously flashes a window roughly once a second across whatever else is on screen; the owner varies by depth, so a capture may name `powershell.exe`, `pwsh.exe`, or `cmd.exe`. Two measures, both measured against this repository's suite:

- Give the runner process a hidden console, which every descendant inherits so none of them allocates: launch the suite through `Start-Process -WindowStyle Hidden -Wait -RedirectStandardOutput <file>`. Measured: about one window per second before, zero after. This covers the whole tree and is the one that matters.
- Keep `CREATE_NO_WINDOW` on the shells the suite spawns, which `tests/_quiet_spawn.py` installs by patching `subprocess.run` and `subprocess.Popen`. Measured on an isolated shell-to-`cmd.exe` chain: three windows over three runs before, zero after. It reaches only the process it is applied to, so it is a second layer rather than a substitute for the first.

Setting the Windows default terminal application to Windows Console Host helps as well. Windows Terminal turns each allocation into a full terminal window and does not honor `SW_HIDE` on it, whereas `conhost` does, so the setting changes how loud the problem is rather than removing it. Settings, System, For developers, Terminal; or set `DelegationConsole` and `DelegationTerminal` under `HKCU:\Console\%%Startup` to `{B23D10C0-E52E-411E-9D5B-C09FDF709C7D}`. Opening Windows Terminal yourself is unaffected.

## Security issues

For security-sensitive issues (hook escape, unsafe command execution), please email the maintainer directly rather than opening a public issue. Contact via the email on [github.com/yzhao062](https://github.com/yzhao062).

## Code of conduct

Be direct, be kind, do not waste each other's time.
