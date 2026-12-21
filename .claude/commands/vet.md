---
description: "Vet the staged change: run the implement-review review loop (short alias)"
argument-hint: "[both|all|agy|claude|codex|grok] [auto|cli|auto-terminal|manual] [focus...]"
alias-of: implement-review
---

Read and follow the skill definition. Look for it at `skills/implement-review/SKILL.md` first, then `.claude/skills/implement-review/SKILL.md`, then `.agent-config/repo/skills/implement-review/SKILL.md`.

When the first match is the deployed `.claude/skills/implement-review/SKILL.md` and the Skill tool lists `implement-review`, load it with the Skill tool under that name instead of reading the file: the tool then carries the whole `SKILL.md`, and invoking it again after compaction reloads it, which this alias alone does not. Otherwise read the first matching file.

Command arguments from the slash invocation: `$ARGUMENTS`

Treat the command arguments as part of the user's current task.
`auto`, `cli`, and `auto-terminal` opt into the Auto-terminal channel.
`manual`, `back to manual`, and `use terminal-relay` force Terminal-relay.
With Auto-terminal as the user default, `/vet agy` selects Antigravity directly;
`gemini` and `antigravity` remain aliases. With no reviewer token, use
`IMPLEMENT_REVIEW_DEFAULT_REVIEWER` if configured. Otherwise Claude Code and Codex
review each other's work.
`/vet both` runs the two of Claude, Codex, and Agy that are not coordinating this session, for the same round.
That is Codex and Agy under Claude Code, Claude and Agy under Codex, and Codex and Claude under Agy.
The two run in parallel when memory allows and one after the other otherwise.
When the pair includes Claude, every staged path must be in scope, because the Claude backend reviews the whole staged diff.
`/vet all` runs the three of Claude, Codex, Agy, and Grok that are not coordinating; `both` never includes Grok.

Apply it to the user's current task. Read `references/review-lenses.md` each round, and any other reference only when its read condition in `SKILL.md` holds.
