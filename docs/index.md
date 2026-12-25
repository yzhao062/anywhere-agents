---
title: anywhere-agents
hide:
  - toc
---

# One harness for Claude Code and Codex. { .aa-title }

<div class="aa-note" markdown="1">

**Highly personalized.** This is [Yue Zhao](https://yzhao062.github.io)’s daily setup for research and software development. Applying it replaces the project’s `AGENTS.md` and changes settings in your home directory, including shell permissions, hooks and model choices. **A test repository still shares your user settings.**

</div>

Keep a project convention when you switch agents. Either agent can lead the work, choose a skill for the task and ask the other to check a plan or a staged change.

<div class="aa-actions" markdown="1">

[Check defaults](install.md#user-settings-and-permissions){ .md-button .md-button--primary }
[Try a task](#try-a-task){ .md-button }
[中文说明](https://github.com/yzhao062/anywhere-agents/blob/main/README.zh-CN.md)

</div>

[![Example of a missing regression test caught by Codex after a Claude Code fix.](hero.png)](hero.png)

## Quick Install

Preview the launcher with [pipx](https://pipx.pypa.io/). This may download the CLI. You will see only the bootstrap URL, destination and command, without a file diff.

```bash
pipx run anywhere-agents --dry-run
```

**Before applying**, save your instructions in `AGENTS.local.md` and back up your user settings. The [Claude Code defaults](https://github.com/yzhao062/anywhere-agents/blob/main/user/settings.json) allow `Bash(*)` and `PowerShell(*)`. Hooks and [model choices](skills/agent-models.md) affect other projects. The advisor can read your conversation and use extra quota or credits. Bootstrap can also update installed CLIs. Review the [file list and controls](install.md#what-the-bootstrap-does) or use a disposable account.

Install one agent separately. With Git, Python 3.9+, PyYAML and the [platform prerequisites](install.md#prerequisites), run these commands in the target project.

```bash
pipx install anywhere-agents
anywhere-agents
anywhere-agents pack verify
```

On a fresh setup, look for `agent-style` and `aa-core-skills`. [Check the latest report](install.md#verify-the-installation) and the CLI’s final output. Both package launchers fetch the bootstrap script from `main`. Pinning the package does not freeze your rules. Claude Code’s session hook refreshes configured projects. Codex follows the bootstrap instructions in `AGENTS.md`.

**Before starting Codex**, set `project_doc_max_bytes = 262144` at the top level of `~/.codex/config.toml`. The default rules can exceed the usual 32 KiB limit. Inspect the [guard command](codex.md) before trusting it. With an existing Codex home, Bash can register the guard. PowerShell does not. Push and publication approval in Codex depends on the conversation.

## Try a Task

In `AGENTS.local.md`, write one rule for your project.

```markdown
For every bug fix, add a regression test.
```

Suppose an empty list causes a division by zero. Ask your lead agent to return `None` for this input. Check `git diff --cached` when the fix is staged. Request an independent review to catch missing behavior or tests.

=== "Claude Code leads"

    Enter `/vet` in Claude Code. With the defaults, relay the prepared review prompt to Codex. Bring the findings back to Claude Code to check and revise the fix.

=== "Codex leads"

    Enter `$implement-review` in Codex. With the defaults, relay the prepared prompt to Claude Code. Codex checks the findings and revises the change.

For a plot from results, ask for a chart with runnable code. If you need a system diagram, specify its format. The [router](skills/my-router.md) checks project routes and installed descriptions. A local skill can match even without a table entry.

## Review With a Second Model Family

By default, you relay the prompt. With authenticated CLIs, `/vet auto both` in Claude Code requests Codex and Agy. In Codex, `$implement-review auto both` requests Claude Code and Agy. The `all` option adds Grok. [Compare reviewers and channels](skills/implement-review.md).

**Check what you can share.** Automated reviewers can run tools unattended. Codex works in the checkout. Other reviewers can receive the entire Git index, including tracked files outside the diff. A disposable snapshot does not restrict access to your machine.

For independent work such as splitting source checks across several Agy workers, use [`prun`](skills/prun.md). The lead assigns work and integrates the results. Workers cannot serve as independent reviewers. A named worker pool replaces the default. Automatic delegation requires personal opt-in.

### Quota and Session Checks

The [session banner](session-banner.md) shows available skills and setup issues. In Claude Code, the status line reports remaining quota when readings are available. Run `python .agent-config/repo/scripts/agent-quota.py` in a configured project for the expanded view. Check the age of each reading.

Agy reads usage from its CLI. Its Gemini and Claude/GPT pools have separate limits. The status line uses cached readings while a background helper refreshes them.

For Claude, the expanded view reads the newest usable sample from `~/.claude/rate-limits-cache.json` or the optional VibeSignal cache at `~/.vibesignal/claude-quota.json`. It compares sample timestamps and keeps the status line on a tie. Set `VIBECODING_SIGNAL_DIR` for a custom VibeSignal directory or `CLAUDE_RL_CACHE` to read just one file. This check makes no Claude request. Brackets show the age of the sample.

## Customize the Harness

| Goal | Where to start |
|---|---|
| Keep your rules through a refresh | [Project files and precedence](agents-md.md) |
| Choose which models work on a task | [Model registry](skills/agent-models.md) |
| Add a skill or keep a local override | [Skill lookup](skills/index.md#skill-lookup-order) |
| Share defaults across repositories | [Pack selection](rule-pack-composition.md#select-packs-for-a-project) |
| Check what an approval prompt covers | [Guard hook](guard-hook.md) |
| Remove recorded pack files | [Cleanup and its limits](install.md#uninstalling) |

## Pack Management CLI

Use the Python CLI to manage packs. `anywhere-agents pack list` shows explicit user and project selections, which may be empty on a default installation. `anywhere-agents pack verify` checks what the project has deployed. It can query remotes and update revision records.

Use `packs:` in `agent-config.yaml` for shared choices. Inspect a pack’s source before adding it. Active packs can install executable skills and hooks. Even a policy called `prompt` can apply updates automatically. See [update policy](rule-pack-composition.md#update-policy) and the [FAQ](faq.md).

## About

[Yue Zhao](https://yzhao062.github.io) maintains this harness for work at USC, including [PyOD](https://github.com/yzhao062/pyod). Other clients may read `AGENTS.md`. The supported leads here are Claude Code and Codex.

[Changes and releases](changelog.md) · [Source](https://github.com/yzhao062/anywhere-agents) · [Apache 2.0](https://github.com/yzhao062/anywhere-agents/blob/main/LICENSE)
