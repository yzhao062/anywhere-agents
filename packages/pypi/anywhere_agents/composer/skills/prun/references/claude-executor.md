# Headless Claude workers

Use this dispatcher for an authorized Claude unit. It uses the local Claude Code
login and shares that account's quota with Claude sessions. The model and effort come from
the registry's Claude `prun-worker` role, which defaults to the Workflow model
(`worker`) and effort (`interactive`).

```
<python> scripts/dispatch-task-claude.py --prompt-file <prompt> --result-file <fresh-absolute-path> --unit-id <id>
```

The dispatcher creates a scratch directory. To edit code, set `PRUN_SCRATCH_CWD` to the
unit's disposable clone with its remote removed and add `--mode accept-edits`. Neither `--mode plan` nor `--add-dir` is supported. Never supply
the original checkout. Both workspace choices run `claude -p` with `bypassPermissions`. If the user requires enforced read-only access, do not use this dispatcher. The worker can
fetch pages, run code and write files unattended. The workspace limits accidental edits,
but does not restrict filesystem or network access. Workers must never commit, push, or
perform destructive Git operations.

In mixed Agy and Claude batches add `--no-balance` to the **Agy** command only.
Keep the normal monitor and ledger. Check the dispatcher exit even if the worker wrote
a result. Claude must return a successful final event. A nonempty worker file survives
a failure for inspection. Start follow-ups with a fresh prompt and result path.

- `CLAUDE_BIN` selects the executable. Claude Code must already be signed in. The child keeps
  the configured Claude home and subscription login, including `CLAUDE_CODE_OAUTH_TOKEN`
  when set. Worker shell commands can inherit that token. The dispatcher drops inherited
  session, Git, backend and secret variables. `PRUN_KEEP_ENV` can pass individual secrets
  explicitly. The worker has no access to the coordinator's MCP servers or native agents.
- `CLAUDE_DISPATCH_TIMEOUT_SECONDS` limits total runtime (default 2700).
  `PRUN_STALL_THRESHOLD` limits silence on stdout and stderr (default 600). Increase it on the
  dispatcher and monitor for long, quiet experiments. Either limit ends the run with exit 124.
- When Claude Code coordinates in auto mode and refuses to launch, use the same machine-local
  `autoMode.allow` guidance as for Agy, naming `dispatch-task-claude.py` in the entry.
  Codex uses its own launch policy.
