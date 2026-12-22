"""drain_report - the operator drain reports, as pure functions: the per-pass
heartbeat, the closure verdict, the stuck-queue escalation text and the terminal delivered-tree
verdict. Reporting only: nothing here schedules, bills or moves a record.
`watchers/board.py tree-report` prints the tree
verdict and the assembly watcher runs the wave-convergence gate."""
import json
import time

import assembly
import closure
import ddd
import settings
import task_queue
import tdd_engine
import workspace











def terminal_tree_report(gate=None):
    """A DETERMINISTIC verdict on the delivered bytes at every terminal exit (a cached boot
    verdict can be stale after a quarantine rollback). Board-driven by design: a domain
    whose stage-4 assembly NEVER ran is reported as `NEVER BOOTED`, not silently skipped.
    Zero agent sessions: the gate command is the deterministic boot;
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
    control to fit an implementation, record it). The gate requires a control's entry id or an accepted posture, and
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
