# my-router

The router selects a workflow by the action and output you request. “Review this plan” and “Explain how plan reviews work” lead to different actions.

```mermaid
flowchart TD
    A[Request and limits] --> B{Explicit choice?}
    B -->|yes| E[Check target and scope]
    B -->|no| C{Matching project route?}
    C -->|yes| E
    C -->|no| D[Compare local skills, table and installed descriptions]
    D -->|match| E
    D -->|no match| F[Ordinary workflow]
    E --> G[Follow the selected instructions within scope]
```

{%
   include-markdown "../../skills/my-router/SKILL.md"
   start="## Overview"
%}

---

See the [routing table](references/routing-table.md) for the shipped workflows and how to distinguish overlapping requests.
