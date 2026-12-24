# agent-models

Use the shared registry (`user/agent-models.json`) to choose models and effort by role. The resolver lives at `scripts/agent_models.py` in the source checkout and `.agent-config/repo/scripts/agent_models.py` in a bootstrapped project.

Start with `show` to read the registry. Run `doctor` to compare it with local settings. The `verify` command launches CLI probes and can use account quota. For a particular review or worker, inspect the dispatcher's record of the requested and reported values.

!!! note "Changing a value is a source-repository task"

    Bootstrap refreshes `.agent-config/repo/`, so make lasting changes with `set` in your own fork. It updates the registry and renders `user/settings.json`. Setting `AGENT_MODELS_SYNC=off` skips the interactive Codex and Agy sync. Bootstrap still merges Claude Code settings, including the advisor when configured.

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'primaryColor': '#fdf5f6', 'primaryBorderColor': '#8b2635', 'primaryTextColor': '#1a1a1a', 'lineColor': '#8b2635'}}}%%
flowchart LR
    R([user/agent-models.json<br/>the registry]) --> S[agent_models.py<br/>the resolver]
    S --> B[bootstrap<br/>render + sync]
    S --> D[dispatchers<br/>resolve at run time]
    B --> C[tool configs<br/>settings.json, config.toml]
    D --> L[review-model<br/>model-actual records]
    C --> V{doctor, verify<br/>match the registry?}
    L --> V
```

{%
   include-markdown "../../skills/agent-models/SKILL.md"
   start="## Overview"
%}
