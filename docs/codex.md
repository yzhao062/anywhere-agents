# Codex

Codex can lead a task or review another agent's work. Use `$implement-review` for [reviews](skills/implement-review.md) and `$prun` for [parallel tasks](skills/prun.md). With no reviewer preference, Codex asks Claude Code for a review. When Claude Code leads, it asks Codex. The [model registry](skills/agent-models.md) sets the model and effort for each role.

## Example `config.toml`

Edit `~/.codex/config.toml` on macOS and Linux or `%USERPROFILE%\.codex\config.toml` on Windows. Use a configuration like this one.

```toml
# model and model_reasoning_effort: written here by bootstrap from the registry
# (agent_models.py sync); do not keep a second copy by hand.
approval_policy = "on-request"
project_doc_max_bytes = 262144

[features]
fast_mode = false
```

This example uses the default service tier. Choose the approval policy and sandbox for your own interactive sessions. The automated review dispatcher supplies its own execution settings.

Bootstrap runs `agent_models.py sync`, which sets the top-level `model` and `model_reasoning_effort` in that file to the registry's interactive Codex values and leaves every other key alone (it keeps a `config.toml.agent-models.bak` copy of the file it rewrote). `sync` leaves the model untouched when the file sets a `model_provider` other than `openai`, because the registry's model names belong to the default provider. It leaves the whole file as it is, and says so, when it cannot check its own edit: a layout its line editor does not handle, or a Python before 3.11, which has no TOML parser. `AGENT_MODELS_SYNC=off` in the environment skips the step. For lasting changes, update the registry in your fork.

## The Byte Budget

Codex limits the combined size of the instruction files it discovers (`AGENTS.override.md` or `AGENTS.md` at each level, root first) to `project_doc_max_bytes`, 32 KiB by default. The root file is read first and truncated to what remains of the budget, with a warning that only tracing-level logging shows. Later files in the chain are dropped once the budget is spent. Composing packs can push the project file over that default. Set `project_doc_max_bytes = 262144` for interactive sessions. The banner flags a missing or smaller value.

`dispatch-codex` passes `-c project_doc_max_bytes=262144` on its own command line, beside `developer_instructions`, because a review runs under `--ignore-user-config` by default and a value in `config.toml` alone would not survive that flag. Use the file setting for interactive sessions. Codex discovers `AGENTS.override.md`, then `AGENTS.md`, per directory from the repo root to the working directory. It never reads `AGENTS.local.md` or `agents/codex.md` on its own. The shared rules direct Codex to read `AGENTS.local.md` after `AGENTS.md`. Put your project overrides there. The generated `agents/codex.md` applies only where a rule or a person points to it.

## Models and CLI Floors

A first-turn error asking for a newer Codex version can indicate a mismatch between the installed CLI and the selected model. Check `codex --version`, update the CLI with its original installation method and retry. The [session banner](session-banner.md) checks the version against minimums in [the renderer](https://github.com/yzhao062/anywhere-agents/blob/main/scripts/render_banner.py). Those checks reflect tested generations and do not guarantee access to a model on your account.

The registry supplies the review model unless a per-run override applies. To check which model a review actually used, inspect its `review-model` file. The resolver's `doctor` command compares configuration with the registry. Its `verify` command runs CLI probes that can consume quota.

## Effort Ladder

Use `codex debug models` to inspect the CLI's cached catalog and look for `supported_reasoning_levels` on the model you plan to use. The [shared rules](https://github.com/yzhao062/anywhere-agents/blob/main/AGENTS.md#environment) reserve `ultra` for work where you authorize automatic delegation. Check the recorded mode in a session's `multi_agent_mode` field alongside its `payload.model` and `payload.effort` if the session provides them.

A review inherits the interactive effort unless the registry specifies a reviewer override. The review skill lets the coordinator raise the effort for one round with `CODEX_DISPATCH_REASONING` when the change warrants it. Treat the registry value as the minimum.

## Service Tiers

The project's default is to leave `service_tier` unset and set `[features] fast_mode = false`. Check the [pricing](https://learn.chatgpt.com/docs/pricing) and [speed](https://learn.chatgpt.com/docs/agent-configuration/speed) documentation before selecting a faster tier. The banner displays the configured tier and fast-mode setting without enforcing either.

## The Dispatcher and User Config Isolation

By default `dispatch-codex` passes `--ignore-user-config` to `codex exec`, so a review does not inherit the interactive tier or MCP servers. The dispatcher passes the model, the reasoning effort, and the byte budget itself. Without the model, a review would run on the model Codex recommends, which the service chooses and can change. Both values come from the registry at run time, through `scripts/agent_models.py`, which the dispatcher finds by walking up from its own directory. The order for each is the per-run override (`CODEX_DISPATCH_MODEL`, `CODEX_DISPATCH_REASONING`), then the registry's Codex reviewer row, then the top-level `model` and `model_reasoning_effort` in `$CODEX_HOME/config.toml`, which bootstrap syncs from the registry and which are read back out because isolation drops them. With no source the dispatch exits with a message that names the registry; no model or effort is written into the script as a fallback. A config value counts only when it is quoted and made of `A-Za-z0-9._:/-`. Under a top-level `model_provider` other than `openai`, the config model is set aside: isolation drops the provider, and its model names would reach the default one.

A value counts only when Codex reports it ran on it. After the run the dispatcher reads the `model:` and `reasoning effort:` header lines `codex exec` prints and writes `<state-dir>/review-model` with the requested model and effort, the source of each, and the actual values with a status of `ok`, `mismatch`, or `unknown`. A difference prints `MODEL-MISMATCH` on stderr, and a header that cannot be read prints `MODEL-UNVERIFIED`; neither changes the exit code. `agent_models.py doctor` compares the live configs with the registry, and `verify` launches each CLI once and reads back what it ran on. `CODEX_DISPATCH_ISOLATE_MCP=off` restores the full user config, model and tier included, while the explicit byte budget still applies. Hardcoding `fast` into the isolated path was avoided deliberately, since it would fail every round for an account without the tier.

## Repository Skills

Codex discovers repository skills only under `.agents/skills/`, from the working directory up to the repository root. Bootstrap deploys every pack skill to `.claude/skills/<name>/`, and a project keeps its own skills in `skills/<name>/`. On macOS and Linux, the composer therefore links both kinds after each committed compose. A pack skill whose effective hosts include `codex` (an entry's own `hosts:` overrides its pack's) gets `.agents/skills/<name>` pointing at `../../.claude/skills/<name>`. A project-local skill gets `.agents/skills/<name>` pointing at `../../skills/<name>`. The links are relative, so Codex reads the copy that bootstrap just refreshed or the file the project just edited, and no second copy can fall behind. `aa-core-skills` and agent-pack's `acad-skills` declare both hosts.

A skill is project-local when `skills/` and `skills/<name>/` are real directories, `skills/<name>/SKILL.md` is a regular file, and the name starts with a letter or digit and holds only letters, digits, `.`, `_`, and `-`. A symlink at any of the three paths is skipped, so a link never leads Codex out of the repository through a second hop, and a directory under another name is skipped without a report. When a name exists both ways, the link points at the project-local copy, which is the copy the lookup order in `AGENTS.md` gives every agent. A project-local skill added between sessions is linked by the next bootstrap, with or without a pack change. The one exception is a project that opts out of every pack with `packs: []`: its compose returns before the link pass, so nothing is linked or removed there.

The composer owns a link only when `.agents/skills/.gitignore` lists its name. That file starts with `# Managed by anywhere-agents; regenerated on every compose.` and ignores itself and every owned link, so `git status` stays clean. An owned link that points at the other kind of copy is replaced in the same run, and the summary reports it as retargeted. Every other entry stays untouched, and the compose summary names it with the reason: a path git tracks, a name that differs only by case, a directory or file already at the name, or a link the composer did not create. A link made by hand to the pack copy therefore keeps hiding a project-local skill of the same name until someone removes it. Nothing under `.agents` changes when git cannot report what is tracked. The same holds when a parent directory or the ignore file is a symlink, is tracked, or is not in the managed format; the next compose tries again.

Uninstall removes an owned link once what it points at is gone: the `.claude/skills/<name>` directory for a pack skill, and for a project-local one the layout described above, so a skill directory that was replaced by a symlink loses its link too. A completed `uninstall --all` also removes the links to project-local skills that still exist, since the links are the tool's and the skills are the project's. A link that should have gone and could not be removed turns a `clean` or `no-op` uninstall into `partial-cleanup`; a `drift` or `malformed-state` result stays as it is, and the detail line names the link. An uninstall that stops on drift or on a malformed state keeps every link whose target is still there.

A repository that ships skills from its own `skills/` directory and is never composed, such as this one, carries one tracked link instead: `.agents/skills -> ../skills`. It covers every skill in the directory, including one added later.

If a tool imports copies into `.agents/skills/`, a copy can block the corresponding managed link. Move the imported copy aside and rerun bootstrap to let the composer create the link. Back up local changes to deployed skills before resolving a drift warning. Keep project-owned skills under `skills/<name>/`, where the project controls the files.

Windows gets no links in this release, and the compose summary says so whenever a Codex-eligible pack skill or a project-local skill exists. A Windows run also leaves alone any link that an earlier run on another platform created. What Codex reads is as current as the last bootstrap run. Claude Code runs bootstrap at session start through its hook; a Codex session runs it when it follows the block at the top of `AGENTS.md` (see [Hooks](#hooks)).

## Hooks

The Bash bootstrap can register `guard.py` in an existing Codex home. Codex runs the hook after the user trusts it. The PowerShell bootstrap does not register it. See [Guard Hook](guard-hook.md#under-codex) for the differences from Claude Code. Codex still follows the bootstrap instructions in `AGENTS.md` at session start and prints the [session banner](session-banner.md) on its first reply.

## The MCP Route (Retired)

The harness no longer requires a Codex MCP server in Claude Code. By default, you relay the review prompt yourself. With automatic dispatch enabled, a Codex review uses `codex exec`.
