#!/usr/bin/env bash
# launch-plan-github.sh — drive the blackboard-swarm watchers on the GitHub
# backend, AGENT BY AGENT (ADR-002). Today's first two:
#
#   domain-boundary-discovery-specialist  wakes: seed present, no lawful slices
#   domain-context-mapping-specialist     wakes: a lawful slice, no lawful map
#
# There is NO orchestrator here: launch only starts independent processes
# (nohup + pidfile) and walks away. Order lives on the board: discovery's
# artifact is what wakes mapping. Each claim runs ONE headless
# `copilot -s --agent "<profile>"`; artifacts publish only through the gated
# writers, refusals requeue, and the hop ceiling parks loudly.
#
# usage (agent name optional; omitted = the two first agents):
#   ./launch-plan-github.sh launch [agent ...]   # start watchers (watch mode)
#   ./launch-plan-github.sh once   [agent ...]   # one sweep each, foreground
#   ./launch-plan-github.sh status [agent ...]   # running? backend+profile, wake list
#   ./launch-plan-github.sh logs   [agent ...]   # tail of each watcher log
#   ./launch-plan-github.sh stop   [agent ...]   # terminate them
#
# agent-by-agent test flow, e.g. discovery only:
#   ./launch-plan-github.sh launch domain-boundary-discovery-specialist
#   ./launch-plan-github.sh status
#   ./launch-plan-github.sh stop   domain-boundary-discovery-specialist
#
# preflight: copilot on PATH; the GitHub profile tree must carry the profile.
set -euo pipefail
cd "$(dirname "$0")"

BACKEND=github
INTERVAL="${SWARM_INTERVAL:-10}"
SEED="${SWARM_SEED:-}"                    # e.g. SWARM_SEED=seed/003_description.md
LEDGER=blackboard/swarm/ledger

# known watchers — extend this list as each agent migrates (planner/emitter
# included); the script never grows ORDER, only names.
KNOWN=(
  domain-boundary-discovery-specialist
  domain-context-mapping-specialist
  agent-strategy-architect
  agent-database-architect
  agent-security-architect
  agent-performance-architect
  agent-ai-architect
)
DEFAULT_TWO=(
  domain-boundary-discovery-specialist
  domain-context-mapping-specialist
)

TARGETS=()
pick_targets() {  # args -> TARGETS array; empty args -> the two first agents
  TARGETS=()
  if [ "$#" -eq 0 ]; then
    TARGETS=("${DEFAULT_TWO[@]}")
    return 0
  fi
  for want in "$@"; do
    local ok=0
    for k in "${KNOWN[@]}"; do
      [ "$k" = "$want" ] && ok=1 && break
    done
    if [ "$ok" -ne 1 ]; then
      echo "FATAL: unknown agent '${want}' (known: ${KNOWN[*]})" >&2
      return 2
    fi
    TARGETS+=("$want")
  done
}

preflight() {  # one arg = agent name
  local w=$1
  command -v copilot >/dev/null 2>&1 \
    || { echo "FATAL: copilot CLI not on PATH"; exit 2; }
  [ -f ".github/agents/${w}.agent.md" ] \
    || { echo "FATAL: profile missing: .github/agents/${w}.agent.md"; exit 2; }
  [ -f "watchers/${w}.py" ] \
    || { echo "FATAL: watcher missing: watchers/${w}.py"; exit 2; }
}

alive() {
  local pf=$1
  [ -f "$pf" ] && kill -0 "$(cat "$pf")" 2>/dev/null
}

do_once() {
  pick_targets "$@" || exit 2
  for w in "${TARGETS[@]}"; do
    preflight "$w"
    echo "== ${w} (backend ${BACKEND})"
    local extra=()
    [ -n "$SEED" ] && extra=(--seed "$SEED")
    python3 -u "watchers/${w}.py" --once --backend "${BACKEND}" "${extra[@]}" || true
  done
}

do_launch() {
  pick_targets "$@" || exit 2
  mkdir -p "${LEDGER}"
  for w in "${TARGETS[@]}"; do
    preflight "$w"
    local pf="${LEDGER}/watcher-${w}.pid"
    if alive "$pf"; then
      echo "${w}: already running (pid $(cat "$pf"))"
      continue
    fi
    local extra=()
    [ -n "$SEED" ] && extra=(--seed "$SEED")
    # setsid: the watcher leads its OWN process group, so `stop` can kill the
    # group INCLUDING the copilot child it may have spawned - stopping the
    # swarm must never leave a session billing (the orphan lesson, 2026-12-02).
    # python3 -u: unbuffered log, so `logs` shows live progress, not a post-mortem.
    setsid nohup python3 -u "watchers/${w}.py" --watch --backend "${BACKEND}" \
      --interval "${INTERVAL}" "${extra[@]}" \
      >> "${LEDGER}/watcher-${w}.log" 2>&1 &
    echo $! > "$pf"
    echo "${w}: started (pid $!) -> ${LEDGER}/watcher-${w}.log"
  done
  echo "board: blackboard/ — status: $0 status — stop: $0 stop"
}

do_status() {
  pick_targets "$@" || exit 2
  for w in "${TARGETS[@]}"; do
    local pf="${LEDGER}/watcher-${w}.pid" state="stopped"
    alive "$pf" && state="running(pid $(cat "$pf"))"
    printf '%-40s %s\n' "$w" "$state"
    local extra=()
    [ -n "$SEED" ] && extra=(--seed "$SEED")
    python3 "watchers/${w}.py" --status --backend "${BACKEND}" "${extra[@]}" || true
  done
}

do_logs() {
  pick_targets "$@" || exit 2
  for w in "${TARGETS[@]}"; do
    echo "== ${w}"
    tail -n 15 "${LEDGER}/watcher-${w}.log" 2>/dev/null || echo "  (no log yet)"
  done
}

do_stop() {
  pick_targets "$@" || exit 2
  for w in "${TARGETS[@]}"; do
    local pf="${LEDGER}/watcher-${w}.pid"
    if alive "$pf"; then
      local pid; pid=$(cat "$pf")
      # kill the whole process group (watcher + its copilot child); fall back
      # to the bare pid when the group is already gone
      kill -TERM -- -"$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null
      echo "${w}: stopped (pgid $pid)"
    else
      echo "${w}: not running"
    fi
    rm -f "$pf"
  done
}

cmd="${1:-launch}"; shift || true
case "$cmd" in
  launch)     do_launch "$@" ;;
  once|--once) do_once   "$@" ;;
  status)     do_status "$@" ;;
  logs)       do_logs   "$@" ;;
  stop)       do_stop   "$@" ;;
  *) echo "usage: $0 {launch|once|status|logs|stop} [agent ...]";
     echo "known agents: ${KNOWN[*]}"; exit 2 ;;
esac
