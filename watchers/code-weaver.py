#!/usr/bin/env python3
"""tool-code-weaver - obligation: a schema-valid coder payload whose sha has no weave result.

A deterministic tool watcher (see `_tool_agent.py`; no LLM, no profile). Wake: `coder-changes/<T2>.json`
parses as a payload and `weave-results/<T2>.json` is missing, carries another `payload_sha`, or is a
failed result for a tree that has since moved. Claim `tool-code-weaver.<T2>` and, for the tree
mutation, `stage-project.<project>`. Work: `restore_frozen_test` -> `_reset_stale_weave` -> the
weaver jar (with the optional semantic gate from `settings.WEAVER_CLASSPATH`). Output:
`weave-results/<T2>.json` with `payload_sha`, `tree_before`, `tree_after` and a typed `outcome`:

    applied | no_op        -> green-gate wakes
    payload_invalid        -> agent-coder wakes with the weaver's diagnostics (free bounce, capped)
    rejected_charged       -> green-gate charges the attempt (bounce cap spent, or a semantic rejection)
    blocked                -> environment/target fault: parks, charges nobody (tool jar rebuilt = new input)

One attempt per (payload_sha, tree_before): the same bytes on the same tree weave the same way.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib  # noqa: E402
import dispatchers  # noqa: E402
import red_guard  # noqa: E402
import settings  # noqa: E402
import task_queue  # noqa: E402
import tdd_stage2  # noqa: E402
import workspace  # noqa: E402
from _tool_agent import ToolAgent, project_lock  # noqa: E402

OUTCOMES_FINAL = ("applied", "no_op", "payload_invalid", "rejected_charged")


class CodeWeaver(ToolAgent):
    role = "tool-code-weaver"
    tool = "code-weaver"
    timeout = settings.WEAVER_DISPATCH_TIMEOUT
    max_attempts = 1

    def _task(self, key):
        return tdd_stage2.queued_task(key)

    def keys(self):
        out = []
        for _key, _file, task, reason in task_queue.read_queue():
            if (not reason and isinstance(task, dict) and task.get("stage") == settings.TDD_STAGE
                    and tdd_stage2.payload_sha(task["id"]) and not tdd_stage2.payload_schema_problem(task["id"])):
                out.append(str(task["id"]))
        return out

    def _settled(self, task):
        result = tdd_stage2.weave_result(task["id"])
        if result.get("payload_sha") != tdd_stage2.payload_sha(task["id"]):
            return False
        outcome = result.get("outcome")
        if tdd_stage2.rejection_is_stale(result):
            return False                             # the weaver changed: the refusal is owed again
        return outcome in OUTCOMES_FINAL              # blocked / unknown: owed until the environment moves

    def obligation(self, key):
        task = self._task(key)
        if task is None or self._settled(task):
            return None
        return f"{key}: payload {str(tdd_stage2.payload_sha(key))[:12]} has no weave result"

    def facts(self, key):
        task = self._task(key)
        return {"payload": tdd_stage2.payload_sha(key) or "absent", "tool": tdd_stage2.weaver_identity(),
                "tree": tdd_stage2.tree_fingerprint(task) if task else "absent"}

    def blockers(self, key):
        result = tdd_stage2.weave_result(key)
        if result.get("outcome") == "blocked" and result.get("payload_sha") == tdd_stage2.payload_sha(key):
            return [f"{key} weave blocked: {str(result.get('reason'))[:200]}"]
        return ()

    def run_inputs(self, key):
        return {"input_sha": (tdd_stage2.payload_sha(key) or "")[:16], "tool_sha": tdd_stage2.weaver_identity()}

    def run_tool(self, key):
        task = self._task(key)
        if task is None:
            return False, f"{key} is not queued"
        project_root = workspace.project_root_for(task["project"])
        sha = tdd_stage2.payload_sha(key)
        with project_lock(task["project"], ttl=self.timeout + 240):
            tamper = red_guard.restore_frozen_test(task)
            if tamper:
                print(f"[freeze] {key} {tamper}")
            before = tdd_stage2.tree_fingerprint(task)
            tdd_stage2.discard_stale_verdict(key)
            reason = dispatchers.run_code_weaver_dispatcher(task)
            after = tdd_stage2.tree_fingerprint(task)
        result = tdd_stage2._read_json(settings.WEAVE_RESULTS_DIR / f"{key}.json") or {}
        weave = result.get("weave") if isinstance(result.get("weave"), dict) else {}
        reason_text = str(reason or "")
        if reason is None:
            outcome = "no_op" if weave.get("status") == "no_op" else "applied"
        elif reason_text.startswith(dispatchers.TOOL_BLOCKER):
            outcome = "blocked"
        elif reason_text.startswith(dispatchers.WEAVE_REJECT):
            outcome = "payload_invalid" if tdd_stage2.record_bounce(task) else "rejected_charged"
        else:
            outcome = "rejected_charged"
        result.update({"task_id": key, "payload_sha": sha, "tree_before": before, "tree_after": after,
                       "outcome": outcome, "reason": reason_text[:1500], "weaver_sha": tdd_stage2.weaver_identity(),
                       "attempt_key": tdd_stage2.sha_bytes(sha, before), "woven_at": int(time.time())})
        settings.WEAVE_RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        (settings.WEAVE_RESULTS_DIR / f"{key}.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return outcome != "blocked", f"{outcome}: {reason_text[:160]}"


if __name__ == "__main__":
    sys.exit(CodeWeaver().main())
