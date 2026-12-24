# anywhere-agents

**One harness for Claude Code and Codex.**

> **Highly personalized.** [anywhere-agents](https://github.com/yzhao062/anywhere-agents) applies Yue Zhao’s rules, hooks and [model choices](https://github.com/yzhao062/anywhere-agents/blob/main/user/agent-models.json). Bootstrap fetches from `main` by default, replaces the project’s `AGENTS.md` and updates settings outside the project. The [Claude Code defaults](https://github.com/yzhao062/anywhere-agents/blob/main/user/settings.json) allow `Bash(*)` and `PowerShell(*)`. Using the advisor or automated reviewers can cost extra quota or credits. Read [what changes](https://anywhere-agents.readthedocs.io/en/latest/install/#what-the-bootstrap-does) before you apply.

Either agent can lead the work. The harness shares instructions and skills across projects, runs an independent review when requested and lets each project define its own workflows.

## Preview

Use Python 3.9 or newer, Git 2.25 or newer and [pipx](https://pipx.pypa.io/). The launcher uses Bash on macOS and Linux. On Windows it uses PowerShell or Git Bash when detected.

```bash
pipx run anywhere-agents --dry-run
```

Preview from the project root. The package runner may download the launcher, which prints the script URL, path and command without fetching or running the bootstrap script. You will not see a file diff.

## Install and Apply

Back up existing rules, settings and hooks, including files outside Git. Move project instructions you want to keep into `AGENTS.local.md`. Pinning the launcher alone does not freeze the [bootstrap script](https://github.com/yzhao062/anywhere-agents/tree/main/bootstrap) or the installed rules.

```bash
pipx install anywhere-agents
anywhere-agents
```

After pipx installs the CLI in its own environment, the second command applies the harness to the current project. For a single run, use `pipx run anywhere-agents`. The shell script discovers Python separately. It needs PyYAML to compose packs and may try to install it in the user environment. Set `ANYWHERE_AGENTS_PYTHON` to a Python executable with PyYAML to choose the interpreter.

## What Changes

Bootstrap creates a sparse checkout in `.agent-config/repo/`, composes rules into `AGENTS.md` and generates `CLAUDE.md` and `agents/codex.md`. It preserves hand-written copies of the latter two. The default packs add writing rules and [skills](https://anywhere-agents.readthedocs.io/en/latest/skills/) for routing, independent review, parallel work, model settings, README editing and figures. Bootstrap also updates `.gitignore`, refreshes command pointers and merges project settings.

At the user level, bootstrap updates `~/.claude/settings.json` and installs hooks, a status line and quota tools. It can replace hook lists and change approval rules. Bootstrap can sync interactive models and effort for Codex and Antigravity, register the Codex guard through Bash and update installed CLIs. See the [installation guide](https://anywhere-agents.readthedocs.io/en/latest/install/) for per-tool controls and host differences. The status line can show remaining Claude, Codex and Agy quota when readings are available.

Before starting Codex, set `project_doc_max_bytes = 262144` at the top level of `~/.codex/config.toml` so composed rules fit. Inspect the [guard hook](https://anywhere-agents.readthedocs.io/en/latest/guard-hook/) before trusting it. The PowerShell installer does not register it. Codex relies on approval in chat for pushes and publication.

Check the current run in `.agent-config/last-run.json` for `completed: true` and inspect any warnings. Also check the final output from the Python CLI. After bootstrap it reconciles user pack selections with the project, which can update `agent-config.yaml` and use its bundled composer.

## Manage Packs

```bash
anywhere-agents --version
anywhere-agents pack list
anywhere-agents pack verify
anywhere-agents pack add --help
```

On a [fresh installation](https://anywhere-agents.readthedocs.io/en/latest/install/#verify-the-installation), look for `agent-style` and `aa-core-skills` in the output of `pack verify`. The `pack list` command shows explicit user and project selections and can be empty even when both defaults are deployed.

Verification can query remote revisions and update lock metadata. Use `pack add` only for sources you trust. It records a user-level selection and also deploys into the current bootstrapped project. Select a pack with `--pack` and a revision with `--ref`.

Rerun `anywhere-agents` to refresh. For [cleanup](https://anywhere-agents.readthedocs.io/en/latest/install/#uninstalling), `anywhere-agents uninstall --all` removes pack-owned outputs using the project cache. It cannot restore all previous settings or permissions. Removing the launcher with `pipx uninstall anywhere-agents` is a separate step.

## Links

[Source](https://github.com/yzhao062/anywhere-agents) · [Documentation](https://anywhere-agents.readthedocs.io/en/latest/) · [Changelog](https://github.com/yzhao062/anywhere-agents/blob/main/CHANGELOG.md) · [Issues](https://github.com/yzhao062/anywhere-agents/issues) · [Apache 2.0 license](https://github.com/yzhao062/anywhere-agents/blob/main/LICENSE)
