# Install

**One harness for Claude Code and Codex.**

!!! warning "Highly personalized"
    Yue Zhao ships the rules, permissions, model choices and review workflow he uses. Bootstrap rewrites the project’s `AGENTS.md` and changes settings in your home directory, even in a test repository. The [Claude Code user settings](https://github.com/yzhao062/anywhere-agents/blob/main/user/settings.json) include `Bash(*)` and `PowerShell(*)` allow rules. Read [what changes](#what-the-bootstrap-does) before applying them. The configured advisor and automated reviewers can use extra quota or credits. To try the full setup in isolation, use a disposable user account or virtual machine.

Either agent can lead the work. Install and sign in to the one you use separately. Run `anywhere-agents` from the project you want to configure.

## Preview First

With [pipx](https://pipx.pypa.io/) installed, run this from the project root.

```bash
pipx run anywhere-agents --dry-run
```

The package runner may download the CLI. In preview mode, the CLI prints the bootstrap URL, destination and command without downloading or running the script. This preview does not compute a file diff. Both package launchers fetch the [bootstrap script](https://github.com/yzhao062/anywhere-agents/tree/main/bootstrap) from `main` when you apply. Pinning the launcher version alone leaves that script free to change.

Save existing instructions, settings and hooks before the first run, including ignored files and user settings. Move any project rules you want to keep from `AGENTS.md` into `AGENTS.local.md`. Keep project-specific Claude Code settings in `.claude/settings.local.json`. The [file reference](agents-md.md#which-files-each-agent-discovers) explains which overrides agents read automatically.

## Prerequisites

Use Git 2.25 or newer, network access to the selected sources, and a Python interpreter with PyYAML for pack composition. The Python package requires Python 3.9 or newer and depends on PyYAML 6 or newer. Python 3.11 or newer also lets the model sync step validate Codex TOML edits.

The shell script discovers Python separately from pipx. Set `ANYWHERE_AGENTS_PYTHON` to the absolute path of the interpreter you want it to use. If that interpreter lacks PyYAML, bootstrap tries a user-level pip install. A failed setup can leave a partial refresh. Check the [run report](#verify-the-installation).

Use Bash on macOS and Linux. On Windows, both launchers support PowerShell. The Python CLI also selects Bash when it detects Git Bash. Choose **one** installation path below.

## PyPI

Use the Python CLI for ongoing work, pack management and cleanup. Installing the launcher with pipx gives it its own environment. Run the second command to apply the harness to the current project.

```bash
pipx install anywhere-agents
anywhere-agents
```

For a single run, use `pipx run anywhere-agents`. You can also install with `uv tool install anywhere-agents` or use `pip install anywhere-agents` in a virtual environment. The Python CLI follows bootstrap with a pass that reconciles user pack choices with this project. That pass can write `agent-config.yaml` and use the composer bundled in the installed Python package.

## npm

With Node.js 14 or newer, preview from the project root.

```bash
npx anywhere-agents --dry-run
```

After reviewing the defaults, apply them with the same launcher.

```bash
npx anywhere-agents
```

Alternatively, install the launcher once with `npm install -g anywhere-agents`. It runs the shell bootstrap directly. The `pack` and `uninstall` subcommands need the Python CLI. Both packages install an executable named `anywhere-agents`. Use `pipx run anywhere-agents pack verify` to select the Python CLI explicitly.

## Raw Shell

If you prefer to inspect the script locally, download it first. Read the saved file before running the last line. These commands run the bootstrap step alone. Use them in a consumer project, never in the source checkout of `anywhere-agents`.

**Using a fork?** First update both script URLs in your fork’s `AGENTS.md` and [regenerate the agent files](https://github.com/yzhao062/anywhere-agents/blob/main/CONTRIBUTING.md#how-to-fork-and-customize). Later sessions use those URLs. The packaged launchers always download the script from the public project.

Replace `yzhao062/anywhere-agents` in the download URL with your fork’s `OWNER/REPO` and pass that same name to the script on the first run. Changing the download URL alone leaves the default upstream unchanged. For the last line below, use `bash .agent-config/bootstrap.sh OWNER/REPO` or, in PowerShell, `& .\.agent-config\bootstrap.ps1 OWNER/REPO`. Check `.agent-config/upstream` after the fetch.

=== "macOS / Linux"

    ```bash
    mkdir -p .agent-config
    curl -fsSL https://raw.githubusercontent.com/yzhao062/anywhere-agents/main/bootstrap/bootstrap.sh -o .agent-config/bootstrap.sh
    bash .agent-config/bootstrap.sh
    ```

=== "Windows (PowerShell)"

    ```powershell
    New-Item -ItemType Directory -Force -Path .agent-config | Out-Null
    Invoke-WebRequest -UseBasicParsing -Uri https://raw.githubusercontent.com/yzhao062/anywhere-agents/main/bootstrap/bootstrap.ps1 -OutFile .agent-config/bootstrap.ps1
    & .\.agent-config\bootstrap.ps1
    ```

## What the Bootstrap Does

### Project Files

Bootstrap fetches a sparse checkout into `.agent-config/repo/`. It combines shared instructions with selected rule packs in `AGENTS.md`, then generates `CLAUDE.md` and `agents/codex.md`. Hand-written copies of the latter two survive a refresh if they lack the generated-file header. An existing `AGENTS.md` does **not** have that protection.

The default packs supply `agent-style` writing rules and `aa-core-skills` workflows. Bootstrap deploys skills in `.claude/skills/`, refreshes same-named command pointers in `.claude/commands/` and merges [project settings](https://github.com/yzhao062/anywhere-agents/blob/main/.claude/settings.json). The composer links eligible skills into `.agents/skills/` on macOS and Linux. Windows users can still follow the paths in the [skills reference](skills/index.md#skill-lookup-order).

Bootstrap updates `.gitignore` and normally seeds `todo/README.md` if absent. Files already tracked by Git stay tracked. See [Consumer Repo Layout](agents-md.md#consumer-repo-layout) for the file tree.

### User Settings and Permissions

The following changes can affect other repositories on the same machine. Check the defaults you want to keep before the next refresh.

| Scope | What to review |
|---|---|
| Claude Code | Bootstrap merges `~/.claude/settings.json`, installs guard and session hooks in `~/.claude/hooks/`, and installs status line and quota scripts. The merge can replace hook lists, add shell grants and retire older approval entries for local Git operations and recursive deletion. Compare your previous hooks and permissions with the result. |
| Models | The [registry](https://github.com/yzhao062/anywhere-agents/blob/main/user/agent-models.json) sets the model and effort for each role. Claude Code receives its settings through the merge. Where the corresponding homes exist, bootstrap also attempts to sync interactive settings in `~/.codex/config.toml` and `~/.gemini/antigravity-cli/settings.json`. Set `AGENT_MODELS_SYNC=off` in the environment to skip these last two writes. Claude Code settings and hooks still apply. |
| Claude Code advisor | The default advisor can read the conversation and use additional quota or credits. To disable it persistently, set `CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1` in the `env` block of `~/.claude/settings.json`. Bootstrap can restore the advisor after `/advisor off`. |
| Codex hooks | The Bash bootstrap registers the guard in an existing Codex home when Python is available. Inspect the command before choosing Trust in Codex. PowerShell bootstrap does not register that hook. Codex relies on chat approval where Claude Code can show a hook approval prompt. |
| CLI updates | Bootstrap can update a global npm install of Codex and an existing Grok CLI. Set `ANYWHERE_AGENTS_CODEX_AUTO_UPDATE=off` or `ANYWHERE_AGENTS_GROK_AUTO_UPDATE=off` in the environment to skip the respective updater. Bootstrap can reset a legacy `autoUpdates: false` in `~/.claude.json`. Use `DISABLE_AUTOUPDATER=1` for Claude Code. |

See the [guard rules](guard-hook.md), [model commands](skills/agent-models.md) and [settings merge](agents-md.md#settings-merge-user-level-files-and-the-ledger) for details. Automatic review and worker commands can run tools without interactive prompts. Read the [review](skills/implement-review.md) and [parallel work](skills/prun.md) instructions before enabling them on private material.

## Verify the Installation

Open `.agent-config/last-run.json`. Check that the timestamp matches this run, `completed` is true, and `last_phase` is `finalize`. Review the step results and warnings. The report covers the shell bootstrap. Check the Python CLI’s final output too, since its later reconciliation can change the result.

Inspect the generated rules and user settings. In a Git repository, `git status --short` shows tracked changes and untracked files but omits ignored paths by default. Start a fresh session and ask the agent which local rules and skills it found. The [session banner](session-banner.md) can flag version and configuration problems.

With the Python CLI, audit the selected packs.

```bash
anywhere-agents pack verify
```

On a fresh default installation, look for `agent-style` and `aa-core-skills`. The command `anywhere-agents pack list` shows explicit user and project selections and can be empty even when both defaults are deployed.

The verification step leaves deployed files alone. It can contact remotes for mutable refs and record the latest known revisions in `.agent-config/pack-lock.json`.

## Customize Packs

Use `packs:` in `agent-config.yaml` for project choices and `agent-config.local.yaml` for machine-specific choices. A rule pack contributes text to the instructions. An active pack can install skills, commands, hooks or permissions. Review its source before adding it.

The Python CLI’s `pack add` records the selection in user configuration. In a bootstrapped project it also updates the project manifest and deploys the pack. Without `--pack`, a repository with several packs can install all of them. Use `--ref` to select a revision. See the [pack guide](rule-pack-composition.md) for the manifest and selection rules.

| Update policy | Behavior when the selected revision changes |
|---|---|
| `auto` | Refresh silently. Only passive entries allow this policy. |
| `prompt` | Report and apply by default. The name does not guarantee a confirmation prompt. |
| `locked` | Stop on drift. |

## Installing the Agents

Install [Claude Code](https://code.claude.com/docs/en/setup) or [Codex](https://developers.openai.com/codex/cli/) with its own installer. The harness does not provide accounts or credentials.

### Claude Code

Prefer the native installer. Use `claude doctor` to inspect the installation and `claude update` to check for updates. The `SessionStart` hook refreshes configured projects. Restart the session to pick up changes to `CLAUDE_CODE_EFFORT_LEVEL`, which takes precedence over interactive effort choices. See the [model registry guide](skills/agent-models.md) for worker and advisor settings.

### Codex

Codex reads `AGENTS.md` and follows its bootstrap instructions. The installed guard does not run a session-start refresh. Set `project_doc_max_bytes = 262144` at the top level of `~/.codex/config.toml` so composed rules fit. The model sync does not set this budget. See [Codex](codex.md) for configuration, skill discovery and hook trust.

## Updating

Rerun `anywhere-agents` at the project root for a manual refresh. With pipx, use `pipx upgrade anywhere-agents` to update the Python launcher and its bundled composer. To run a previously downloaded script directly, use `bash .agent-config/bootstrap.sh` or `& .\.agent-config\bootstrap.ps1` in PowerShell. The script fetches the configured upstream. Near the end of a refresh, bootstrap copies both scripts from that checkout for the next run.

## Uninstalling

Back up any local edits. Before deleting `.agent-config/`, run the Python CLI in the project root. It needs the uninstall code and ownership records in that directory.

```bash
anywhere-agents uninstall --all
```

The command removes recorded pack outputs where their contents still match and releases the project’s share of user-level files. It can leave modified outputs in place and report drift. A partial cleanup can leave merged permissions in settings. Check the reported paths before continuing.

**Pack cleanup does not restore the previous machine configuration.** Compare your backups against project rules, settings, command pointers, hooks, model settings and ignore entries. Preserve files that other projects still need. Retire the bootstrap instructions and project cache if you are leaving the harness, since another refresh can reinstall declared packs. Remove the launcher separately with `pipx uninstall anywhere-agents` or `npm uninstall -g anywhere-agents`, according to how you installed it.

## Troubleshooting

- **Python cannot import YAML.** Check the interpreter selected by `ANYWHERE_AGENTS_PYTHON`. On Windows, `py -3` can help locate an interpreter when `python` resolves to the Store shim. An incomplete refresh can preserve the previous composed rules. Fix the dependency and rerun before relying on the generated files.
- **The script download fails.** Check the URL from `--dry-run` and your access to GitHub. In PowerShell, follow your organization’s script execution policy.
- **A hook blocks an edit.** Read the suggested rewrite. The [guard guide](guard-hook.md#escape-hatches) explains per-rule controls and the distinction between a denied command and a request for approval.
