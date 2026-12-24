# Skills

`anywhere-agents` ships eight skills. Each is a self-contained capability with its own `SKILL.md` definition. The router (`my-router`) uses project rules, the routing table and installed skill descriptions. It considers `prun` for independent work within a task.

<div class="grid cards" markdown>

-   :material-magnify-scan:{ .lg .middle } &nbsp; __`implement-review`__

    ---

    Claude Code and Codex can review each other’s work. Choose reviewers explicitly or set a user default.

    [:octicons-arrow-right-24: Deep docs](implement-review.md)

-   :material-routes:{ .lg .middle } &nbsp; __`my-router`__

    ---

    Matches the requested action and deliverable to a workflow, including local skills without table entries.

    [:octicons-arrow-right-24: Deep docs](my-router.md)

-   :material-image-frame:{ .lg .middle } &nbsp; __`ci-mockup-figure`__

    ---

    HTML mockups of systems, dashboards, timelines → space-efficient PNG / PDF figures via headless Chrome.

    [:octicons-arrow-right-24: Deep docs](ci-mockup-figure.md)

-   :material-book-open-outline:{ .lg .middle } &nbsp; __`readme-polish`__

    ---

    Audit and rewrite GitHub READMEs using modern 2025-2026 patterns (badges, hero, callouts, collapsibles).

    [:octicons-arrow-right-24: Deep docs](readme-polish.md)

-   :material-call-split:{ .lg .middle } &nbsp; __`prun`__

    ---

    With personal opt-in, Codex pairs Agy with headless Claude and Claude Code pairs Agy with headless Codex. The primary can add native helpers for independent work. Without opt-in, bare `/prun` uses Agy alone.

    [:octicons-arrow-right-24: Deep docs](prun.md)

-   :material-file-powerpoint:{ .lg .middle } &nbsp; __`editable-figure`__

    ---

    Paper, proposal, and README figures delivered as native editable PowerPoint objects with publication exports. Completing a build needs desktop PowerPoint on Windows or macOS.

    [:octicons-arrow-right-24: Deep docs](editable-figure.md)

-   :material-chart-line:{ .lg .middle } &nbsp; __`programmatic-figure`__

    ---

    Draw scientific plots from data and runnable code.

    [:octicons-arrow-right-24: Deep docs](programmatic-figure.md)

-   :material-tune-vertical:{ .lg .middle } &nbsp; __`agent-models`__

    ---

    Show, check, and change the model and effort every agent role runs on, through one registry that dispatchers and bootstrap read. It reads back what each CLI actually ran on.

    [:octicons-arrow-right-24: Deep docs](agent-models.md)

</div>

## Skill lookup order

When a skill is invoked, the agent looks for its `SKILL.md` in this order:

1. **Project-local**: `skills/<name>/SKILL.md` in the consuming project. Use this to override a shared skill or add project-specific skills.
2. **Pack-deployed**: `.claude/skills/<name>/SKILL.md` deployed by bootstrap from the configured packs (`anywhere-agents pack add` adds one). The `.claude/` prefix is a historical Claude Code convention; the SKILL.md contents are agent-agnostic.
3. **Bootstrapped shared**: `.agent-config/repo/skills/<name>/SKILL.md` in the consuming project (synced by bootstrap).
4. **Plugin-provided**: agent-platform plugins may provide skills too (e.g., Claude Code plugins).

The router follows the same lookup order.

## Adding your own skill

In a fork of `anywhere-agents`:

1. Create `skills/<your-skill>/SKILL.md` with the skill definition.
2. Add `agents/openai.yaml` for Codex invocation and `.claude/commands/<your-skill>.md` for Claude Code invocation.
3. Add one row to the source section of `skills/my-router/references/routing-table.md`. Name the action and any boundary with a similar task.
4. Add regression tests where appropriate under `tests/`.

In a consuming project, keep additions in `skills/`. For overrides and multi-step routes see [Extending the Router](my-router.md#extending-the-router).
