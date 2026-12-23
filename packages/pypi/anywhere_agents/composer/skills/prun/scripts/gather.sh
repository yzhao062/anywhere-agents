#!/usr/bin/env bash
# gather.sh -- wait for all supplied state directories or bare result files.
# A stable, non-empty result with dispatcher exit 0 emits DONE. A bare file
# emits LANDED (file delivery only). Failure, FALLBACK or unverified state
# exits 3. Timeout and usage errors exit 2. See references/state-recovery.md.
# AGENT_CONFIG_GATHER_TIMEOUT, PRUN_GATHER_POLL and PRUN_GATHER_STABLE_WINDOW
# are seconds. Each argument is tracked by index, including duplicates.

set -eu

# This script can run for an hour, and a shell holds a script open for as long
# as it is executing it. On Windows that refuses any rename over the deployed
# path and aborts a compose transaction (#43). Hand off to a private temp copy
# so the deployed path is free. A command-string parent removes the copy and
# propagates the status.
# Nothing here resolves a sibling relative to $0, so no source dir is handed on.
if [ "${PRUN_GATHER_REEXEC:-}" != "1" ]; then
  REEXEC_TMP_BASE="${TMPDIR:-/tmp}"
  REEXEC_TMP_BASE="${REEXEC_TMP_BASE%/}"
  REEXEC_DIR="${REEXEC_TMP_BASE}/prun-gather-reexec-$$"
  REEXEC_COPY="${REEXEC_DIR}/gather.sh"

  umask 077
  if ! mkdir "$REEXEC_DIR"; then
    echo "gather: failed to create re-exec dir: $REEXEC_DIR" >&2
    exit 2
  fi
  if ! cp -- "$0" "$REEXEC_COPY"; then
    rmdir -- "$REEXEC_DIR" 2>/dev/null || true
    echo "gather: failed to create re-exec copy: $REEXEC_COPY" >&2
    exit 2
  fi
  chmod u+x "$REEXEC_COPY" 2>/dev/null || true

  export PRUN_GATHER_REEXEC=1

  # Let a failed exec reach the cleanup below. Bash exits a noninteractive
  # shell on exec failure by default, so the diagnostic and the removal of
  # the private directory were unreachable. A successful exec replaces this
  # shell, so neither option change reaches normal execution.
  set +e
  shopt -s execfail

  exec "${BASH:-bash}" -c '
    reexec_copy=$1
    shift
    "${BASH:-bash}" "$reexec_copy" "$@"
    reexec_exit=$?
    rm -f -- "$reexec_copy"
    rmdir -- "$(dirname -- "$reexec_copy")" 2>/dev/null || true
    exit "$reexec_exit"
  ' gather-reexec "$REEXEC_COPY" "$@"

  echo "gather: failed to launch re-exec copy: $REEXEC_COPY" >&2
  rm -f -- "$REEXEC_COPY"
  rmdir -- "$REEXEC_DIR" 2>/dev/null || true
  exit 2
fi

unset PRUN_GATHER_REEXEC

[ $# -ge 1 ] || { echo "usage: bash gather.sh <state-dir|result-file> ..." >&2; exit 2; }

TIMEOUT="${AGENT_CONFIG_GATHER_TIMEOUT:-3600}"
POLL="${PRUN_GATHER_POLL:-5}"
STABLE_WINDOW="${PRUN_GATHER_STABLE_WINDOW:-10}"

FILES=("$@")
N=${#FILES[@]}

# Cross-OS stat: GNU coreutils (Linux + Git Bash MSYS) vs BSD (macOS).
if stat -c %Y . >/dev/null 2>&1; then
  _mtime() { stat -c %Y "$1" 2>/dev/null || echo 0; }
elif stat -f %m . >/dev/null 2>&1; then
  _mtime() { stat -f %m "$1" 2>/dev/null || echo 0; }
else
  printf 'gather: no compatible stat\n' >&2
  exit 2
fi

# Per-file done flags (indexed array; bash 3.2 safe).
DONE=()
i=0
while [ "$i" -lt "$N" ]; do DONE[$i]=0; i=$((i + 1)); done

printf 'GATHER-START count=%s timeout=%ss\n' "$N" "$TIMEOUT"

start_epoch="$(date +%s)"
remaining="$N"
has_failure=0
while [ "$remaining" -gt 0 ]; do
  now="$(date +%s)"
  if [ $((now - start_epoch)) -ge "$TIMEOUT" ]; then
    printf 'TIMEOUT remaining=%s\n' "$remaining"
    exit 2
  fi

  i=0
  while [ "$i" -lt "$N" ]; do
    if [ "${DONE[$i]}" != "1" ]; then
      f="${FILES[$i]}"
      status=LANDED
      if [ -d "$f" ]; then
        sd="$f"
        f=$(head -n 1 "$sd/result-file" 2>/dev/null || true)
        pid=$(head -n 1 "$sd/dispatch-pid" 2>/dev/null || true)
        status=UNVERIFIED
        if [[ "$pid" =~ ^[0-9]+$ ]] &&
           { probe=$(export LC_ALL=C; kill -0 "$pid" 2>&1) || [[ "$probe" != *"No such process"* ]]; }; then
          status=WAIT
        fi
        if [ -f "$sd/dispatch-exit" ]; then
          if printf '0\n' | cmp -s - "$sd/dispatch-exit" && [ -f "$f" ] && [ -s "$f" ]; then
            status=DONE
          else
            status=FAILED
          fi
        fi
        if [ -z "$f" ]; then f="$sd"; fi
      fi

      if [ "$status" != WAIT ]; then
        if [ -f "$f" ] && [ -s "$f" ]; then
          if { [ "$status" = DONE ] || [ "$status" = LANDED ]; } &&
             [ $((now - $(_mtime "$f"))) -lt "$STABLE_WINDOW" ]; then
            status=WAIT
          elif head -n 1 "$f" 2>/dev/null | grep -Eq '^# [A-Za-z0-9_-]+ result \(FALLBACK, '; then
            status=FALLBACK
          fi
        elif [ "$status" = LANDED ]; then
          status=WAIT
        elif [ "$status" = DONE ]; then
          status=FAILED
        fi
      fi
      if [ "$status" != WAIT ]; then
        abs_dir="$(cd "$(dirname "$f")" 2>/dev/null && pwd -P)" || abs_dir="$(dirname "$f")"
        printf '%s %s/%s\n' "$status" "$abs_dir" "$(basename "$f")"
        case "$status" in FALLBACK|FAILED|UNVERIFIED) has_failure=1 ;; esac
        DONE[$i]=1
        remaining=$((remaining - 1))
      fi
    fi
    i=$((i + 1))
  done

  [ "$remaining" -gt 0 ] && sleep "$POLL"
done

if [ "$has_failure" -eq 1 ]; then
  exit 3
fi
exit 0
