"""drain_report - the operator reports the old drain printed, as pure functions: the per-pass
heartbeat, the closure verdict, the stuck-queue escalation text and the terminal delivered-tree
verdict. Reporting only: nothing here schedules, bills or moves a record. (Extracted from the
deleted orchestration/drain_flow.py in M5; `watchers/board.py tree-report` prints the tree
verdict and the assembly watcher runs the wave-convergence gate.)"""
import json
import time

import assembly
import closure
import ddd
import settings
import task_queue
import tdd_engine
import workspace


def pass_summary(pass_started, processed, blocked):
    """One heartbeat line per drain pass: wall cost plus the cumulative board
    counters, so progress is readable across restarts without parsing the log."""
    def count(folder):
        try:
            # task records only: the architect's strategy files also live under the board
            return sum(1 for f in folder.glob("*.json")
                       if '"id"' in f.read_text(encoding="utf-8", errors="ignore"))
        except OSError:
            return 0
    print("[pass  ] wall {:.1f}s | queue {} complete {} quarantined {} | processed {} blocked {}"
          .format(time.monotonic() - pass_started, count(settings.QUEUE_DIR),
                  count(settings.COMPLETE_DIR), count(settings.ERROR_DIR),
                  processed, len(blocked or [])))




def closure_blockers():
    """Summary of test imports without producer tasks, per domain (empty string when closed)."""
    root = workspace.get_project_root()
    index = task_queue.load_index(include_error=True)
    offenders = []
    services = sorted((root / settings.PROJECTS_SUBDIR).glob("*")) if (root / settings.PROJECTS_SUBDIR).is_dir() else []
    for service in services:
        found = closure.gaps(service, service.name, index)
        if found:
            names = ", ".join(g["class"] for g in found[:3])
            offenders.append(f"{service.name}: {len(found)} unclosed import(s) [{names}...]")
    return "; ".join(offenders)




def stuck_report(blocked):
    """The stuck-drain escalation text: who blocks, who owns the blockers, what to run.

    A watch drain whose passes bill nothing and complete nothing while tasks stay
    blocked is provably waiting on events the engine itself cannot create. The report
    names the quarantined owners and the last deferral reasons so the operator lands
    on the remedy (--retry / closure --emit / source fix) instead of reading a spin.
    """
    import re
    waits = tdd_engine.wait_snapshot()
    quarantined = sorted({match.group(1) for f in settings.ERROR_DIR.glob("*.json")
                          if (match := re.match(r"(T[0-4]-\d{3})", f.name))})
    parts = [f"no progress for {settings.STUCK_PASSES_FATAL} consecutive passes: "
             f"{len(blocked)} task(s) still blocked"]
    if quarantined:
        head = ", ".join(quarantined[:12]) + (", ..." if len(quarantined) > 12 else "")
        parts.append(f"quarantined in blackboard/error/: {head}")
    for task_id in list(blocked)[:3]:
        if task_id in waits:
            parts.append(f"e.g. {task_id} waits on: {waits[task_id][:150]}")
    parts.append("nothing the engine can do changes this: restore quarantined units with "
                 "--retry [ids], queue missing producers with python3 witness/closure.py --emit, "
                 "or fix the blamed source; then relaunch to continue")
    return " | ".join(parts)




def terminal_tree_report(gate=None):
    """A DETERMINISTIC verdict on the delivered bytes at every terminal exit (seed-002
    supervision gap: the run exited reporting board counts plus a CACHED 16:17 boot
    verdict while the final quarantine rollback had left dangling imports in production
    code). Board-driven by design (2026-11-13 rerun finding): a domain whose stage-4
    assembly NEVER ran is reported as `NEVER BOOTED`, not silently skipped - the old
    report scanned completed T4 records only and inherited the scheduling hole it was
    meant to expose. Zero agent sessions: the gate command is the deterministic boot;
    no stale build output can mask it because the command recompiles. Reporting only -
    this never raises and never requeues."""
    gate = gate or assembly.gate
    index = task_queue.load_index(include_error=True)
    slugs = sorted({str(t.get("project", "")) for t in index.values()
                    if isinstance(t, dict) and t.get("stage") == settings.TDD_STAGE
                    and t.get("project")})
    lines = []
    for slug in slugs:
        record = None
        for file in sorted(settings.COMPLETE_DIR.glob("T4-*.json")):
            try:
                rec = json.loads(file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(rec, dict) and rec.get("project") == slug:
                record = rec
                break
        if (ddd.ai_directive(slug) or {}).get("required") is True:
            lines.append(f"[tree   ] {slug}: AI BY DIRECTIVE - {ddd.ai_required(slug)[1]}"
                          + ("" if ddd.ai_spec_path(slug).is_file()
                             else " BUT NO SPEC ON DISK (the phase never landed)"))
        if ddd.security_waived(slug):
            lines.append(f"[tree   ] {slug}: SECURITY WAIVED by directive in the business description "
                         f"- {ddd._waiver_note(slug)[1]}"
                         + (" BUT A SPEC IS ON DISK (stale: it predates the waiver)"
                            if ddd.security_spec_path(slug).is_file() else ""))
        if record is None:
            lines.append(f"[tree   ] {slug}: RED - NEVER BOOTED: no completed stage-4 assembly "
                         "task exists for this domain - the boot gate never ran, so NOTHING "
                         "proves the application starts (relaunch the drain; assembly is "
                         "queued automatically once the scaffold exists)")
            continue
        try:
            ok, reason = gate(record)
        except Exception as exc:                       # reporting must not crash the exit
            ok, reason = False, f"terminal gate could not run: {exc}"
        lines.append(f"[tree   ] {slug}: "
                     + ("GREEN - the delivered tree compiles and boots" if ok
                        else f"RED - the DELIVERED TREE IS BROKEN: {str(reason)[:500]}"))
    return lines


def surface_security_risks(slug):
    """Print the domain's risk register - every entry, every launch, including the resume path    where the spec was already valid and the phase printed nothing at all.

    A risk is the spec's own record of a conflict it refused to soften (posture rule: never weaken a
    control to fit an implementation, record it). Until now the array was written, machine-checked for
    shape, and then read by nobody: the gate requires a control's entry id or an accepted posture, and
    this prints which of the two the run is living with, so an accepted exposure is a line an operator
    saw, not a field that aged out of a JSON file."""
    accepted = 0
    for entry in ddd.security_risks(slug):
        rid = str(entry.get("id", "R-??"))
        mitigation = str(entry.get("mitigation", "")).strip()
        is_accepted = ddd._risk_is_accepted(mitigation)
        accepted += 1 if is_accepted else 0
        print(f"[risk  ] {slug} {rid}: {str(entry.get('risk', ''))[:150]} -> "
              f"{'ACCEPTED, not mitigated:' if is_accepted else 'control'} {mitigation[:110]}"
              f" | residual: {str(entry.get('residual', ''))[:110]}")
    if accepted:
        print(f"[risk  ] {slug}: {accepted} of {len(ddd.security_risks(slug))} recorded risks are "
              "accepted postures - the run is defended against the rest by choice, not by accident")


def surface_spec_risks(slug, label, risks):
    """The same disclosure channel the security register has (A2/SA6): a risk that is only
    WRITTEN is a risk nobody read. Performance and AI specs carry the register law, so the
    pipeline prints their entries on every launch too - fresh phase, skipped phase, resume."""
    accepted = 0
    for entry in risks:
        rid = str(entry.get("id", "R-??"))
        mitigation = str(entry.get("mitigation", "")).strip()
        is_accepted = ddd._risk_is_accepted(mitigation)
        accepted += 1 if is_accepted else 0
        print(f"[risk  ] {slug}/{label} {rid}: {str(entry.get('risk', ''))[:150]} -> "
              f"{'ACCEPTED, not mitigated:' if is_accepted else 'control'} {mitigation[:110]}"
              f" | residual: {str(entry.get('residual', ''))[:110]}")
    if accepted:
        print(f"[risk  ] {slug}/{label}: {accepted} of {len(risks)} recorded risks are accepted "
              "postures - sized/planned against the rest by choice, not by accident")


def waiver_disclosure(slug):
    """The waiver, stated out loud (and a spec left on disk beside it: the stale contradiction)."""
    if not ddd.security_waived(slug):
        return []
    _waived, note = ddd._waiver_note(slug)
    lines = [f"[sec   ] {slug}: WAIVED by the business description - {note}"]
    if ddd.security_spec_path(slug).is_file():
        lines.append(f"[sec   ] {slug}: a spec is on disk from an earlier run - it now "
                     "contradicts the directive; the emit gate still demands its duties "
                     "be claimed (the conservative reading)")
    return lines
