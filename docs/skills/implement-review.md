# implement-review

Use `/vet` in Claude Code or `$implement-review` in Codex to review a plan or staged changes. With no reviewer preference, **Claude Code asks Codex, and Codex asks Claude Code**. The coordinator stays out of the reviewer pool. For a single opinion without a revision loop, ask for that directly.

The default channel is **Terminal-relay**. You take the prepared prompt to the reviewer. To launch an authenticated CLI automatically, add `auto` for one review or set `IMPLEMENT_REVIEW_DEFAULT_CHANNEL=auto` in your own environment. The examples below use the Claude Code command spelling. In Codex, replace `/vet` with `$implement-review` and keep the arguments.

| Request | With Claude Code leading | With Codex leading |
|---|---|---|
| `/vet auto` with no reviewer preference | Codex | Claude Code |
| `/vet auto agy` | Gemini via Antigravity | Gemini via Antigravity |
| `/vet auto grok` | Grok | Grok |
| `/vet auto both` | Codex and Agy | Claude Code and Agy |
| `/vet auto all` | Codex, Agy and Grok | Claude Code, Agy and Grok |

Set `IMPLEMENT_REVIEW_DEFAULT_REVIEWER` to change the reviewer preference. An explicit reviewer choice takes precedence. The coordinator still excludes itself. Grok requires an explicit selection such as `grok` or `all` and never enters the automatic fallback queue.

!!! warning "Check the scope before automatic review"

    Automated reviewers can run shell commands and tests without interactive approval. Claude Code, Agy and Grok normally work from an export of the entire Git index. Check all staged paths, including unrelated edits. The Codex reviewer works in the checkout. A disposable snapshot keeps ordinary build files separate but does not restrict access to the machine. Include only material you can share with each reviewer.

Reviewer reports use `Review-Claude-Code.md`, `Review-Codex.md`, `Review-Antigravity.md` and `Review-Grok.md`. Each automated dispatcher records the requested model and effort from the [model registry](agent-models.md) or explicit override alongside any values reported by the CLI. See the [Agy backend](references/agy-backend.md) for family selection and fallback.

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'primaryColor': '#fdf5f6', 'primaryBorderColor': '#8b2635', 'primaryTextColor': '#1a1a1a', 'lineColor': '#8b2635'}}}%%
flowchart TD
    A[Plan or staged changes] --> B{Channel}
    B -->|Terminal-relay| C[Relay the prompt]
    B -->|Auto-terminal| D[Dispatch and check each report]
    C --> E[Compare findings and verify claims]
    D --> E
    E --> F{Actionable findings?}
    F -->|Yes| G[Revise and review again]
    G --> B
    F -->|No| H[Summarize results and open decisions]
```

The coordinator selects criteria for code, papers, proposals or general work. A review can stop with documented deferrals. Completing a review does not authorize publication. See the [example reviews](references/example-reviews/example-code-phased.md) and [health checks](references/health-check.md).

{%
   include-markdown "../../skills/implement-review/SKILL.md"
   start="## Overview"
%}
