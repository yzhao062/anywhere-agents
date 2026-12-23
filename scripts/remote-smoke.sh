#!/usr/bin/env bash
# remote-smoke.sh — real-agent smoke test for anywhere-agents / agent-config.
#
# Run this on a machine that actually has the code agents installed (e.g.,
# the Ubuntu release-gate server). CI cannot run this because GitHub Actions
# runners do not have Claude Code or Codex installed.
#
# Prerequisites:
#   - git, python3 (>=3.9), node (>=14), pipx
#   - claude CLI (Anthropic) with ANTHROPIC_API_KEY exported or saved
#   - codex CLI (OpenAI)    with OPENAI_API_KEY    exported or saved
#
# What it verifies:
#   1. `pipx run anywhere-agents` bootstraps cleanly in a fresh project.
#   2. Expected files are created: AGENTS.md, CLAUDE.md, agents/codex.md,
#      .claude/commands/*.md, .agent-config/.
#   3. User-level hooks land in ~/.claude/hooks/ (guard.py, session_bootstrap.py).
#   4. Claude Code `claude -p`, two single-turn calls. The config probe
#      runs with every tool disabled and asks which skill `/vet` aliases;
#      only the composed CLAUDE.md says `implement-review`, so the answer
#      proves the file was loaded. The roster probe asks for the
#      directories under .claude/skills/ that hold a SKILL.md and expects
#      every shipped skill. The rules file carries no roster since the
#      2026-09 rewrite; the deployed tree is the source.
#   5. Codex `codex exec`, the same two probes, the config probe worded
#      to forbid tool use.
#
# Exit code: 0 on full pass, non-zero on any failure. Steps 4 and 5 are
# skipped (with a SKIP notice) if the corresponding CLI is missing; they
# are not marked as failure in that case so the script is still useful
# on a machine where only one agent is installed.
#
# Usage:
#   bash scripts/remote-smoke.sh                # run against current upstream
#   ANYWHERE_AGENTS_REPO=yzhao062/anywhere-agents bash scripts/remote-smoke.sh
#
# Direct SSH invocation from another machine (with an SSH alias like `spark`
# configured in ~/.ssh/config — see agent-config/docs/dgx-spark-setup.md
# sections 8 and 17 for the canonical setup):
#   ssh spark 'bash -s' < scripts/remote-smoke.sh

# Also sourced by pre-push-smoke.sh. Keep this script standalone for ssh ... 'bash -s'.
normalize_skill_names() {
  sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//' -e 's/[.]$//' -e 's/^`\([^`]*\)`$/\1/'
}

probe_agent() {
  local host="$1" probe prompt answer skill rc
  for probe in config roster; do
    if [ "$probe" = config ]; then
      if [ "$CONFIG_PROBE" = 0 ]; then
        skip "AGENTS.md does not state the vet alias; config probe skipped"
        continue
      fi
      prompt="$CONFIG_PROMPT"
    else
      prompt="$ROSTER_PROMPT"
    fi

    # Each probe gets a fresh final-answer file. Never match a prompt, trace or stderr.
    answer="$PROBE_DIR/$host-$probe"
    rc=0
    if [ "$host" = codex ]; then
      codex exec -o "$answer" "$prompt" </dev/null >/dev/null || rc=$?
    elif [ "$probe" = config ]; then
      claude -p "$prompt" --tools "" </dev/null >"$answer" || rc=$?
    else
      claude -p "$prompt" </dev/null >"$answer" || rc=$?
    fi
    if [ "$rc" -ne 0 ] || [ ! -s "$answer" ]; then
      red "FAIL: $host $probe exited $rc or returned no answer"
      return 1
    fi
    if [ "$probe" = config ]; then
      if [ "$(normalize_skill_names <"$answer")" != "$CONFIG_EXPECT" ]; then
        red "FAIL: $host did not answer $CONFIG_EXPECT"
        return 1
      fi
    else
      tr ',' '\n' <"$answer" | normalize_skill_names >"$answer.names" || return 1
      for skill in "${EXPECTED_SKILLS[@]}"; do
        if ! grep -Fxq -- "$skill" "$answer.names"; then
          red "FAIL: $host roster missing $skill"
          return 1
        fi
      done
    fi
    pass "$host $probe"
  done
}

run_agent_probes() {
  local host outcome claude_status=SKIP codex_status=SKIP
  local PROBE_DIR
  PROBE_DIR=$(mktemp -d "$TMPDIR/probes.XXXXXXXX") || return 1
  for host in claude codex; do
    if ! command -v "$host" >/dev/null 2>&1; then
      skip "$host CLI not on PATH"
      continue
    fi
    if probe_agent "$host"; then outcome=PASS; else outcome=FAIL; fi
    if [ "$host" = claude ]; then claude_status=$outcome; else codex_status=$outcome; fi
  done
  echo "Summary: Claude=$claude_status Codex=$codex_status"
  [ "$claude_status" != FAIL ] && [ "$codex_status" != FAIL ]
}

if [[ -n "${BASH_SOURCE[0]:-}" && "${BASH_SOURCE[0]:-}" != "$0" ]]; then
  return 0
fi

set -euo pipefail

# --- Configurable ------------------------------------------------------------
EXPECTED_SKILLS=(implement-review my-router ci-mockup-figure readme-polish prun)
CONFIG_PROMPT='Without running any command or reading any file: according to your project instructions (CLAUDE.md or AGENTS.md), /vet is an alias of which skill? Reply with the directory name of that skill only.'
CONFIG_EXPECT='implement-review'
ROSTER_PROMPT='List the skills installed in this project, meaning the directories under .claude/skills/ that contain a SKILL.md. Reply with the directory names only, comma-separated, no other text.'

# Pick up user-local bin dirs that non-interactive SSH shells often miss.
for _d in "$HOME/.local/bin" "$HOME/.npm-global/bin" /usr/local/bin; do
  if [ -d "$_d" ] && [[ ":$PATH:" != *":$_d:"* ]]; then
    PATH="$_d:$PATH"
  fi
done
export PATH

# Auto-pick an install command if not overridden. Priority: pipx > npx > raw shell.
if [ -z "${INSTALL_CMD:-}" ]; then
  if command -v pipx >/dev/null 2>&1; then
    INSTALL_CMD="pipx run anywhere-agents"
  elif command -v npx >/dev/null 2>&1; then
    INSTALL_CMD="npx --yes anywhere-agents"
  else
    INSTALL_CMD='mkdir -p .agent-config && curl -sfL https://raw.githubusercontent.com/yzhao062/anywhere-agents/main/bootstrap/bootstrap.sh -o .agent-config/bootstrap.sh && bash .agent-config/bootstrap.sh'
  fi
fi

# --- Helpers -----------------------------------------------------------------
red()   { printf '\033[31m%s\033[0m\n' "$*"; }
green() { printf '\033[32m%s\033[0m\n' "$*"; }
yellow(){ printf '\033[33m%s\033[0m\n' "$*"; }
bold()  { printf '\033[1m%s\033[0m\n' "$*"; }

step=0
next_step() {
  step=$((step + 1))
  bold ""
  bold "=== [$step] $1 ==="
}

fail() {
  red "FAIL: $*"
  exit 1
}

pass() {
  green "PASS: $*"
}

skip() {
  yellow "SKIP: $*"
}

# --- Temp project scaffolding ------------------------------------------------
TMPDIR=$(mktemp -d)
trap 'rm -rf "$TMPDIR"' EXIT
cd "$TMPDIR"
git init -q

next_step "Scaffold temp project at $TMPDIR"
pass "git-initialized empty project"

# Prove the install actually applied the user-level merge. Without this, a
# regressed merge would false-pass on a release-gate machine where a prior
# smoke run already left a statusLine entry behind.
#
# Watching the file change stopped answering that question once the merge began
# skipping a run that changes nothing (anywhere-agents#58): on the second smoke
# run of the day a healthy merge writes nothing, which looks exactly like a
# merge that never ran. So give it something to repair. Two trailing newlines
# parse as the same JSON and cannot survive a publish, because the canonical
# form ends in exactly one, so a merge that runs takes them back out and a
# merge that does not leaves them there. Appending two rather than one is what
# makes the mark visible on a file that ended without a newline at all, where
# a single one would land on the canonical ending and read as repaired.
#
# It is appended rather than composed and renamed, because this is the
# operator's own settings file and not a fixture. An append cannot truncate the
# file, cannot lose a write the real helper commits under its lock while the
# smoke is between a read and a rename, and cannot move a byte-order mark off
# byte zero, where a prepended byte would leave the file unreadable to a reader
# that strips a BOM only there. Losing the race the other way costs only this
# extra assurance: the helper republishes the canonical form, the check below
# reports the marker missing, and nothing the operator had is gone.
#
# A file that exists and cannot be appended to is a failure to prepare, not an
# absent file. Letting it through would leave the check silently disabled and
# the step reporting the merge ran, which is the false pass the mark exists to
# close.
USER_SETTINGS="$HOME/.claude/settings.json"
SETTINGS_PROBE=false
if [ -f "$USER_SETTINGS" ]; then
  printf '\n\n' >> "$USER_SETTINGS" || fail "could not mark $USER_SETTINGS; the user-level merge cannot be verified"
  SETTINGS_PROBE=true
fi

# --- 1. Bootstrap via install command ---------------------------------------
next_step "Run install command: $INSTALL_CMD"
# Use eval so multi-command strings (with && chains) parse as shell, not
# as a single command's argv.
if ! eval "$INSTALL_CMD"; then
  fail "install command returned non-zero"
fi
pass "install command completed"

# --- 2. Check consumer files ------------------------------------------------
next_step "Consumer project files present"
CONSUMER_FILES=(
  "AGENTS.md"
  "CLAUDE.md"
  "agents/codex.md"
  ".agent-config/AGENTS.md"
)
for f in "${CONSUMER_FILES[@]}"; do
  [ -e "$f" ] || fail "missing $f"
  pass "$f"
done
# Bootstrap script is platform-appropriate: bootstrap.sh on Unix,
# bootstrap.ps1 on Windows (Git Bash / MSYS / Cygwin, where the npm
# shim downloads the PowerShell variant). Accept either.
if [ -f .agent-config/bootstrap.sh ] || [ -f .agent-config/bootstrap.ps1 ]; then
  pass ".agent-config/bootstrap.{sh,ps1}"
else
  fail "missing both .agent-config/bootstrap.sh and .agent-config/bootstrap.ps1"
fi

next_step "Skill pointer commands present"
for skill in "${EXPECTED_SKILLS[@]}"; do
  f=".claude/commands/$skill.md"
  [ -f "$f" ] || fail "missing $f"
  pass "$f"
done

next_step "Codex skill links present"
case "$(uname -s)" in
  MINGW*|MSYS*|CYGWIN*)
    skip "Codex skill links are not created on Windows"
    ;;
  *)
    if [ -L ".agents/skills" ]; then
      fail ".agents/skills must be a directory of per-skill symlinks, not a symlink"
    fi
    for skill in "${EXPECTED_SKILLS[@]}"; do
      [ -f ".claude/skills/$skill/SKILL.md" ] || fail "missing .claude/skills/$skill/SKILL.md"
      link=".agents/skills/$skill"
      if [ ! -L "$link" ]; then
        fail "missing Codex skill symlink $link"
      fi
      target=$(readlink "$link")
      case "$target" in
        "../../.claude/skills/$skill"|"../../skills/$skill") ;;
        *) fail "unexpected Codex skill link target for $link: $target (expected ../../.claude/skills/$skill or ../../skills/$skill)" ;;
      esac
      [ -f "$link/SKILL.md" ] || fail "broken Codex skill link $link (missing SKILL.md)"
      pass "$link -> $target"
    done
    ;;
esac

next_step "User-level hooks deployed"
HOOK_FILES=(
  "$HOME/.claude/hooks/guard.py"
  "$HOME/.claude/hooks/session_bootstrap.py"
)
for f in "${HOOK_FILES[@]}"; do
  [ -f "$f" ] || fail "missing $f"
  pass "$f"
done

next_step "User-level statusLine deployed"
STATUSLINE_FILE="$HOME/.claude/statusline.py"
[ -f "$STATUSLINE_FILE" ] || fail "missing $STATUSLINE_FILE"
[ -f "$USER_SETTINGS" ] || fail "missing $USER_SETTINGS"
# The canonical form ends in exactly one newline. Finding the second one this
# script appended means the merge never rewrote the file, so the statusLine
# entry below is whatever a previous run left behind. An mtime comparison
# cannot stand in for this: stat reports whole seconds, and a fast install
# lands in the one its own snapshot was taken in.
# The bytes are read through od because command substitution strips trailing
# newlines, so comparing the tail as a string compares two empty strings.
SETTINGS_TAIL=$(tail -c 2 "$USER_SETTINGS" | od -An -tx1 | tr -d ' \n')
if $SETTINGS_PROBE && [ "$SETTINGS_TAIL" = "0a0a" ]; then
  fail "$USER_SETTINGS still carries the pre-install marker; the user-level merge did not rewrite it, so the statusLine entry below may be stale from a prior smoke run"
fi
grep -q '"statusLine"' "$USER_SETTINGS" || fail "missing statusLine entry in $USER_SETTINGS"
grep -q '\.claude/statusline\.py' "$USER_SETTINGS" || fail "statusLine command in $USER_SETTINGS does not reference ~/.claude/statusline.py"
pass "$STATUSLINE_FILE + settings entry (merge rewrote the file)"

# --- 3. Generated-file header --------------------------------------------
next_step "Generated per-agent files carry the GENERATED FILE header"
for f in CLAUDE.md agents/codex.md; do
  grep -q "GENERATED FILE" "$f" || fail "$f missing GENERATED marker"
  pass "$f carries the marker"
done

next_step "Check agent configuration and skill rosters"
CONFIG_PROBE=1
run_agent_probes || exit 1
green "=== remote-smoke: all executed checks passed ==="
