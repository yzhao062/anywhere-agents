# prun

Claude Code or Codex coordinates independent tasks and checks each result before integration. Agy runs workers by default. Name any combination of Agy, headless Claude, Codex and Grok to set the pool. The coordinator assigns tasks by fit and may ask several workers to check the same result. Each worker runs in a scratch directory or throwaway clone.

{%
   include-markdown "../../skills/prun/SKILL.md"
   start="## Overview"
%}
