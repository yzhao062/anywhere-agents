# prun

To request parallel work directly, use `/prun` in Claude Code or `$prun` in Codex. With personal opt-in, the primary starts independent work automatically. A pool names eligible executors. Each can run many units. Several Agy workers can check groups of sources while another family checks disputed results. The primary verifies the outputs and integrates them. A worker cannot fill a [reviewer slot](implement-review.md).

| Example | Who can run |
|---|---|
| `/prun compare these public benchmarks` | Agy alone without broader opt-in. With both accounts authorized, Claude Code defaults to Agy and headless Codex, and Codex defaults to Agy and headless Claude Code. |
| `/prun claude inspect the test fixtures` | Headless Claude Code alone |
| `/prun agy codex compare the two implementations` | Only the two named CLIs |
| `/prun grok check this calculation` | Grok alone. Name Grok explicitly to include it in any pool. |

A named pool replaces the defaults. Include native helpers alongside a named pool only by asking for them. For automatic parallel work, authorize the accounts, tools and material in your personal instructions outside the project. Project rules can narrow that scope. Scratch directories keep work separate but do not limit a worker's access to your files.

{%
   include-markdown "../../skills/prun/SKILL.md"
   start="## Overview"
%}
