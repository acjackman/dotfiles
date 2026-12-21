#!/usr/bin/env bash
# wt-t3-hook.sh - Pre-remove/merge hook: refuse while a T3 Code thread uses the worktree
#
# T3 counterpart to wt-tmux-hook.sh / wt-rex-hook.sh. T3 agents run outside any
# terminal multiplexer, so those hooks can't see them.
# Usage: wt-t3-hook.sh <worktree_path> (passed as a {{ worktree_path }} template arg).
# Aborts when an unsettled, unarchived thread has this worktree (or a dir inside
# it) as its worktree. Settle or archive the thread in T3 first.
# The thread running `wt remove` ($T3CODE_THREAD_ID) is left out.
# No t3 CLI, no running server, or no T3 project for the repo: nothing to check.

set -euo pipefail

worktree_path=${1:?usage: wt-t3-hook.sh <worktree_path>}

PATH="$HOME/.local/bin:$HOME/.t3/bin:$PATH"
command -v t3 >/dev/null 2>&1 || exit 0

wt_path_real="$(cd "$worktree_path" && pwd -P)"

# `thread list` omits worktreePath, so list first, then `show` only the
# unsettled threads (few, where `show` costs ~0.5 s each).
threads=$(t3 thread list --project "$wt_path_real" --json 2>/dev/null |
  jq -r --arg self "${T3CODE_THREAD_ID:-}" \
    '.[] | select((.settled | not) and .threadId != $self) | .threadId') || exit 0

busy=()
for t in $threads; do
  info=$(t3 thread show "$t" --json --messages 0 2>/dev/null |
    jq -r '.thread | select(.archived | not) |
      [.worktreePath // "", .status // "", .title // "", .link // ""] | @tsv') || continue
  [[ -n "$info" ]] || continue
  IFS=$'\t' read -r wtp status title link <<<"$info"
  [[ -n "$wtp" ]] || continue
  wtp_real="$(cd "$wtp" 2>/dev/null && pwd -P)" || continue
  case "$wtp_real" in
    "$wt_path_real"|"$wt_path_real"/*) busy+=("$status	$title	$link") ;;
  esac
done

if [[ ${#busy[@]} -gt 0 ]]; then
  echo "error: unsettled T3 Code threads use this worktree:" >&2
  for entry in "${busy[@]}"; do
    IFS=$'\t' read -r status title link <<<"$entry"
    echo "  [$status] $title" >&2
    echo "    → $link" >&2
  done
  echo "Settle or archive these threads before proceeding." >&2
  exit 1
fi
