---
description: "Run prun: parallel fan-out on Agy, or named headless Claude, Codex, or Grok workers (the session coordinates)"
argument-hint: "[agy|claude|codex|grok ...] [task description or context]"
---

Read and follow the skill definition. Look for it at `skills/prun/SKILL.md` first, then `.claude/skills/prun/SKILL.md`, then `.agent-config/repo/skills/prun/SKILL.md`.

Command arguments from the slash invocation: `$ARGUMENTS`

Default to Agy. `/prun claude` selects headless Claude. Combine any named executors, as in `/prun agy claude` or `/prun claude codex grok`. The coordinator assigns work by task fit and may send the same task to multiple workers for independent results. Follow the skill's routing and dispatch rules. Never substitute a native subagent or Workflow.
