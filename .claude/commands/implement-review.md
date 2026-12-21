---
description: Run the implement-review staged-change review loop
argument-hint: "[both|all|agy|claude|codex|grok] [auto|cli|auto-terminal|manual] [focus...]"
---

Read and follow the skill definition. Look for it at `skills/implement-review/SKILL.md` first, then `.claude/skills/implement-review/SKILL.md`, then `.agent-config/repo/skills/implement-review/SKILL.md`.

Command arguments from the slash invocation: `$ARGUMENTS`

Treat the command arguments as part of the user's current task.
`auto`, `cli`, and `auto-terminal` opt into the Auto-terminal channel.
`manual`, `back to manual`, and `use terminal-relay` force Terminal-relay.
With Auto-terminal as the user default, `/implement-review agy` selects
Antigravity directly; `gemini` and `antigravity` remain aliases. With no reviewer token, use
`IMPLEMENT_REVIEW_DEFAULT_REVIEWER` if configured. Otherwise Claude Code and Codex
review each other's work.

Apply it to the user's current task. Read `references/review-lenses.md` each round, and any other reference only when its read condition in `SKILL.md` holds.
