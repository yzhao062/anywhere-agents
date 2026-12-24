# Rule-Pack Composition

Projects can share writing conventions with every agent and still reserve detailed instructions for particular tasks. A **passive** entry adds rules to the project's `AGENTS.md`. An **active** entry deploys files such as a skill or its command pointer. One pack can contain both.

## Default Behavior

The [bundled manifest](https://github.com/yzhao062/anywhere-agents/blob/main/bootstrap/packs.yaml) selects two packs for both Claude Code and Codex.

| Pack | What you get | Where to look |
|---|---|---|
| `agent-style` | The compact writing rules from `docs/rule-pack-compact.md` | Marked blocks in `AGENTS.md` |
| `aa-core-skills` | The [core skills](skills/index.md) and their command pointers | `.claude/skills/` and `.claude/commands/` |

The composer also creates [Codex skill links](codex.md#repository-skills) on macOS and Linux. Your host controls which active entries apply. The composer defaults to `claude-code` and accepts `AGENT_CONFIG_HOST=codex`. An entry's `hosts` setting overrides its pack's setting.

Keep project-specific instructions in `AGENTS.local.md`. The next refresh replaces generated content. To change how an agent chooses a skill, add a [local route](skills/my-router.md#extending-the-router).

## Select Packs for a Project

For example, a team can add its own conventions while retaining the defaults. Replace the example repository, pack name and ref with your own. The name must appear in the repository's `pack.yaml` at that ref.

```yaml
# agent-config.yaml
packs:
  - name: team-writing
    source:
      repo: https://github.com/your-team/writing-rules
      ref: v1.0.0
    update_policy: locked
```

Inspect the pack before applying it. Rules can change what an agent does, and active entries can install executable code and permissions. Keep credentials out of source URLs. From the project root, run `anywhere-agents` to apply the selection and `anywhere-agents pack verify` to check deployment with the Python CLI.

### Selection Order

The composer starts with the bundled defaults, then applies these layers in order.

| Layer | Location | Who shares it |
|---|---|---|
| User | `$XDG_CONFIG_HOME/anywhere-agents/config.yaml` or `~/.config/anywhere-agents/config.yaml` on POSIX, `%APPDATA%\anywhere-agents\config.yaml` on Windows | Projects using this account and machine |
| Project | `agent-config.yaml` | Collaborators who check out the file |
| Local | `agent-config.local.yaml` | This checkout, ignored by Git |
| Environment | `AGENT_CONFIG_PACKS` | The process and its children |

A new name adds a selection. For an existing name, a later file replaces the **whole entry**, so repeat the source when overriding a remote pack. An empty list (`packs: []`) or null value clears earlier selections, including the bundled defaults. Later layers can add selections again. Use `packs:` in new files. It takes precedence over the deprecated `rule_packs:` alias.

If the final list is empty, the composer writes the base `AGENTS.md` and returns before deploying packs or creating skill links. Selecting no packs does not uninstall existing files or disable bootstrap's [settings and hook updates](agents-md.md#settings-merge-user-level-files-and-the-ledger).

The environment accepts comma-separated names. Additions preserve existing entries with the same name. A leading minus removes a name after additions. For example, in Bash this omits the writing pack for one refresh of an existing installation.

```bash
AGENT_CONFIG_PACKS=-agent-style bash .agent-config/bootstrap.sh
```

This changes the generated files for that run without editing the saved selection. Use YAML for source URLs. The older `AGENT_CONFIG_RULE_PACKS` variable remains a fallback. Running the shell helper `--rule-packs NAME` (PowerShell `-RulePacks NAME`) prints a sample and exits. Replace the legacy key in that sample with `packs:`.

## Update Policy

For a remote pack the composer resolves the requested ref and compares the commit with the record in `.agent-config/pack-lock.json`. A moving branch can point to a different commit on the next refresh.

| Policy | Behavior |
|---|---|
| `prompt` | The default for a remote selection. The composer normally applies the update without stopping for confirmation. |
| `locked` | A change from the recorded commit stops the fetch with a drift error. The first fetch establishes the baseline. |
| `auto` | Allowed for passive content. The manifest rejects it on active entries and on a pack with active entries. |

The bundled manifest assigns `auto` to `agent-style` and `prompt` to `aa-core-skills`. Pin a source ref you trust. A pack policy does not pin the bootstrap script or the upstream checkout.

For a run that skips pending prompt-policy updates, set `ANYWHERE_AGENTS_UPDATE=skip` in the environment. Use `ANYWHERE_AGENTS_UPDATE=fail` to stop composition on pending updates. With `skip`, bootstrap continues. If `fail` stops composition, bootstrap regenerates the per-agent files from the current `AGENTS.md` and exits before it updates settings or hooks. The Python CLI's `--no-apply-drift` flag reaches its post-bootstrap repair step, but the initial shell bootstrap inherits the environment. Set the environment variable before launching the CLI when both steps must skip pending updates. For a preview of the bootstrap command alone, use `anywhere-agents --dry-run`.

## Write a Pack

Create `pack.yaml` at the root of the pack repository. The following version 2 manifest matches the project selection above.

```yaml
version: 2
packs:
  - name: team-writing
    source:
      repo: https://github.com/your-team/writing-rules
      ref: v1.0.0
    passive:
      - files:
          - from: docs/rule-pack.md
            to: AGENTS.md
```

Write the rules in `docs/rule-pack.md` and make both files available at the selected ref. Keep agent-specific routing markers such as `<!-- agent:claude -->` out of the rules. The per-agent generator reserves these markers. See [agent-pack](https://github.com/yzhao062/agent-pack) for a repository that combines rule and skill packs. To make a pack available by name in a fork of this project, register it in `bootstrap/packs.yaml`.

## Composition Flow

1. Bootstrap updates the sparse checkout under `.agent-config/repo/` and copies the shared rules into `.agent-config/AGENTS.md`.
2. The composer reads the selections and resolves their sources. For a direct repository selection, it reads the remote manifest and files from a cached or newly fetched archive.
3. For each selected pack it appends passive content between markers and stages the active entries. The markers identify the pack, version and content hash.
4. The composer checks for conflicting local edits before it publishes the staged files. It records the resolved inputs in `.agent-config/pack-lock.json` and deployment state in `.agent-config/pack-state.json`.
5. The generator derives `CLAUDE.md` and `agents/codex.md` from the composed rules. It preserves hand-authored copies without the generated header.

## Troubleshooting

**Missing rules.** Check the latest `.agent-config/last-run.json` for `completed`, `last_phase` and the `compose` step. Composition requires Python and PyYAML. Bootstrap tries to install PyYAML if it can. If composition cannot run with packs configured, bootstrap preserves an existing composed file where possible and reports an incomplete refresh. A fresh project can receive only the base rules. See [Session Banner](session-banner.md) for the diagnostics.

**Fetch errors.** Check the repository, ref, access and declared file paths. The raw Markdown fetch can reuse a cached copy under `.agent-config/rule-packs/` if the network fails. To disable that fallback, use `--no-cache` (PowerShell `-NoCache`). Remote pack archives use a separate cache. A cached pack alone does not guarantee an offline bootstrap.

**Unexpected local changes.** Back up your edits before resolving a drift error. Keep a project-owned skill in `skills/<name>/` and leave deployed copies under `.claude/skills/` to the composer. The [FAQ](faq.md) explains the distinction between updating a pack and changing the local rules.
