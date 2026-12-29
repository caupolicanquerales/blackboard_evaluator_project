#!/usr/bin/env python3
"""agent-coder - obligation: a queued stage-2 record whose AST contract is current and whose payload is owed.

The only PAID step of the green phase, and nothing else. An ADR-002 watcher over `blackboard/queue/`
(see `_stage_agent.py`) whose session writes `coder-changes/<T2>.json` and stops: weaving is the
`tool-code-weaver` watcher, the frozen-test verdict and the move to `complete/` are `tool-green-gate`,
and the AST contract is `tool-ast-extractor` (`tdd_stage2`).

Wake (all of): every `dependsOn` complete; `tdd_stage2.ast_context_valid(T1)`; and either no payload yet
(the first session, or the INFORMED session of a restored unit), or a payload that the weaver bounced
(`payload_invalid`, free, capped) or the green gate judged red (the verdict is the feedback).
A session whose payload did not move after feedback is itself a failed attempt (charged by the ledger).
Runs only when `settings.DRAIN_MODE` is "watchers" (`SWARM_DRAIN_MODE`).
"""
import importlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib  # noqa: E402
import attempt_ledger  # noqa: E402
import dispatchers  # noqa: E402
import lifecycle  # noqa: E402
import red_guard  # noqa: E402
import settings  # noqa: E402
import task_queue  # noqa: E402
import tdd_stage2  # noqa: E402
from _stage_agent import StageAgent  # noqa: E402


class Coder(StageAgent):
    role = 'agent-coder'
    target_agent = settings.STAGE_AGENTS[2]
    stage = 2

    PROJECT_LOCK = False         # a coder session writes only blackboard/coder-changes/<id>.json;
                                 # it never mutates the project tree (the weaver/gate own that
                                 # lock), so it must not queue behind the tester on the tree lock

    backend = "github"           # INDICATION: .github/agents/<agent-id>.agent.md
                                 # (SWARM_BACKEND=opencode or --backend switches the tree)

    # ------------------------------------------------------------------ obligation
    def _decision(self, task):
        """None (nothing owed) | ("session", feedback_or_None) | ("quarantine", detail)."""
        t1 = tdd_stage2.tester_id_of(task)
        if not t1 or not tdd_stage2.ast_context_valid(t1):
            return None                              # the extractor owes the contract first
        sha = tdd_stage2.payload_sha(task["id"])
        if sha is None:
            return tdd_stage2.informed_state(task)   # first session, or a restored unit's informed one
        weave = tdd_stage2.weave_result(task["id"])
        if weave.get("payload_sha") == sha and tdd_stage2.rejection_is_stale(weave):
            return None                              # the changed weaver re-judges these bytes first
        if weave.get("payload_sha") == sha and weave.get("outcome") == "payload_invalid":
            return ("session", weave.get("reason"))  # the weaver bounced the payload: free, capped
        verdict = tdd_stage2.verdict(task["id"])
        if verdict.get("payload_sha") == sha and verdict.get("status") == "red":
            ledger = attempt_ledger.read(task["id"])
            if ledger.get("signature") and ledger.get("fed") == ledger.get("signature"):
                return None                          # already shown; a new payload is awaited
            return tdd_stage2.informed_state(task)
        return None                                  # woven/gated by the tool watchers

    def _ready(self):
        return {key: task for key, task in super()._ready().items() if self._decision(task) is not None}

    def gate(self, key):
        """A finished session discharged the coder's duty (a payload, or a charged failure whose
        informed retry is a NEW wake bounded by the attempt ledger): the post-session obligation
        must not read as a refusal, or the watcher would park a unit that still has attempts."""
        return None

    def blockers(self, key):
        blockers = list(super().blockers(key))
        task = task_queue.load_index().get(key) or {}
        t1 = tdd_stage2.tester_id_of(task) if task else None
        error = tdd_stage2._read_json(settings.AST_CONTEXT_DIR / f"{t1}.error.json") if t1 else None
        if error:
            blockers.append(f"{t1} AST contract unavailable ({error.get('kind')}): {str(error.get('reason'))[:160]}")
        return blockers

    # ------------------------------------------------------------------ session
    def _session_unlocked(self, message, key=None):
        task = task_queue.load_index().get(key)
        if task is None:
            return (False, f"{key} is not queued")
        decision = self._decision(task)
        if decision is None:
            return (False, f"{key}: nothing is owed to a coder any more")
        action, feedback = decision
        if action == "quarantine":
            tdd_stage2.quarantine_unit(task, feedback)
            return (False, f"{key} quarantined: {str(feedback)[:300]}")
        blocked = lifecycle.session_block(key)
        if blocked:
            tdd_stage2.quarantine_unit(task, blocked)
            return (False, f"{key} quarantined: {blocked}")
        label, path = self.profile_source()
        if label is None:
            return (False, path)
        backend_name = self.resolved_backend()
        _lib.ledger("launch", role=self.role, key=key, backend=backend_name, agent=self.target_agent,
                    profile=str(Path(path).relative_to(_lib.ROOT)))
        impl = importlib.import_module("opencode_backend" if backend_name == "opencode" else "copilot_backend")
        invoke = impl.invoke_for(self._args(key, backend_name))
        before, sha_before = red_guard.snapshot(task), tdd_stage2.payload_sha(key)
        if feedback:
            tdd_stage2.mark_fed(task)
        lifecycle.record_session(key)
        ok, reason = invoke(task, feedback)
        scope_note = red_guard.enforce_scope(task, before, strict=True)
        if scope_note:
            print(f"[scope ] {key} {scope_note}")
        dispatchers.invalidate_payload_cache()
        if not ok:                                   # an agent failure is not retried (as before)
            tdd_stage2.quarantine_unit(task, reason)
            return (False, f"{key} quarantined: {str(reason)[:300]}")
        sha_after = tdd_stage2.payload_sha(key)
        if sha_after is None:
            failure = "agent finished but wrote no coder payload"
        elif sha_after == sha_before and feedback:
            failure = f"the coder re-submitted an unchanged payload after: {str(feedback)[:300]}"
        else:
            return (True, "")                        # the weaver watcher wakes on the new payload
        # This session failed HERE (no payload / unchanged payload): the detecting role records it.
        # The charge runs through tdd_stage2.charge_failure (the single writer of `consumed`) and the
        # verdict through write_verdict - disjoint from green-gate's gate-red path, so never a
        # double charge. See tdd_stage2 OWNERSHIP.
        verdict, text = tdd_stage2.charge_failure(task, failure)
        if verdict == "quarantine":
            tdd_stage2.quarantine_unit(task, text)
            return (False, f"{key} quarantined: {text[:300]}")
        tdd_stage2.write_verdict(task, "red", text)
        return (True, "")


if __name__ == "__main__":
    sys.exit(Coder().main())
