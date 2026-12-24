# FAQ

??? question "Why does `anywhere-agents` apply drift automatically now?"
    v0.6.0 inline-apply default. The canonical bare-command path applies prompt-policy drift on mutable refs and prints a stderr summary line per affected pack of the form `applied 1 update for <pack> @ <ref>: <old> -> <new>`. The previous v0.5.x message (`ℹ N updates available — run pack verify --fix`) was misleading: `pack verify --fix` did not actually apply prompt-policy drift, only `pack update` did. v0.6.0 collapses the split: the canonical bare command does the apply.

    Per-run skip is available via `ANYWHERE_AGENTS_UPDATE=skip` env var (v0.5.0 contract preserved) or the new `--no-apply-drift` CLI flag (the flag wins when both are set). Durable fail-closed: pin `update_policy: locked` in `agent-config.yaml` for any pack where you want the run to fail rather than apply.

??? question "I have CI scripts using `pack verify --fix` or `pack update` — do they break?"
    No. Both commands are compatibility aliases that continue to work through all v0.x. Each alias prints a one-line stderr notice pointing at `anywhere-agents`, then executes the canonical apply path. The stdout state is byte-identical with the canonical command, so CI scripts that pipe stdout are unaffected.

    Removal is allowed only at v1.0 with explicit CI-migration guidance. The `pack update <name>` selective-apply form survives as a power-user verb that applies drift only for the named pack and prints the stderr summary for that pack alone.

??? question "How do I prevent automatic drift apply?"
    Three options, ordered from per-run to durable:

    1. **Per-run env var (v0.5.0 contract):** `ANYWHERE_AGENTS_UPDATE=skip anywhere-agents` reports drift but skips application. The pack-lock and deployed files are unchanged for the run.
    2. **Per-run CLI flag (new in v0.6.0):** `anywhere-agents --no-apply-drift` has the same effect. The flag wins when both the env var and the flag are set.
    3. **Durable per-pack pin:** `update_policy: locked` in `agent-config.yaml`. The composer fails closed on any drift for that pack with a clear delta. This is the right choice for content that must never auto-refresh.

??? question "My pack manifest fails to parse with an `update_policy: auto` error — what changed?"
    v0.6.0 restores a parse-time rejection that v0.5.0 silently dropped. `update_policy: auto` is no longer accepted on active entries (kind: `hook` | `skill` | `permission` | `command`). The trust-model paragraph at `pack-architecture.md` line 208 has always stated that active entries cannot use `auto`; the v0.6.0 release re-aligns the parser with the documented contract.

    Rewrite to `update_policy: prompt` for apply-by-default behavior (the run applies the change inline and prints a stderr summary), or `update_policy: locked` for fail-closed (the run fails with a clear delta on any drift). Passive entries with `update_policy: auto` are still accepted; the boundary is active-only.

    The error message names the pack, the active entry's `files[].to` path, the offending policy literal, and the required rewrite. Maintainer-project scan ahead of the v0.6.0 release found zero hits, so no real consumer is expected to be caught by the rejection.

??? question "Does this work with [agent X]?"
    Primary coordination support is **Claude Code + Codex**. Agy is also a supported headless backend for Gemini review and `prun` workers. The `AGENTS.md` convention is standardized enough that other agents (Cursor, Aider, Gemini CLI) may read it and pick up writing defaults. Skill routing and guard hooks are tuned for Claude Code specifically. Forks can extend support to other agents.

??? question "How do I use Gemini as the `/vet` reviewer?"
    Install and authenticate Google's Antigravity CLI (`agy`), then verify its [headless mode](https://antigravity.google/docs/cli/headless/). If your user-level `IMPLEMENT_REVIEW_DEFAULT_CHANNEL` is `auto`, run `/vet agy`; otherwise run `/vet auto agy`. The longer tokens `/vet gemini` and `/vet antigravity` are aliases. Bare `/vet` still selects Codex.

    The registry (`user/agent-models.json`, see the `agent-models` skill) names the Agy reviewer family, its effort tier, and a fallback family. The default is the newest model of that family the signed-in account lists. Its version comes from the preflight's `agy models` listing, so a new release of the family needs no update here. An account that lists no member of the family falls back to the newest member of the fallback family, and the run records the switch. Override a round with `ANTIGRAVITY_DISPATCH_MODEL`, which runs the named model verbatim, or `ANTIGRAVITY_DISPATCH_EFFORT`. The dispatcher verifies the exact model before the review request and publishes `Review-Antigravity.md`. It uses `accept-edits` plus unattended tool approval inside a disposable staged snapshot, so it can run experiments rather than merely read files. A skill that calls `agy` directly can stay on the same model: `dispatch-gemini.py --print-model` prints the slug and effort a round would run on.

??? question "Why can the Agy quota be a few minutes old?"
    Antigravity's [`/usage` command](https://antigravity.google/docs/cli/commands/usage) refreshes quota metadata from the backend. `agy -p "/usage" --output-format json` starts no agent turn and reports zero tokens, but it is still a network request. Running it synchronously would add several seconds to every Claude Code status render. `statusline.py` therefore reads `~/.claude/agy-quota-cache.json` and starts one bounded background refresh at most every five minutes. `@2m` means the cache was written two minutes ago. `agy` is the compact Gemini-pool reading; the standalone `agent-quota.py` command also shows the separate Claude/GPT pool. The lock and last-attempt timestamp prevent concurrent queries and retry storms after a failure.

    Set `AGY_QUOTA_TTL_SECONDS` to change the refresh interval, `AGY_QUOTA_TIMEOUT_SECONDS` to change the query timeout, or `AGY_QUOTA_CACHE` to move the cache. These affect quota display only; they never stop or modify an existing Agy session.

??? question "What is the difference between `AGENTS.md` and `AGENTS.local.md`?"
    `AGENTS.md` is the shared config synced from upstream. Bootstrap overwrites it on every run — never edit it in a consuming project, or your changes will be lost on the next session.

    `AGENTS.local.md` is your per-project override. Bootstrap never touches it. Use it for project-specific permissions, domain glossaries, or opt-outs from shared defaults.

??? question "How do I disable the guard hook?"
    Three scopes (v0.7.0):

    | Env var (set in `~/.claude/settings.json` under `"env"`) | Disables |
    |---|---|
    | `AGENT_STYLE_HOOK=off` | Writing-style guard and its agent-style advisory (both scan `.md` / `.tex` / `.rst` / `.txt` writes) |
    | `AGENT_COMPOUND_CD_HOOK=off` | Compound-cd guard only (`cd <path> && <cmd>` Bash chains) |
    | `AGENT_CONFIG_GATES=off` | Legacy blanket: writing-style + session banner |

    Per-guard envs are useful in meta-discussion contexts (a style guide that quotes banned words, a CHANGELOG citing one as an example) without turning off the whole suite.

    **Push and publish approval is NOT bypassable by any env.** In Claude Code, no env var disables the `ask` prompt on `git push`, `gh pr create`, `gh pr merge`, `gh pr close`, `gh release create`, `gh repo delete`, `npm publish`, `twine upload`, or the disk-wipe tools `dd`, `mkfs`, and `shred`. Human approval is the contract; these guards have no agent-side reroute. Local steps such as `git commit`, `git reset --hard`, and `rm -rf` do not ask.

    Full removal: in a fork, remove the user-level section of `bootstrap/bootstrap.sh` / `bootstrap.ps1` that deploys `scripts/guard.py`. In a specific project only, remove the `hooks` entry from `~/.claude/settings.json` manually (bootstrap re-installs it on the next run from upstream).

??? question "What is the `[agent-style]` line on some prose writes?"
    An advisory, added in v0.7.13. When the [`agent-style`](https://github.com/yzhao062/agent-style) package is importable, prose writes are also scanned by six of its deterministic detectors. Those cover long sentences, casual em dashes, transition overuse, contractions in technical prose, clichés, and jargon. With `agent-style` 0.6.0 or newer, the set grows to seven. RULE-03 flags confidence intervals in prose and precise figures stacked across consecutive sentences of an abstract or introduction. Version 0.7.0 adds RULE-A for prose in LaTeX table cells. RULE-03 also checks LaTeX body text and captions for stacked figures, excess decimal places, and captions that repeat results. Version 0.8.0 adds RULE-08, which reports a caveat stated three or more times outside a limitations section or an appendix. It also replaces the per-sentence long-sentence check with a RULE-12 profile of the whole document. The profile reports a share of long sentences outside the range of human-written papers, a run of `, so` clause joins above the human rate, and sentences of more than 80 words (one finding per document). Only a complete LaTeX document gets the share check, never a section file, a fragment, or a Markdown or text file. Findings go to both the agent and you, and this guard does not block the write:

    ```text
    [agent-style] 2 finding(s) in paper.tex: RULE-08: Across the document, the same caveat framing is stated 3 times outside a limitations section ("The analysis does not establish whether the effect transfers to ..."; also on lines 6, 8); consider cutting the copies that add nothing, and keep the scope with every claim and summary it bounds; RULE-12: a sentence of 84 words, a length that is uncommon in human-written papers; consider whether it carries one connected thought, and split it where a separate claim begins. These mark departures from typical human prose; one that reads well can stay. Advisory only; this hook did not block the write.
    ```

    These rules report rather than deny because they have no one-word substitution the way a banned AI-tell word does. A gate that blocked on sentence length would be switched off within a day. The line also says a departure that reads well can stay, because human writers break any single default now and then. Findings are capped at five plus a count of the rest, and the newer rules come first. Nothing happens when the package is absent, which is the default: `pip install agent-style` turns it on, and `AGENT_STYLE_HOOK=off` turns it back off along with the banned-word guard.

    RULE-G, the title-case heading rule, is left out of this set on purpose. It fires on sentence-case headings that most repositories write deliberately, and it accounted for 40% of all findings when measured across `agent-config`. Run `style-review` when you want the full audit including that rule.

??? question "Why does the deny message say `Suggested rewrite:`?"
    v0.7.0 (Round 6 noise audit). When a guard denies a write (banned AI-tell word, compound-cd chain), it embeds a concrete `Suggested rewrite:` line inline so the agent can lift the reroute in one model turn instead of inferring it. Example:

    ```text
    Writing-style: banned AI-tell words detected in /tmp/notes.md: pivotal.
    Suggested rewrite: `pivotal` -> key, central.
    ```

    ```text
    Compound cd command blocked. Suggested rewrite: `git -C papers/foo status`.
    ```

    This is faster than `ask`-style prompts for autonomous flows (`/implement-review auto`, headless `claude -p` runs): the agent sees a hard NO plus a concrete alternative, course-corrects, and continues. Push and publish operations (`git push`, `gh pr create` / `merge` / `close`, `gh release`, `gh repo delete`, `npm publish`, `twine upload`) and the disk-wipe tools still surface as `ask` because they have no automatic reroute.

??? question "Why does `git push` always ask for confirmation?"
    The `Git Safety` section of `AGENTS.md` says _"Never push or publish without explicit user approval."_ This is a deliberate opinion. The guard hook enforces it in Claude Code: even if permissions are set to auto-approve `git push`, the hook intercepts and requires explicit confirmation. No escape env disables this guard (v0.7.0 Round 6; a push or publish has no agent-side reroute). Codex hooks cannot ask, so under Codex the approval happens in the conversation.

    To disable, remove the Git Safety section from your fork's `AGENTS.md` and the corresponding rules from `scripts/guard.py`.

??? question "Why is `anywhere-agents` on both PyPI and npm?"
    Agent-native installs. Users can tell their agent _"install anywhere-agents in this project"_ and the agent picks whichever command matches the environment (`pipx run`, `npx`, or raw shell). The PyPI and npm packages are thin shims — both download the same shell bootstrap and run it. There is no Python / Node.js logic in the install path itself.

??? question "Can I use this without the shell bootstrap?"
    Yes — manually copy `AGENTS.md`, `skills/`, `scripts/guard.py`, and the `.claude/` / `user/` settings into your project. The bootstrap is a convenience wrapper, not a requirement.

??? question "How do I update across many projects at once?"
    Bootstrap runs on every session and pulls from upstream, so every consuming project updates automatically on its next session. No manual per-project maintenance.

    To force a refresh mid-session in one project, run `bash .agent-config/bootstrap.sh` (or `& .\.agent-config\bootstrap.ps1` on Windows).

??? question "How do I debug a skill that is not dispatching?"
    Check `my-router`'s lookup order:

    1. `skills/<name>/SKILL.md` in the project (project-local override).
    2. `.claude/skills/<name>/SKILL.md` (pack-deployed copy).
    3. `.agent-config/repo/skills/<name>/SKILL.md` (bootstrapped copy).
    4. Installed agent-platform plugins (e.g., Claude Code plugin skills).

    Compare the requested output with `routing-table.local.md`, the `## Routing` section in `AGENTS.local.md` and the [shipped table](skills/references/routing-table.md). A more specific local skill can win without a row. Check that its description says when to use it and that the requested format fits.

??? question "Is this maintained?"
    Yes — it is the author's daily-driver config. Changes land when the author needs them. Bug fixes and documentation improvements are accepted via PR. Feature requests that do not match the author's work should land in a fork.

??? question "What does the version number mean?"
    `anywhere-agents` uses [Semantic Versioning](https://semver.org). Repo tags, PyPI, and npm all share one version stream — a tag like `v0.1.2` reproduces exactly what is on the package registries.

    - **Major (`0.x.y → 1.0.0`)**: the user-facing install flow or config contract changes.
    - **Minor (`0.1.x → 0.2.0`)**: new shipped skills or user-visible features.
    - **Patch (`0.1.0 → 0.1.1`)**: documentation, packaging, or hygiene changes that do not change behavior.

    While in 0.x, "minor" is used loosely per SemVer's 0.x convention.

??? question "Bootstrap exits with `git is not installed` or `git X.Y is too old`. What changed?"
    v0.7.0 added a git preflight before the sparse-clone path. Bootstrap needs `git >= 2.25` because the clone uses `git clone --filter=blob:none --sparse`; `--sparse` is the Git 2.25 floor (2020-01-13), while `--filter=blob:none` is the older partial-clone option (Git 2.19+). The check runs before any `git` invocation in both the fresh-clone and existing-repo refresh paths.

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
