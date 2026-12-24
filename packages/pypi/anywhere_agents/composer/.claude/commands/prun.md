---
description: "Run prun: assign parallel work to authorized headless workers"
argument-hint: "[agy|claude|codex|grok ...] [task description or context]"
---

Read and follow the skill definition. Look for it at `skills/prun/SKILL.md` first, then `.claude/skills/prun/SKILL.md`, then `.agent-config/repo/skills/prun/SKILL.md`.

Command arguments from the slash invocation: `$ARGUMENTS`

Use the authorized default pool in Routing. `/prun claude` selects headless Claude. Combine named workers as in `/prun agy claude` or `/prun claude codex grok`. Only the primary can add native helpers under the skill rules.
