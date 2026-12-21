# Grok Executor Reference (`dispatch-task-grok.py`)

Read this when the user names Grok for a unit or a batch.

This reference documents the Grok executor for `prun` (`skills/prun/scripts/dispatch-task-grok.py`). Like Codex, a unit runs on Grok only when the user names Grok for that unit or batch. The coordinator never moves units to Grok on its own, including when Antigravity (`agy`) is out of quota or unreachable.

## Command Contract and Flags

Use the same arguments as `dispatch-task-agy.py` except `--add-dir`. Run units concurrently with `run_in_background=true` in Claude Code or separate resumable exec sessions in Codex.

```bash
python3 "$PRUN_GROK" \
  --prompt-file "$SCRATCH/<unit>.prompt.md" \
  --result-file "$SCRATCH/<unit>.result.md" \
  --unit-id <unit>
```

Supported arguments:

- `--prompt-file <path>`: path to the unit prompt file. The dispatcher prepends a worker preamble instructing the Grok worker to skip the bootstrap, banner, session-start, and router steps of any rule file it finds, apply the substantive policy and local overrides carried in the unit prompt, never commit, push, run destructive git commands, rewrite Git history, or modify a remote system, and end with a `# <unit-id> result` block (the dispatcher does not check that block).
- `--result-file <path>`: fresh output path; the dispatcher refuses to overwrite an existing file.
- `--unit-id <id>`: identifier matching `^[A-Za-z0-9_-]+$`.
- `--mode <plan|accept-edits>`: defaults to `accept-edits` (`--always-approve`) when the dispatcher creates its own scratch directory (`<state-dir>/work`). When `PRUN_SCRATCH_CWD` is supplied, `--mode` must be passed explicitly (`--mode accept-edits` for a disposable throwaway clone, or `--mode plan` for read-only work using `--permission-mode plan`).
- `--add-dir`: refused. The Grok CLI lists the flag in `--help`, but a session created with it fails with `additionalDirectories is not supported: a session works only in its cwd` (checked against grok 1.0.77). The dispatcher exits `2` before it creates any state directory or launches `grok`, with a message saying the Grok CLI works only in its working directory. A unit that needs another tree runs inside it: point `PRUN_SCRATCH_CWD` at a throwaway clone and pass an explicit `--mode`.
- `--continue-from <prev-state-dir>`: resumes the session recorded in `<prev-state-dir>/session-id`, or in `conversation-id` when `session-id` is absent, by passing `-r <sessionId>` to `grok`. An empty, unreadable, or malformed id exits `2`. The resumed session runs in a fresh `<state-dir>/work` (or `PRUN_SCRATCH_CWD`), so the previous scratch tree is not reused.

Under the hood, the dispatcher resolves `<model>` and `<effort>` from `user/agent-models.json` via `scripts/agent_models.py resolve --family grok --role prun-worker` and runs, in accept-edits mode:

```text
<grok-bin> --prompt-file <state-dir>/prompt-relay --cwd <scratch> \
  --always-approve --output-format streaming-json --no-auto-update \
  -m <model> --effort <effort>
```

Plan mode passes `--permission-mode plan` in place of `--always-approve`.

## State Directory and Streaming Contract

The dispatcher prints one line to stdout (`STATE-DIR <abs-path>`) and populates `<state-dir>` with the files `monitor.sh`, `gather.sh`, `report-state.sh`, and `prun_state.py` inspect. Bad flags or overrides (exit `2`), a missing registry row (exit `70`), and a missing binary (exit `127`) end the run before that line, and none of them writes a result file.

- `tail`: raw `streaming-json` NDJSON events written and flushed line by line as they arrive. A stall or wall-clock kill appends one non-JSON `[reaper] ...` line. Child stderr goes to `tail.stderr-tmp`, and the last 80 lines of both files are copied to the dispatcher's stderr.
- `result-file`, `dispatch-pid`, `timestamp`, `pre-mtime`, `python-interpreter`, `worker-pid-unverified`.
- `grok-version`: output of `grok --version`.
- `session-id` and `conversation-id`: session identifier from the stream.
- `cost-usd`: list-price USD from the last `end` event's `total_cost_usd`, to six decimals, or `unknown` when the field is omitted, marked partial or incomplete, or not a finite non-negative number.
- `model` and `model-actual`: requested model and `requested=<model> <effort> actual=<model> <effort> status=<ok|mismatch|unknown>` verified via `agent_models.py`'s `grok_actual`. The model comes from `modelUsage` or `primaryModelId` on any stream record, including a nested `session`, and otherwise from the session's `usage.json`. The effort comes from `reasoning_effort` on the stream, and otherwise from `<GROK_HOME or ~/.grok>/sessions/*/<sessionId>/summary.json`. A reported model equal to the requested one plus `-build` is treated as the same model only when the requested identifier is a plain base, with no effort suffix and ending in neither `-build` nor `-fast`. Grok 2.0 takes ids of the form `<base>-<effort>` or `<base>-<effort>-fast` and reports only `<base>`, which confirms the model but neither the effort nor the fast tier, so that report gives `unknown`, or `mismatch` when a reported effort differs. In the other cases the status is `ok` only when the reported effort also matches, and a missing effort gives `unknown`. `MODEL-MISMATCH` or `MODEL-UNVERIFIED` is printed on stderr when the report differs or omits a field; neither changes a successful exit.

Text accumulation buffers `text` events and resets the buffer at every `tool_call` event so narration between tool calls is excluded from the final response. If nothing follows the last `tool_call`, full-stream text is used as the fallback. Unknown event types update `tail` liveness only.

A unit succeeds only when the stream contains an `end` event with `stopReason == "end_turn"`, the process exits `0`, and either the worker wrote a non-empty `--result-file` itself or the final response is at least 20 UTF-8 bytes. Any other outcome (an `error` event, a missing `end` event, another `stopReason` such as `max_tokens`, `max_turn_requests`, `refusal`, or `cancelled`, or a shorter response) exits `70`, or with Grok's own status when `grok` itself exited non-zero, and prints the reason on stderr. Unless the worker already wrote a non-empty `--result-file`, it also writes a `FALLBACK` result file whose first line matches `^# [A-Za-z0-9_-]+ result \(FALLBACK, `. A worker-written file is kept in every outcome, and a non-empty final response goes beside it as `<stem>.response<suffix>`, on a failed run too. Such a file carries no `FALLBACK` header, so `monitor` counts the unit as done; treat a nonzero dispatcher exit as a failed unit whatever the file says.

## Child Environment and Authentication Scrubbing

Every Grok worker runs with these isolation variables set in its environment:

- `GROK_FOLDER_TRUST=0` (avoids mutating `~/.grok/trusted_folders.toml`)
- `GROK_CLAUDE_HOOKS_ENABLED=false`
- `GROK_CLAUDE_MCPS_ENABLED=false`
- `GROK_CLAUDE_SKILLS_ENABLED=false`
- `GROK_CURSOR_HOOKS_ENABLED=false`
- `GROK_CURSOR_MCPS_ENABLED=false`
- `GROK_DISABLE_AUTOUPDATER=1`
- `GIT_PAGER=cat`

`worker_env()` strips secret-shaped environment variables (`*KEY*`, `*TOKEN*`, `*SECRET*`, `*PASSWORD*`, `*PASSWD*`, `*CREDENTIAL*`, `*APIKEY*`, `*AUTH*`, `AWS_*`) while preserving `ANTIGRAVITY_*`, `GROK_AUTH_PATH`, and `GROK_HOME` (which are filesystem paths rather than secrets). When at least one variable is dropped, its name (never its value) is listed, sorted, in `<state-dir>/env-withheld`.

Because `XAI_API_KEY` matches `*KEY*`, it is scrubbed by default so `prun` units use the local OAuth login. To pass an API key intentionally to a worker, set `PRUN_KEEP_ENV=XAI_API_KEY`; `PRUN_KEEP_ENV` is a comma-separated, case-insensitive allowlist of any names, applied before the secret filter. Preflight checks the final child environment before launching `grok`. A non-empty `XAI_API_KEY` there skips the login file check; otherwise the login is `GROK_AUTH_PATH` when it is set, or `<GROK_HOME or ~/.grok>/auth.json`. A missing binary exits `127`. A missing registry row exits `70` and asks for the row, unless both `GROK_DISPATCH_MODEL` and `GROK_DISPATCH_EFFORT` are set, which waives it. A missing login exits `70` after `STATE-DIR`, writes `FALLBACK`, and tells the user to run `grok login` or pass `PRUN_KEEP_ENV=XAI_API_KEY`. An authentication or quota error during the run fails without retry or fallback to another backend.

Additional environment variables:

- `GROK_BIN`: path or name of the `grok` executable. When it is set but not runnable, the lookup stops there and exits `127`; when it is unset, the lookup tries `PATH` and then `<GROK_HOME>/bin/grok`.
- `GROK_DISPATCH_MODEL`, `GROK_DISPATCH_EFFORT`: validated overrides for `-m` and `--effort`.
- `PRUN_STALL_THRESHOLD`: seconds without new `tail` or stderr output before the idle reaper terminates the process tree (default `600`, exit `124`).
- `GROK_DISPATCH_TIMEOUT_SECONDS`: absolute wall-clock timeout before terminating the process tree (default `2700`, exit `124`).

Both limits send `SIGTERM`, then `SIGKILL` if the process tree is still alive after `GROK_KILL_GRACE_SECONDS` (default `2`). A non-positive or non-integer threshold or timeout exits `2` before launch.

## Automatic Launch Route

When Claude Code coordinates in auto mode, its classifier checks every dispatcher command and has refused a direct `grok --always-approve` launch. To run Grok units unattended on a maintainer machine under Claude Code auto mode, add an `autoMode.allow` entry describing `dispatch-task-grok.py` (and `dispatch-grok.py` for `/vet`) to the machine-local `~/.claude/settings.json`, after `"$defaults"`; the implement-review Grok reference (`skills/implement-review/references/grok-backend.md`) shows one. A permission allow rule does not do this job: it does not match past a leading `PRUN_SCRATCH_CWD=` assignment, and auto mode suspends interpreter wildcards such as `Bash(python3 *dispatch-task-grok.py *)`. Never allow `grok` itself, and never put the entry in the repository's shared `user/settings.json`. Without the entry, auto mode may refuse the unit. When Codex coordinates, its own command approval policy governs launches rather than `~/.claude/settings.json`.
