#!/usr/bin/env python3
"""tool-green-gate - obligation: a woven payload with no verdict for its (payload, tree) state.

A deterministic verifier watcher (see `_tool_agent.py`; no LLM). Wake: `weave-results/<T2>.json`
matches the current payload sha and is `applied` / `no_op` with no sibling payload still pending
(or `rejected_charged`, which only needs charging), and `green-verdicts/<T2>.json` is missing,
for another payload, or a deferral whose tree moved / whose awaited units completed.

Work (under `stage-project.<project>`): the engine re-runs the FROZEN test (`test_gate.green_test_result`,
one suite run per tree fingerprint) and writes `green-verdicts/<T2>.json`:

    green      -> moves the unit to complete/ (this watcher is the ONLY writer of that move)
    red        -> records the verdict and charges the attempt. The charge runs through
                  `tdd_stage2.charge_failure` (the single writer of `consumed`) and the verdict
                  through `tdd_stage2.write_verdict` (the single writer of green-verdicts/); each
                  is invoked by whichever role DETECTS the failure - this watcher for a gate red,
                  agent-coder for its own no-payload/unchanged session failure. The two paths are
                  disjoint, so a failure is never charged twice. agent-coder wakes with the verdict
                  as feedback, or the unit is quarantined when its budget is spent
    deferred   -> the failure belongs to a peer (reopen request filed / peers outstanding): nothing charged
    environment fault (test cannot execute, unresolvable symbols) -> parks, charges nobody
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib  # noqa: E402
import dispatchers  # noqa: E402
import lifecycle  # noqa: E402
import red_guard  # noqa: E402
import settings  # noqa: E402
import task_queue  # noqa: E402
import tdd_engine  # noqa: E402
import tdd_stage2  # noqa: E402
import test_gate  # noqa: E402
from _tool_agent import ToolAgent, project_lock  # noqa: E402


class GreenGate(ToolAgent):
    role = "tool-green-gate"
    tool = "green-gate"
    timeout = settings.TEST_GATE_TIMEOUT + settings.WAVE_GATE_TIMEOUT
    max_attempts = 1

    def _task(self, key):
        return tdd_stage2.queued_task(key)

    def keys(self):
        out = []
        for _key, _file, task, reason in task_queue.read_queue():
            if not reason and isinstance(task, dict) and task.get("stage") == settings.TDD_STAGE:
                out.append(str(task["id"]))
        return out

    def obligation(self, key):
        task = self._task(key)
        sha = tdd_stage2.payload_sha(key) if task else None
        result = tdd_stage2.weave_result(key)
        if task is None or not sha or result.get("payload_sha") != sha:
            return None
        outcome = result.get("outcome")
        verdict = tdd_stage2.verdict(key)
        current = verdict.get("payload_sha") == sha
        if outcome == "rejected_charged":
            return None if current else f"{key}: the weaver rejected payload {sha[:12]}; the attempt is uncharged"
        if outcome not in ("applied", "no_op"):
            return None
        if tdd_engine._sibling_payloads_pending(task):
            return None                    # one wave of gates once the whole domain is woven
        if not current or verdict.get("status") == "green":     # a green verdict of a queued unit is stale
            return f"{key}: woven payload {sha[:12]} has no verdict"
        if verdict.get("status") == "deferred":
            done = task_queue.complete_task_ids()
            if verdict.get("tree_fp") != tdd_stage2.tree_fingerprint(task) or (
                    verdict.get("waiting_on") and all(str(t) in done for t in verdict["waiting_on"])):
                return f"{key}: the deferral's tree moved or its awaited units completed"
        return None                        # red: the coder's turn; quarantined units left the queue

    def blockers(self, key):
        """WHY a healthy unit is held (P1): the same-domain siblings the one-wave gate waits
        on, named with their state. Empty when nothing holds the unit. This is the reason a
        held unit used to sit in the queue silently; `doctor.py` and `status.py` surface it."""
        task = self._task(key)
        if task is None:
            return ()
        out = []
        for pid, state in tdd_engine._sibling_holds(task):
            note = ("permanently exhausted - run `board.py isolate-domain <project> --apply` "
                    "to gate without it" if state == "exhausted" else
                    "not yet implemented" if state == "unimplemented" else
                    "quarantined - retry it or isolate it")
            out.append(f"awaiting sibling {pid} ({state}): {note}")
        return tuple(out)

    def facts(self, key):
        task = self._task(key)
        verdict = tdd_stage2.verdict(key)
        return {"payload": tdd_stage2.payload_sha(key) or "absent",
                "tree": tdd_stage2.tree_fingerprint(task) if task else "absent",
                "verdict": verdict.get("status", "none") + str(verdict.get("tree_fp", ""))}

    def run_inputs(self, key):
        return {"input_sha": (tdd_stage2.payload_sha(key) or "")[:16]}

    # ------------------------------------------------------------------ the verdict
    def run_tool(self, key):
        task = self._task(key)
        if task is None:
            return False, f"{key} is not queued"
        with project_lock(task["project"], ttl=self.timeout + 240):
            return self._adjudicate(task)

    def _quarantine(self, task, detail, status="quarantined"):
        tdd_stage2.write_verdict(task, status, detail)
        tdd_stage2.quarantine_unit(task, detail)
        return True, f"{task['id']} quarantined"

    def _charged(self, task, reason, tree_fp=None):
        decision, text = tdd_stage2.charge_failure(task, reason)
        if decision == "quarantine":
            return self._quarantine(task, text)
        tdd_stage2.write_verdict(task, "red", text, tree_fp=tree_fp)
        print(f"[tdd ] {task['id']} verification failed; the coder is woken with the verdict")
        return True, "red"

    def _adjudicate(self, task):
        result = tdd_stage2.weave_result(task["id"])
        if result.get("outcome") == "rejected_charged":
            return self._charged(task, result.get("reason") or "weave rejected")
        tamper = red_guard.restore_frozen_test(task)
        if tamper:
            print(f"[freeze] {task['id']} {tamper}")
        tree_fp = tdd_stage2.tree_fingerprint(task)
        t1 = task_queue.load_index(include_error=True).get(tdd_stage2.tester_id_of(task) or "")
        gap = dispatchers.red_phase_dependency_gap(t1) if t1 else []
        if gap:
            return False, (f"fatal: {task['id']} tests import {len(gap)} package(s) no task produces and "
                           f"the scaffold classpath lacks: {', '.join(gap)}")
        problem, outcome = test_gate.green_test_result(task)
        if outcome is not None and outcome.get("status") == "not_run":
            return False, (f"fatal: {task['id']} test gate could not EXECUTE "
                           f"({str(outcome.get('reason'))[:160]}): an environment fault, nobody's unit defect")
        if problem is None:
            tdd_stage2.write_verdict(task, "green", "", tree_fp=tree_fp)
            tdd_stage2.complete_unit(task)
            return True, "green"
        holes = tdd_engine._unresolvable_missing(outcome, task)
        if holes:
            return False, (f"fatal: {task['id']} cannot compile against {len(holes)} symbol(s) no queued task "
                           f"exports and no source declares: {', '.join(holes[:8])} - a scheduling hole, "
                           "close it with: python3 witness/closure.py --project-root <root> --emit")
        try:
            owners = tdd_engine._reopen_contract_regression_owners(outcome, task)
            mock_owner = tdd_engine._mock_impossible_owner(outcome, task)
            if not owners and mock_owner:
                state = task_queue.request_reopen(mock_owner, task["id"],
                                                  "mockability gap: closed a type a frozen test stubs")
                if state == "refused":
                    raise tdd_engine.ExhaustedTask(f"mock-closing owner {mock_owner} exhausted its reopen "
                                                   "budget (MAX_REOPENS)")
                owners = [mock_owner] if state in ("filed", "pending") else []
        except tdd_engine.ExhaustedTask as spent:
            return self._quarantine(task, lifecycle.mark_exhausted(task["id"], str(spent)))
        if owners or tdd_engine._blocked_by_peers(outcome, task):
            tdd_stage2.write_verdict(task, "deferred", problem, tree_fp=tree_fp, waiting_on=list(owners))
            print(f"[wait ] {task['id']} deferred: the failure belongs to a peer; nothing charged")
            return True, "deferred"
        return self._charged(task, problem, tree_fp)


if __name__ == "__main__":
    sys.exit(GreenGate().main())
