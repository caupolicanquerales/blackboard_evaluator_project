#!/usr/bin/env bash
# Launch the Blackboard watcher swarm (github backend) with the operator-chosen model.
#
# The witness reads the model ONLY from the environment at watcher-process start
# (witness/settings.py:model_for). There is no .env loader for the watchers, so this
# script is the single durable place to pin it.
#
# Model choice (GitHub Copilot model ids): MAI Code 2 -> "mai-code-2".
# Both variables are overridable, e.g.  SWARM_MODEL=gpt-5 ./start_watchers.sh
# To keep the 8 planning roles on a different model than the drain roles, export
# SWARM_SUPERVISOR_MODEL separately before calling this script.
set -euo pipefail

cd "$(dirname "$0")"

# --- operator decisions -----------------------------------------------------
BACKEND="${BACKEND:-github}"
SEED="${SEED:-$( [ -s blackboard/seed.txt ] && tr -d '[:space:]' < blackboard/seed.txt || echo seed/004_description.md )}"
export SWARM_MODEL="${SWARM_MODEL:-claude-haiku-5.5}"                 # drain roles: container/tester/coder/evaluator/assembly
export SWARM_SUPERVISOR_MODEL="${SWARM_SUPERVISOR_MODEL:-claude-haiku-5.5}"  # the 8 planning roles
export PYTHONUNBUFFERED=1                                       # unbuffered logs (see WATCHERS.txt §1)
export SWARM_BACKEND="$BACKEND"

LOGDIR=/tmp/opencode/watcher-logs
mkdir -p "$LOGDIR"

# --- refuse to double-launch --------------------------------------------------
if pgrep -f 'watchers/[a-z-]*\.py --watch' >/dev/null 2>&1; then
    echo "refusing to launch: watcher processes already running:" >&2
    pgrep -af 'watchers/[a-z-]*\.py --watch' >&2
    echo "stop them first, then rerun." >&2
    exit 1
fi

echo "model: SWARM_MODEL=$SWARM_MODEL  SWARM_SUPERVISOR_MODEL=$SWARM_SUPERVISOR_MODEL"
echo "backend=$BACKEND  seed=$SEED  logs=$LOGDIR"

start () {
    local w="$1"; shift
    local n; n="$(basename "$w" .py)"
    nohup python3 "watchers/$n.py" --watch "$@" > "$LOGDIR/$n.log" 2>&1 &
    echo "started $n (pid $!) -> $LOGDIR/$n.log"
}

# 1) PLAN TIER (9 roles; only discovery needs --seed, the rest read the board fact)
start domain-boundary-discovery-specialist.py --backend "$BACKEND" --seed "$SEED"
for n in domain-context-mapping-specialist agent-strategy-architect agent-database-architect \
         agent-security-architect agent-performance-architect agent-ai-architect \
         agent-planner-architect agent-container; do
    start "$n.py" --backend "$BACKEND"
done

# 2) TDD PHASE (4 LLM roles honor --backend + model; 3 deterministic tools take neither)
for n in agent-tester agent-coder agent-evaluator agent-assembly; do
    start "$n.py" --backend "$BACKEND"
done
for n in ast-extractor code-weaver green-gate; do
    start "$n.py"
done

echo "fleet launched; tail any log under $LOGDIR"
