<a id="readme-top"></a>

<div align="center">

<!-- logo-family -->
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/brand/logo-dark.svg">
  <img src="docs/assets/brand/logo.svg" alt="anywhere-agents" width="340">
</picture>

# One harness for Claude Code and Codex.

</div>

> [!IMPORTANT]
> **Highly personalized.** This is [Yue Zhao](https://yzhao062.github.io)’s daily setup at USC. It includes his writing rules, shell permissions, model choices and review workflow. **Even in a test repository, applying it changes settings in your home directory.** [Check the defaults](#before-you-apply) before you run it.

<div align="center">

[![PyPI](https://img.shields.io/pypi/v/anywhere-agents?color=8b2635&label=PyPI)](https://pypi.org/project/anywhere-agents/)
[![npm](https://img.shields.io/npm/v/anywhere-agents?color=8b2635&label=npm)](https://www.npmjs.com/package/anywhere-agents)
[![License](https://img.shields.io/badge/License-Apache_2.0-8b2635.svg)](LICENSE)
[![CI](https://github.com/yzhao062/anywhere-agents/actions/workflows/validate.yml/badge.svg)](https://github.com/yzhao062/anywhere-agents/actions/workflows/validate.yml)
[![GitHub stars](https://img.shields.io/github/stars/yzhao062/anywhere-agents?style=social&cacheSeconds=300)](https://github.com/yzhao062/anywhere-agents)

**English · [中文](README.zh-CN.md)** · [Install](#install) · [Try a Task](#try-a-task) · [Customize](#customize) · [Docs](https://anywhere-agents.readthedocs.io/en/latest/)

</div>

Keep the same project rules when you switch agents. Either Claude Code or Codex can lead a task, choose a skill from the requested output and ask the other to review the result.

![Example: Claude Code fixes an empty-list bug. Codex checks the staged diff against a project rule and asks for a regression test.](docs/hero.png)

## Before You Apply

Preview the launcher from a project root with [pipx](https://pipx.pypa.io/).

```bash
pipx run anywhere-agents --dry-run
```

This prints the bootstrap URL, destination and command. It does **not** show a file diff. The package runner may download the CLI. Applying it fetches a script from `main`, so pinning the launcher version alone leaves the rules and skills free to change.

| Check | What changes |
|---|---|
| [Project files](https://anywhere-agents.readthedocs.io/en/latest/install/#project-files) | Bootstrap replaces `AGENTS.md`. Back up existing files and move your own instructions into `AGENTS.local.md`. Check [project permissions](.claude/settings.json) too. |
| [User settings](user/settings.json) | The Claude Code defaults allow `Bash(*)` and `PowerShell(*)`, install hooks and a status line, and can replace existing hook lists. The settings apply across projects. |
| [Models](user/agent-models.json) | Bootstrap sets Claude Code defaults and can sync Codex and Antigravity settings. The Claude advisor can read the conversation and consume extra quota or credits. |
| [Machine changes and controls](https://anywhere-agents.readthedocs.io/en/latest/install/#user-settings-and-permissions) | Back up `~/.claude/`, `~/.claude.json`, `~/.codex/` and `~/.gemini/antigravity-cli/settings.json` as applicable. Bootstrap can change auto-update settings and update globally installed npm Codex and an installed Grok CLI. |

Use a disposable account or VM for an isolated trial. If you only want one skill, inspect its dependencies and copy just that skill. For different shared permissions, [fork the setup](#fork-and-customize) before first use.

## Install

You need Git 2.25+ and Python 3.9+ with PyYAML. Use Bash on macOS or Linux and PowerShell on Windows. Install and sign in to your preferred agent separately. Run these commands in the project you want to configure, outside the harness source checkout.

```bash
pipx install anywhere-agents
anywhere-agents
anywhere-agents pack verify
```

These commands install the Python CLI, apply the setup and check deployment. Look for `agent-style` and `aa-core-skills` on a fresh default install. `pack list` shows explicit user and project selections and can be empty even when both defaults are installed.

Check the latest `.agent-config/last-run.json` for `completed: true` and `last_phase: finalize`, then read the CLI’s final output. The Python launcher also reconciles packs after the shell script finishes.

**Before starting Codex**, set `project_doc_max_bytes = 262144` at the top level of `~/.codex/config.toml`. The combined rules can exceed the default 32 KiB. With an existing Codex home, the Bash installer can register a [guard hook](https://anywhere-agents.readthedocs.io/en/latest/guard-hook/). Inspect it before choosing Trust. The PowerShell installer does not register it. For pushes and publication, [Codex](https://anywhere-agents.readthedocs.io/en/latest/codex/) relies on approval in chat where Claude Code can ask through its hook.

Start a fresh agent session. [Read the session banner](https://anywhere-agents.readthedocs.io/en/latest/session-banner/) if the expected skills are missing.

<details>
<summary>Other launchers, refresh and removal</summary>

Use `pipx run anywhere-agents` for a single run or `uv tool install anywhere-agents` to install the CLI. With Node.js 14+, `npx anywhere-agents --dry-run` previews the shell step and `npx anywhere-agents` runs it. Pack management and uninstall require the Python CLI. See the [install guide](https://anywhere-agents.readthedocs.io/en/latest/install/) for prerequisites, raw shell commands and troubleshooting.

Claude Code’s SessionStart hook refreshes configured projects. Codex follows the instructions in `AGENTS.md`. Run `anywhere-agents` to refresh manually. A package upgrade updates the launcher. The bootstrap script fetches from the configured upstream, which defaults to this repository.

Read [removal limits](https://anywhere-agents.readthedocs.io/en/latest/install/#uninstalling) before using `anywhere-agents uninstall --all`. Removing recorded pack outputs cannot restore all prior settings or permissions.

</details>

## Try a Task

Put one convention in `AGENTS.local.md` so it survives the next refresh.

```markdown
For every bug fix, add a regression test.
```

Ask either agent to fix a bug. When the changes are ready, inspect `git diff --cached` and make sure the intended files are staged. Request a review with `/vet` in Claude Code or `$implement-review` in Codex. With the default settings you relay the prepared prompt to the other agent. For example, if the code now returns `None` for an empty list, the reviewer can ask for a test that checks exactly that result.

### Choose a Reviewer

The coordinator checks findings, revises the work and requests another review while actionable issues remain. You can also ask for a review of a plan before implementation.

| Leading agent | Default reviewer | With `auto both` | With `auto all` |
|---|---|---|---|
| Claude Code | Codex | Codex and Agy | Codex, Agy and Grok |
| Codex | Claude Code | Claude Code and Agy | Claude Code, Agy and Grok |

For example, `/vet auto both` or `$implement-review auto both` launches two independent reviewers. Agy uses Gemini through the Antigravity CLI. Install and authenticate each selected CLI. You can change the [channel and reviewer defaults](https://anywhere-agents.readthedocs.io/en/latest/skills/implement-review/).

**Check access before automatic review.** Reviewers can run shell commands unattended and use paid quota. Codex works in the checkout. Claude Code, Agy and Grok can see a snapshot of the entire Git index, including tracked files outside the diff. A snapshot does not restrict machine access. Share only material each reviewer is allowed to see.

### Split Independent Work

Use `/prun` or `$prun` for independent work. Multiple Agy workers can check separate groups of sources while a peer verifies disputed claims. Without broader opt-in, a bare request uses Agy alone. A named pool such as `/prun agy claude` replaces the default. For automatic delegation, authorize the accounts, tools and material in your personal instructions. The lead checks the results and integrates them. [Workers](https://anywhere-agents.readthedocs.io/en/latest/skills/prun/) do not count as independent reviewers.

## Included Skills

By default, `agent-style` adds writing rules and `aa-core-skills` supplies these workflows. The router looks at the action, the requested deliverable and project instructions.

| Request | Skill |
|---|---|
| Choose a workflow, including a local skill without a table entry | [`my-router`](https://anywhere-agents.readthedocs.io/en/latest/skills/my-router/) |
| Review a plan or staged changes | [`implement-review`](https://anywhere-agents.readthedocs.io/en/latest/skills/implement-review/) |
| Divide independent research or edits | [`prun`](https://anywhere-agents.readthedocs.io/en/latest/skills/prun/) |
| Check which model and effort a role uses | [`agent-models`](https://anywhere-agents.readthedocs.io/en/latest/skills/agent-models/) |
| Draw an ablation plot from data and return the code | [`programmatic-figure`](https://anywhere-agents.readthedocs.io/en/latest/skills/programmatic-figure/) |
| Build an editable PowerPoint diagram, with desktop PowerPoint for validation | [`editable-figure`](https://anywhere-agents.readthedocs.io/en/latest/skills/editable-figure/) |
| Capture an HTML mockup or draw a TikZ figure | [`ci-mockup-figure`](https://anywhere-agents.readthedocs.io/en/latest/skills/ci-mockup-figure/) |
| Rework README structure, badges and visuals | [`readme-polish`](https://anywhere-agents.readthedocs.io/en/latest/skills/readme-polish/) |

## Customize

| What you want to change | Where to put it |
|---|---|
| A project convention | `AGENTS.local.md` |
| A skill or a routing exception | `skills/<name>/SKILL.md`, then `routing-table.local.md` or the `## Routing` section of `AGENTS.local.md` if needed |
| Pack choices for a team | `packs:` in `agent-config.yaml` |
| Pack choices for this checkout | `agent-config.local.yaml` |
| Shared permissions, hooks and model defaults | Your fork’s [user settings](user/settings.json) and [model registry](user/agent-models.json) |

### Pack Management CLI

A rule pack adds instructions. An active pack can install executable skills, commands, hooks or permissions. Inspect the source before adding one. The [agent-pack example](https://github.com/yzhao062/agent-pack) includes the maintainer’s profile and academic workflows. Fork it to write your own.

```bash
anywhere-agents pack list
anywhere-agents pack list --drift
anywhere-agents pack verify
```

Use `anywhere-agents pack add --help` to select a pack and revision. Adding a multi-pack repository without `--pack` can install every entry. The CLI saves user choices and can update the current project. Review the [pack policies](https://anywhere-agents.readthedocs.io/en/latest/rule-pack-composition/) before applying changes. Even `prompt` can apply updates without stopping for confirmation.

### Fork and Customize

For shared changes, fork this repository and edit the defaults in your fork. Follow the [bootstrap instructions](https://anywhere-agents.readthedocs.io/en/latest/install/#raw-shell) with your fork’s script URL. Pass `OWNER/REPO` to that script on the first run. Check `.agent-config/upstream` after the fetch. Keep your project additions outside the generated files.

<details>
<summary>Files, related projects and support</summary>

The [file guide](https://anywhere-agents.readthedocs.io/en/latest/agents-md/) explains how bootstrap builds `AGENTS.md`, `CLAUDE.md` and `agents/codex.md`. Maintainers update the default [agent-style](https://github.com/yzhao062/agent-style) pack separately. Other tools can read `AGENTS.md`, but this project tests Claude Code and Codex as coordinators.

Yue Zhao maintains this setup for research and software development at USC, including work on [PyOD](https://github.com/yzhao062/pyod). See [Contributing](CONTRIBUTING.md) for support scope and the [changelog](CHANGELOG.md) for released and unreleased work.

</details>

## License

[Apache 2.0](LICENSE) · [Back to top](#readme-top)
