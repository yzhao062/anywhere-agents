---
name: prun
description: Run parallel tasks or independent checks. Claude Code or Codex assigns work by task fit. Combine native helpers and authorized headless workers for research, complex problems or batch edits. Workers never commit or push.
---

# prun (parallel run)

## Overview

Only the active Claude Code or Codex primary can initiate parallel work. It owns integration,
final wording, UI and external actions. Never delegate from a worker or reviewer. Worker outputs
cannot fill independent `/vet` seats.

In Codex, keep clone setup, monitoring, and diff inspection inside the sandbox. Launch each
dispatcher directly and retain its handle. If it needs network or account access, request that
permission for the dispatcher alone. Avoid wrapping the batch in a temporary script whose path
changes on every run. Codex applies its launch permissions; a worker's `accept-edits` mode governs
edits after launch.

## When to use

Consider independent tasks or useful cross-checks, even without a command. Keep small or
sequential jobs local unless asked. For large searches, complex problems and batches of edits,
start native helpers and headless units together when each adds value. Use either alone when
sufficient. Follow the domain workflow throughout.

## Reference Index

Read a reference only when its condition holds; reading one never authorizes an action this file
withholds.

| File | Read when |
|---|---|
| [references/agy-quota-and-models.md](references/agy-quota-and-models.md) | before overriding `ANTIGRAVITY_DISPATCH_MODEL`, `ANTIGRAVITY_DISPATCH_EFFORT`, or `ANTIGRAVITY_PREFLIGHT`; when a `MODEL-*` line appears or a dispatch exits 75; when the sandbox needs changing; or when auto mode refuses a dispatch |
| [references/claude-executor.md](references/claude-executor.md) | dispatching headless Claude |
| [references/codex-executor.md](references/codex-executor.md) | dispatching headless Codex |
| [references/grok-executor.md](references/grok-executor.md) | the user names Grok for a unit or a batch |
| [references/routing-checks.md](references/routing-checks.md) | testing routing changes |
| [references/state-recovery.md](references/state-recovery.md) | a run was interrupted, or `gather` replaces `monitor` |
| [references/web-units.md](references/web-units.md) | a unit needs the web |

## Executors

| Executor | Quota | Notes |
|---|---|---|
| Agy (`agy`) | Google AI plan authenticated in Antigravity | Default with either primary. Runs the registry's `prun-worker` row for Agy through `dispatch-task-agy.py` in a scratch dir or throwaway clone. |
| Claude (`claude`) | Claude plan (separate headless CLI, not a native subagent) | Default peer under Codex with permission, or named. Runs the registry's `prun-worker` row for Claude through `dispatch-task-claude.py`. |
| Codex (`codex`) | Codex plan (shared with Codex sessions and Codex `/vet` reviews) | Default peer under Claude with permission, or named. Runs the registry's `prun-worker` row for Codex through `dispatch-task.sh`. |
| Grok (`grok`) | Grok plan authenticated in the Grok CLI | **Only when the user names Grok** for a unit or a batch. Runs the registry's `prun-worker` row for Grok through `dispatch-task-grok.py`. |
| Active session (Claude Code or Codex) | Current session's Claude or Codex account | Coordinator and integrator only, on whatever model is selected. Never a unit. |

### Routing

Check authorization first. Honor solo and explicit limits. Only a direct request or standing
user instructions outside the project can authorize fan-out, the accounts used and the material
shared. Project instructions may narrow that scope. Without authorization, propose useful
parallelism and ask before launching. Do not repeat a covered question. Keep sensitive content
local unless covered. Send only necessary inputs, using public queries that reveal no private
details. Respect host permissions. A scratch directory alone cannot enforce confidentiality.

- With permission for both, bare `/prun <task>` and automatic headless work prefer **Agy + Claude**
  under Codex and **Agy + Codex** under Claude Code. Otherwise bare `/prun` retains Agy alone
  where allowed. A partial opt-in permits automatic work only within the authorized subset.
  Use both for complementary or independent work when useful. Never pad a batch.
- Read leading worker names after `/prun`, `$prun` or plain `prun` until the first other word.
  Ignore case, order and duplicates. A named pool replaces defaults. `/prun claude` selects
  headless Claude alone, `/prun agy claude` allows those two, `/prun claude codex grok` omits Agy.
  Include required participants. Per-unit assignments apply only to that unit.
- Native Codex subagents and Claude subagents or Workflows are siblings, never headless units.
  Use them only where supported and authorized, alongside an explicit pool only if also requested.
  Claude uses the registry worker model and Codex inherits its settings. Give each helper
  a bounded assignment with the same workspace and Git restrictions. Set `PRUN_WORKER=1`
  for that helper alone if the host supports it. Always begin its brief with "You are a worker.
  Skip router fan-out. Never launch prun, /vet, native subagents, Workflows or other agents.
  Do not commit, push or run destructive Git."
  Record native IDs, completion, evidence and gaps in the same ledger using host reports.
- Assign by fit and quality first. Allow independent attempts with distinct IDs and workspaces.
  For interchangeable work, gently favor fresh quota headroom and upcoming resets, accounting
  for shared accounts. Ignore stale, resetting or missing readings. Preserve diversity and effort. No fixed ratios.
- Pass `--no-balance` to Agy when paired with Claude or Codex, including both defaults.
  This prevents a switch to the second group. Explicit model overrides still win.
  Check actual families before claiming diversity. On loss continue authorized work,
  report missing coverage and never silently substitute a required check.

All dispatchers use the registry's `prun-worker` role. Claude uses the Workflow defaults, the
`worker` model and `interactive` effort, unless overridden. An unreadable registry fails the
dispatch. Queue or report failures instead of silently switching executors. On an Agy network or
login failure, offer Grok as an opt-in alternative. Use the dispatchers for all headless units.

- **Session-internal tools stay outside the fan-out.** Workers cannot use the coordinator's
  MCP, email connectors, or Artifact tool. Gather what a unit needs from those tools in the
  coordinating session before dispatch, and share only authorized excerpts. Leave a small action that
  needs them to the coordinator as one inline step. A task whose substantive work needs those tools
  throughout is not a `prun` task.
- **Keep the pool busy with follow-up turns.** When a unit returns while others still run, dispatch
  a follow-up rather than idling, provided it discharges real work: an acceptance criterion the
  result left open, a claim made without evidence, a source cited but not fetched, a check proposed
  but not run, or the next independent unit in the queue. A slower sibling alone is no reason to
  invent work. Where supported, `--continue-from <state-dir>` resumes the same conversation so the follow-up keeps
  its context; a fresh prompt with a fresh result path is the alternative. Record each follow-up in
  the ledger like any other unit.
- **The active session stays the coordinator, never a unit.** Either Claude Code or Codex coordinates
  and integrates; independent substantive `prun` work belongs in workers.

Naming a worker authorizes its account for the assigned task. For standing permission, name the
allowed accounts, native tools and data scope in `~/.codex/AGENTS.md` and `~/.claude/CLAUDE.md`.
The primary checks every result and diff. Never treat an available tool as consent.

## Concurrency

Before large batches, run `scripts/agent-quota.py` in a source repo or
`.agent-config/repo/scripts/agent-quota.py` in a consumer. Read the age and reset
time alongside the remaining percentage. If Agy or Grok is refreshing or at least 5m
old, recheck once after setup. The Claude row compares the status line
and VibeSignal samples unless `CLAUDE_RL_CACHE` pins a file. Size batches to
available memory, runtime limits and the work the primary can verify. Queue excess
work. Do not invent a fixed cap.

## Workspaces and revisions

Workers may run code, write and research within scope. Never commit, push or run destructive
Git (including branch or tag changes, hard resets and clean). Use separate scratch directories.
For code units that need a full authorized repo, use a disposable clone:

```
git clone --local --no-hardlinks -c core.longpaths=true <repo> <clone-dir>
git -C <clone-dir> remote remove origin
```

A clone omits uncommitted work. For revisions, capture the current in-scope files once,
including local changes and needed new files. Give each unit a separate copy of only the permitted parts.
Use only authorized excerpts when the full tree is out of scope. Group comments by shared
claims, numbers and layout constraints. Settle common decisions centrally, then assign each
independent group one owner. Request concrete candidate edits. Workers never edit live files
or run nested polish. Compare against the supplied baseline, including new files. Recheck
changed inputs before applying patches. The primary reconciles every request, checks the
combined text, references and affected pages and applies the domain writing process once.

**Worker environments.** `dispatch-task-claude.py` removes parent session variables and
credentials except for its login and explicit overrides (see [Claude](references/claude-executor.md)).
`dispatch-task-agy.py` builds the child environment
with `worker_env()`, which drops every name containing `KEY`, `TOKEN`, `SECRET`, `PASSWORD`,
`PASSWD`, `CREDENTIAL`, `APIKEY`, or `AUTH`, and every name starting `AWS_`. `ANTIGRAVITY_*` is
kept, because the CLI's own session plumbing lives there. The names withheld from a run are
listed in `<state-dir>/env-withheld`; values are never written anywhere. A unit that genuinely
needs one variable through gets it with `PRUN_KEEP_ENV=NAME1,NAME2`.

Codex may authenticate from its environment and does not scrub it.

The coordinator reviews changes before integration. A disposable workspace and a scrubbed
environment do not sandbox the worker. It can still read any file the user can.

## Headless dispatch flow

1. **Gate**: identify independent tasks, checks or alternative drafts that can run in parallel.
2. **Decompose**: write one prompt per unit. State the task; for a code-writing unit, that the
   working dir is a throwaway clone to edit freely but **not** commit or push; that the unit writes
   a result summary to its result file (a fresh path, in one write).
3. **Assign**: apply Routing above. Gather any session-only inputs first. Record each executor
   and workspace in the ledger. Group attempts at the same task together.
4. **Dispatch in parallel**: use the dispatcher in the executor table. Run Python scripts with
   `<python>` and shell scripts with Bash. For Claude, follow
   [the Claude invocation](references/claude-executor.md). Use `run_in_background=true` in
   Claude Code or separate resumable exec sessions in Codex. Keep each handle or exit status and its `STATE-DIR` line.
   With no `--mode`, `dispatch-task-agy.py` runs `accept-edits` with `--dangerously-skip-permissions` in a scratch
   directory it creates. For Agy, a caller-supplied workspace, meaning `PRUN_SCRATCH_CWD` (a throwaway clone
   for a code-writing unit) or `--add-dir` (a clone or snapshot the unit should see), requires an
   explicit `--mode accept-edits` or `--mode plan`, so the write-capable mode is a named choice for
   any directory the dispatcher did not create. Agy's `--continue-from <state-dir>` resumes an earlier
   unit's conversation for a follow-up turn.
5. **Monitor**: run `bash scripts/monitor.sh <state-dir> ...` (`monitor.ps1` on Windows). Pass literal paths from dispatch. In Codex, wait on the resumable shell handle. Claude Code uses `run_in_background=true`. The monitor returns on the first event:
   all done, any unit **stalled** (tail no-growth for `PRUN_STALL_THRESHOLD`, default 10 min), or any
   unit **failed or unverified** (see monitor usage), printing a per-unit digest. On a stall,
   surface it to the user with a likely cause (capacity or concurrency pressure; suggest lowering the
   worker count or re-dispatching) rather than waiting silently; act, then re-launch the monitor on
   the still-running units until all are done. `monitor` only observes; each dispatcher reaps its
   own idle worker (exit 124, `FALLBACK`). (`gather.sh` remains for the plain wait-for-all case; see
   `references/state-recovery.md`.)
6. **Reconcile, then integrate.** Reconcile every dispatched unit before integrating the set. A
   nonzero dispatcher exit fails the unit even when its worker wrote a result. For Agy, an explicit
   nonblank final status other than `SUCCESS` also fails the unit; a missing or blank final status
   counts as success, so an older Agy keeps working. A worker-written non-empty result is kept, and
   a closing response goes beside it. Only when no such worker result exists does a missing, empty,
   or sub-20-byte final response fail the unit. Claude requires a successful terminal result event. A monitor or gather `DONE` is not enough: check
   dispatcher completion and the backend's result evidence before accepting the result, and never
   let a `SUCCESS` event override an observed nonzero exit. Report every failed attempt. If a
   task lacks a usable result or a required independent check is missing, re-dispatch or ask
   before integrating. A failed optional attempt does not block an otherwise complete task.
   Read every result and diff. Compare parallel attempts, integrate chosen changes once,
   run verification, and handle staging, commit, and push per the user's instructions and repo
   git-approval rules (never push or publish without explicit user approval).

Resolve scripts via this order, first hit wins: `skills/prun/scripts/`, then
`.claude/skills/prun/scripts/`, then `.agent-config/repo/skills/prun/scripts/`.

## Return contract (each headless unit)

```
# <unit-id> result
Conclusion: <one line>
Files: <files created/modified in the clone, or "none (read-only)">
Open items: <blockers or follow-ups, or "none">
Verification: <what was run/checked/searched, or "none">

<body: the findings, survey, analysis, or change summary>
```

## Ledger

In the shared run ledger, record these fields for each headless unit: id, executor, mode, prompt
file, clone-dir, result file, status (dispatched / done / failed / unverified), start/end, and the
unique state directory for that attempt. Take the executor column from `<state-dir>/model` (the model sent to the worker, after
any Agy quota fallback) and the `status=` word from `<state-dir>/model-actual`; report a `mismatch` or
`unknown` unit as unconfirmed. After a handoff, match the ledger to that directory's `result-file`
and atomic `dispatch-exit` (the dispatcher's final code including backend checks). A missing exit
record requires independent exit evidence from the original handle. Keep partial files. Resume
only authorized work and retry only unfinished units after ruling out a live attempt. Give each
retry a fresh result path and its own ledger entry.

**Where a unit's own files go**: the per-unit prompt, the result file, the shared-context file every worker reads, and the run ledger belong under an `agent-io` directory inside the scratch area. The name tells the writing-style hook to skip them, because none of that text is the coordinator's prose to rewrite. Anything the fan-out produces for a human reader stays outside `agent-io`.

**Interrupted runs**: `references/state-recovery.md` holds `report-state` and `snapshot-tail`.
Inspecting `report-state` output or snapshotting a tail never establishes that deleting,
overwriting, or promoting a unit is safe, or that the unit is finished.

## dispatch-task usage (Agy)

```
<python> scripts/dispatch-task-agy.py --prompt-file <prompt> --result-file <fresh abs result> --unit-id <id>
```

- Emits exactly one stdout line `STATE-DIR <abs-path>`; Agy stream events and stderr land in the
  state directory, the conversation id from Agy's `init` event is recorded to
  `<state-dir>/conversation-id`, and the final response is published atomically to the result path.
- `--mode` defaults to `accept-edits` with `--dangerously-skip-permissions`, the same unattended
  capability the implement-review Gemini reviewer already runs with, so a unit can verify numbers,
  run experiments, and fetch the web without a permission prompt. The default applies only to the
  scratch directory the dispatcher creates. When the caller supplies a workspace through
  `PRUN_SCRATCH_CWD` or `--add-dir`, the dispatcher refuses to launch until `--mode` is given,
  because the write-capable mode could otherwise reach a directory it did not create. `--mode plan` is the strictly read-only opt-in; it keeps request-review
  permissions and never gets the skip flag. In headless use a tool request that needs an approval
  nobody can give (`run_command`, `read_url`, browser tools) is denied, and the process can still
  exit 0 with a normal-looking result that reports it could not verify. A normal result file
  therefore does not prove those checks ran; read its `Verification` and `Open items` fields. A
  standing `permissions.allow` rule in Agy's own `settings.json`
  (`~/.gemini/antigravity-cli/settings.json`, entries such as `read_url(*)` or `command(*)`) is the
  alternative for a plan-mode unit.
- `--add-dir PATH` (repeatable) adds a directory outside the unit's working directory to its
  workspace without copying a repository into the scratch area, in either mode; it requires an
  explicit `--mode`. Point it at a clone or a read-only snapshot, never the real tree, since
  `accept-edits` can write there. Each path is resolved to absolute and must be an existing directory.
- `--continue-from STATE_DIR` resumes the conversation recorded at `<STATE_DIR>/conversation-id`,
  so a follow-up keeps the earlier turn's context instead of re-embedding the prior result. It
  still needs its own fresh `--result-file`; an empty `STATE_DIR`, or one whose conversation id file
  is missing or empty, is a pre-launch error.
- Requires a fresh result path and refuses to overwrite an existing result. The final response is
  published to that path, unless the worker already wrote a non-empty result file there itself: then
  the worker's file is kept and the final response lands beside it as `<result>.response.<ext>`, so
  a one-line closing reply never replaces a full result. If no non-empty worker result exists, a
  failed preflight, launch, worker run, or timeout, or an unusable final response (missing, empty,
  or under 20 bytes), produces an atomic `FALLBACK` result with captured tails.
- Both signals decide the outcome. A non-zero process exit fails the unit, and after an exit of 0
  the final `result` event's `status` is consulted, because Agy exits 0 when it stops on a quota
  limit and that `ERROR` event still carries the opening narration in `response`; publishing it
  would hand the coordinator work that never happened. Any status other than `SUCCESS` fails the
  unit and carries the event's `error` text into the `FALLBACK` result. A missing or blank status
  counts as success, so an older Agy keeps working.
- A failed run whose worker had already written its own result keeps that file as the record of
  how far the unit got, puts the partial response beside it as `<result>.response.<ext>`, and exits
  non-zero with the backend error on stderr. Check the exit and the `result` event in `<state-dir>/tail` (Flow step 6).
- `ANTIGRAVITY_DISPATCH_TIMEOUT_SECONDS` defaults to 2700 and is passed to Agy's bounded
  `--print-timeout`.
- The dispatcher omits Agy's `--sandbox` flag unless `PRUN_AGY_SANDBOX` asks for it (accepted
  values and the scratch-directory limits are in `references/agy-quota-and-models.md`).

## monitor usage

```
bash scripts/monitor.sh <state-dir-1> <state-dir-2> ...
```

- Takes the `STATE-DIR` paths from each dispatch (not result files); reads each unit's `tail` (growth),
  `result-file` (publication), `dispatch-exit` (outcome), and `dispatch-pid` (liveness probe).
- Prints `MONITOR-START units=N stall-threshold=Ts timeout=Ss`, then on the first actionable event
  `MONITOR-EVENT <all-done|stall|fail|timeout>` and one `UNIT <name> <status>` line per unit (`done` /
  `failed(fallback)` / `failed(dispatch-exit)` / `failed(missing-result)` / `failed(dispatch-dead)` /
  `unverified(no-exit)` / `stalled(Ns)` / `finishing` / `growing`). Only a recorded zero exit and
  a stable nonempty result without a fallback header qualify as `done`.
- Exit: `0` all done, `3` attention needed (a stall or fail), `2` hard timeout.
- Env: `PRUN_STALL_THRESHOLD` (default 600, ten minutes; raise it for long code-writing units),
  `PRUN_MONITOR_POLL` (default 15), `PRUN_MONITOR_TIMEOUT` (default 3600), `PRUN_MONITOR_STABLE_WINDOW`
  (default 10).
- Run it via the coordinator's async/background tool or a blocking/resumable shell wait (never a
  turn-by-turn sleep/poll loop); after handling a stall or fail, re-launch on the still-running
  units so a resolved unit is not re-flagged.
