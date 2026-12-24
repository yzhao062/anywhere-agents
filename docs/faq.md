# FAQ

## Before You Install

??? question "Which defaults should I review first?"
    This harness reflects the maintainer's personal workflow. Review the [user settings](https://github.com/yzhao062/anywhere-agents/blob/main/user/settings.json), [project defaults](https://github.com/yzhao062/anywhere-agents/blob/main/.claude/settings.json) and [model registry](skills/agent-models.md). The shared Claude Code settings include broad shell permissions, an advisor, hooks and a status line. A bootstrap in one repository can affect other projects that use the same account. An advisor call can use extra quota and reads the conversation. [Install from your fork](install.md#raw-shell) if you want different shared defaults across projects.

??? question "Which agents can lead a task?"
    Claude Code and Codex can both coordinate work. Agy and Grok can run as headless reviewers or workers. Other tools may read `AGENTS.md`, but support for skill discovery, settings and hooks depends on the host.

??? question "Should I install from PyPI or npm?"
    Choose the Python CLI for pack management, deployment checks and uninstall. The npm wrapper can run the shell bootstrap on its own. It delegates pack and uninstall commands to a Python installation of `anywhere-agents`. Both wrappers fetch bootstrap from upstream by default, so the package version alone does not pin the rules and skills. See [Install](install.md).

??? question "Can I use selected rules or skills without bootstrap?"
    Yes. Copy the rules or skills you need into your own setup. Check relative paths and dependencies. For example, review dispatchers use the model registry and helper scripts. Copying the whole `AGENTS.md` also copies the instruction to run bootstrap.

## Project Configuration

??? question "Where should I put my own instructions?"
    Bootstrap rebuilds `AGENTS.md` from upstream and selected packs. Put local instructions in `AGENTS.local.md`, which survives a refresh. Use `agent-config.yaml` for shared pack choices and `agent-config.local.yaml` for this checkout. See [Configuration precedence](agents-md.md#section-by-section).

??? question "How do I update several projects?"
    Each checkout refreshes independently. Claude Code uses its SessionStart hook. Codex follows the bootstrap instructions in `AGENTS.md`. To refresh now, run `anywhere-agents` in each project root. Inspect `.agent-config/last-run.json` and the [session banner](session-banner.md) for incomplete refreshes.

??? question "Why did a pack change without a confirmation prompt?"
    The `prompt` policy normally applies pending updates during composition. For a remote pack, set `update_policy: locked` on its source selection if a change from the recorded commit should stop the refresh. The manifest rejects `auto` on active entries. See [Update policy](rule-pack-composition.md#update-policy).

??? question "How do I skip pending pack updates once?"
    Set `ANYWHERE_AGENTS_UPDATE=skip` before starting the CLI. Bootstrap can still write settings and project files. The Python CLI passes `--no-apply-drift` to its post-bootstrap repair step, so use the environment variable to cover the initial shell step too. For a preview of the bootstrap command, run `anywhere-agents --dry-run`.

??? question "Do my scripts need to replace pack verify --fix or pack update?"
    The Python CLI still accepts both. Run `anywhere-agents` for a full refresh. Use `anywhere-agents pack verify` to check deployment or `anywhere-agents pack update <name>` to target one pack's pending update.

??? question "How do I debug a skill that is not dispatching?"
    Check `my-router`'s lookup order:

    1. `skills/<name>/SKILL.md` in the project (project-local override).
    2. `.claude/skills/<name>/SKILL.md` (pack-deployed copy).
    3. `.agent-config/repo/skills/<name>/SKILL.md` (bootstrapped copy).
    4. Installed agent-platform plugins (e.g., Claude Code plugin skills).

    Compare the requested output with `routing-table.local.md`, the `## Routing` section in `AGENTS.local.md` and the [shipped table](skills/references/routing-table.md). A more specific local skill can win without a row. Check that its description says when to use it and that the requested format fits.

## Reviews and Workers

??? question "Who reviews my changes?"
    With the shipped reviewer preference, Claude Code asks Codex and Codex asks Claude Code. The default channel prepares a prompt for you to relay manually. Use `/vet auto` in Claude Code or `$implement-review auto` in Codex to dispatch via CLI. The [review guide](skills/implement-review.md) lists the pairs selected by `both` and the three reviewers selected by `all`. Automated reviewers can run commands unattended, so check what you are sharing before you start.

??? question "How do I use Gemini as the reviewer?"
    Install and authenticate the Antigravity CLI (`agy`). Request `/vet auto agy` in Claude Code or `$implement-review auto agy` in Codex. With `IMPLEMENT_REVIEW_DEFAULT_CHANNEL=auto`, omit `auto`. The [Agy dispatcher](skills/references/agy-backend.md) checks the account's model list against the registry family and records any fallback in its review state.

??? question "Can the harness delegate work automatically?"
    The primary can distribute independent tasks when your request or standing personal instructions authorize the tools, accounts and material. A project cannot grant standing permission. Name a pool to limit a run, for example `/prun agy claude`. Grok workers require an explicit request. See [parallel work](skills/prun.md).

??? question "Why can the Agy quota be a few minutes old?"
    Antigravity's [`/usage` command](https://antigravity.google/docs/cli/commands/usage) refreshes quota metadata from the backend. `agy -p "/usage" --output-format json` starts no agent turn and reports zero tokens, but it is still a network request. Running it synchronously would add several seconds to every Claude Code status render. `statusline.py` therefore reads `~/.claude/agy-quota-cache.json` and starts one bounded background refresh at most every five minutes. `@2m` means the cache was written two minutes ago. `agy` is the compact Gemini-pool reading; the standalone `agent-quota.py` command also shows the separate Claude/GPT pool. The lock and last-attempt timestamp prevent concurrent queries and retry storms after a failure.

    Set `AGY_QUOTA_TTL_SECONDS` to change the refresh interval, `AGY_QUOTA_TIMEOUT_SECONDS` to change the query timeout, or `AGY_QUOTA_CACHE` to move the cache. These affect quota display only; they never stop or modify an existing Agy session.

## Hooks and Permissions

??? question "Which guard checks can I turn off?"
    The [guard settings](guard-hook.md#escape-hatches) cover writing style, compound `cd`, nested `git init` and the session banner. Use the narrowest applicable switch. The Claude Code configuration in `~/.claude/settings.json` applies across projects. Removing a hook there affects other checkouts, and a future bootstrap can reinstall it.

??? question "What is the [agent-style] line on prose edits?"
    The optional `agent-style` Python package provides [writing suggestions](guard-hook.md#why-the-style-advisory-reports-and-does-not-block) on Claude Code file edits. For example, it can flag long sentences or repeated qualifications. The advisory lists up to five findings and allows the edit. A separate banned-word check can block a write. The hook needs an interpreter that can import the package. Installing the passive writing pack alone leaves out the detectors.

??? question "Why does a denied command include a suggested rewrite?"
    A message such as `Compound cd command blocked. Suggested rewrite: git -C papers/foo status` gives the agent a way to continue. A push or release requires user approval instead.

??? question "Does the guard always ask before a push?"
    `AGENTS.md` requires explicit approval before a push or publication. The Claude Code guard asks on recognized shell commands. It cannot interpret every script or wrapper. Codex relies on approval in the conversation for these operations. The guard leaves local operations such as commits and resets to the applicable user and project instructions. See [Guard Hook](guard-hook.md).

## Releases and Support

??? question "Is this maintained?"
    The maintainer uses this harness daily. Bug fixes and documentation improvements are welcome. A fork gives you control over defaults tailored to your own workflow.

??? question "What does the version number mean?"
    The source tag and the PyPI and npm packages share a version number. Compare the [changelog](changelog.md) with the source revision in `.agent-config/repo/` to distinguish releases from changes on `main`.

??? question "Bootstrap exits with `git is not installed` or `git X.Y is too old`. What changed?"
    Bootstrap needs `git >= 2.25` because the clone uses `git clone --filter=blob:none --sparse`; `--sparse` is the Git 2.25 floor (2020-01-13), while `--filter=blob:none` is the older partial-clone option (Git 2.19+). The check runs before any `git` invocation in both the fresh-clone and existing-repo refresh paths.

    On failure, bootstrap exits non-zero with a platform-specific install line:
    - macOS: `brew install git`
    - Debian / Ubuntu: `sudo apt update && sudo apt install -y git`
    - Windows: `https://git-scm.com/download/win`

    Unparseable `git --version` strings (alpha builds, distro suffixes like `2.30.1.windows.1` or `(Apple Git-141)`) default-pass with a stderr warning so unusual systems with modern git are not blocked. If you have a modern git that the parser cannot read and the preflight still refuses to run, set `AGENT_CONFIG_SKIP_GIT_PREFLIGHT=1` as a one-shot escape hatch and file an issue with the version string the parser missed.

??? question "Where can I report bugs or propose changes?"
    - Bugs and clear fixes → [GitHub Issues](https://github.com/yzhao062/anywhere-agents/issues) or PR.
    - Feature requests that do not match the author's workflow → fork and maintain your own version; pull upstream fixes as they land.
    - Documentation improvements → always welcome via PR.

    See [CONTRIBUTING.md](https://github.com/yzhao062/anywhere-agents/blob/main/CONTRIBUTING.md).
