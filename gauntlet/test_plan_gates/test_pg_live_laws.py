"""test_plan_gates/test_pg_live_laws.py: live engine laws judged through their own refusal
strings - the strategy gate, the observability floor, lint/claim refusals, claim
renumbering, the advisory channel and the replan/retask archive scopes. Zero billing."""
import contextlib
import copy
import io
import json

from ._shared import SEC_REPO, ddd, settings, task_queue

SLUG = "ai-chat-agent"
FIXTURE = SEC_REPO / "gauntlet" / "fixtures" / f"execution-strategy-{SLUG}.json"


def _board(tmp_path, monkeypatch):
    for name in ("QUEUE_DIR", "COMPLETE_DIR", "ERROR_DIR", "ARCHIVE_DIR", "TMP_BASE"):
        folder = tmp_path / name.lower()
        folder.mkdir()
        monkeypatch.setattr(settings, name, folder)


def _unit(tid, export, deps=(), pin=None):
    return {"id": tid, "targetAgent": settings.STAGE_AGENTS[2], "stage": 2,
            "dependsOn": list(deps), "path": f"src/main/java/m/{export}.java",
            "kind": settings.STAGE_KINDS[2][0], "layer": "domain", "feature": None,
            "export": export, "project": "laws",
            "intent": f"{export} owns its state and answers through the tabled methods.",
            "ast_hints": {"package": "com.m", "implements": [],
                          "dependencies": ([{"type": pin[0], "task_id": pin[1]}] if pin else []),
                          "methods": [{"signature": "go()", "returns": "void"}],
                          "meters": [], "routes": [], "config": []}}


def test_strategy_gate_names_each_defect(engine_world, tmp_path, monkeypatch):
    _board(tmp_path, monkeypatch)
    lawful = json.loads(FIXTURE.read_text(encoding="utf-8"))

    def judge(mutate):
        doc = copy.deepcopy(lawful)
        mutate(doc)
        ddd.strategy_path(SLUG).write_text(json.dumps(doc), encoding="utf-8")
        return ddd.validate_strategy(SLUG) or ""

    surface = lawful["surfaces"][0]
    cases = {
        "declares no `surfaces`": lambda d: d.pop("surfaces"),
        "is not one of the": lambda d: d["surfaces"][0].update(context="Nowhere"),
        "must be one of": lambda d: d["surfaces"][0].update(kind="telepathy"),
        "declared twice": lambda d: d["surfaces"].append(dict(surface)),
        "tables no `method`": lambda d: d["surfaces"][0].update(kind="http", method="",
                                                                path="/x"),
        "starting with '/'": lambda d: d["surfaces"][0].update(kind="http", method="GET",
                                                               path="x"),
        "declares no inbound surface": lambda d: d["bounded_contexts"].append("Orphan"),
        "names a correlation key": lambda d: d["observability"].update(
            correlation_key="cid", correlation={}),
    }
    missed = {needle: verdict for needle, mutate in cases.items()
              if needle not in (verdict := judge(mutate))}
    engine_world.check("LL1 the strategy gate refuses each surface, coverage and "
                       "correlation-carrier defect by name", not judge(lambda d: None)
                       and not missed, str(missed)[:600])


def test_observability_floor(engine_world):
    import task_rules
    surfaces = {name: "x" for name in settings.OBSERVABILITY_SURFACES}
    partial = dict(surfaces)
    partial.pop(settings.OBSERVABILITY_SURFACES[0])
    counted = dict(surfaces, step_logs=["payment captured"], metrics=[{"name": "payment.captured"}])
    uncounted = dict(counted, metrics=[{"name": "unrelated.total"}])
    exempted = dict(uncounted, uncounted_steps=[{"step": "payment captured", "reason": "r"}])
    judge = lambda obs: task_rules.strategy_floor_problems({"observability": obs}, "s")
    engine_world.check(
        "LL2 the floor refuses an absent object, a missing surface and an uncounted step "
        "log, and accepts a counted or declared-uncounted one",
        judge({}) and settings.OBSERVABILITY_SURFACES[0] in " ".join(judge(partial))
        and "nobody counts" in " ".join(judge(uncounted))
        and not judge(counted) and not judge(exempted))


def test_lint_and_claim_refusals_carry_reasons(engine_world, tmp_path, monkeypatch):
    _board(tmp_path, monkeypatch)
    task_queue.clear_drafts("laws")
    draft = task_queue.draft_path("laws", "Alpha")
    draft.parent.mkdir(parents=True, exist_ok=True)

    missing = task_queue.claim_draft("laws", "Alpha")[0]
    draft.write_text("{not json", encoding="utf-8")
    broken = (task_queue.lint_draft(draft), task_queue.claim_draft("laws", "Alpha")[0])
    draft.write_text(json.dumps([_unit("T2-001", "A", ["T2-999"])]), encoding="utf-8")
    dangling = (task_queue.lint_draft(draft), task_queue.claim_draft("laws", "Alpha")[0])
    state = task_queue.draft_state("laws", "Alpha")
    task_queue.clear_drafts("laws")
    engine_world.check(
        "LL3 lint and claim refuse a missing, unreadable or dangling draft with the reason, "
        "and a refused draft never reads as fresh",
        "draft file missing" in missing[0]
        and "unreadable JSON" in broken[0] and "unreadable JSON" in broken[1][0]
        and "T2-999" in dangling[0] and "T2-999" in " ".join(dangling[1])
        and state != "fresh", str((missing, broken, dangling, state))[:600])


def test_claim_renumbering_moves_own_references_only(engine_world, tmp_path, monkeypatch):
    _board(tmp_path, monkeypatch)
    task_queue.clear_drafts("laws")
    (settings.QUEUE_DIR / "T2-001.json").write_text(
        json.dumps(_unit("T2-001", "Taken")), encoding="utf-8")
    draft = task_queue.draft_path("laws", "Alpha")
    draft.parent.mkdir(parents=True, exist_ok=True)
    draft.write_text(json.dumps([
        _unit("T2-001", "Own"),
        _unit("T2-002", "User", ["T2-001"], pin=("Own", "T2-001")),
        _unit("T2-003", "Neighbor", pin=("Taken", "T2-001")),
    ]), encoding="utf-8")
    problems, renames = task_queue.claim_draft("laws", "Alpha")
    units = {t["export"]: t for t in json.loads(draft.read_text(encoding="utf-8"))
             if t["stage"] == 2}
    task_queue.clear_drafts("laws")
    new = renames.get("T2-001")
    pinned = lambda name: units[name]["ast_hints"]["dependencies"][0]["task_id"]
    engine_world.check(
        "LL4 a colliding draft id is renumbered and its own references follow, while a pin "
        "naming the board's unit keeps the board id",
        not problems and new and new != "T2-001" and units["Own"]["id"] == new
        and new in units["User"]["dependsOn"] and pinned("User") == new
        and pinned("Neighbor") == "T2-001", str((problems, renames, units))[:600])


def test_security_advice_speaks_and_never_refuses(engine_world, monkeypatch):
    def boom(staged, index):
        raise ValueError("spec unreadable")

    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        monkeypatch.setattr(task_queue, "_security_claim_errors",
                            lambda s, i: ["duty X unclaimed"])
        task_queue._security_advice([], {})
        monkeypatch.setattr(task_queue, "_security_claim_errors", boom)
        task_queue._security_advice([], {})
    out = printed.getvalue()
    engine_world.check("LL5 security findings, and a check that cannot run, print as advice",
                       "[advice] duty X unclaimed" in out and "spec unreadable" in out, out)


def test_claim_tables_are_derived_from_the_units_claim(engine_world, monkeypatch):
    import plan_laws._security_laws as laws

    monkeypatch.setattr(laws, "_security_spec", lambda slug: {
        "authorization_matrix": [{"id": "AZ-01"}],
        "duties": [{"spec_ref": "AZ-01", "capability": "proof", "covers": ["SI-03"]}]})
    code = {"id": "T2-001", "stage": 2, "project": "p", "intent": "proof for SI-03; SI-09 cited",
            "ast_hints": {}}
    test = {"id": "T1-001", "stage": 1, "project": "p", "intent": "",
            "ast_hints": {"test_rows": [{"ref": "SI-03", "case": "cross-owner"}]}}
    laws._type_security_claims([code, test])
    engine_world.check(
        "LL6 a claim spelled in prose reaches the typed table, a ref without its capability "
        "does not, and a cross-owner row off the matrix is dropped",
        code["ast_hints"] == {"security": [{"ref": "SI-03", "capability": "proof"}]}
        and test["ast_hints"] == {}, str((code, test)))


def test_a_reference_typed_inside_ast_hints_is_moved_beside_it(engine_world):
    unit = {"n": 1, "project": "p", "test": {"path": "t", "export": "T", "intent": "x"},
            "code": {"path": "c", "export": "C", "intent": "x",
                     "ast_hints": {"package": "p", "uses_config": ["a.b"]}}}
    batch, errors = task_queue.expand_unit_draft([unit])
    engine_world.check(
        "LL7 a misplaced reference costs no repair: it rides to the code side and neither "
        "table keeps it",
        not errors and batch[1]["uses_config"] == ["a.b"]
        and all("uses_config" not in r["ast_hints"] for r in batch[:2]), str((errors, batch)))


def test_owned_authorization_row_needs_a_typed_cross_owner_row(engine_world, tmp_path,
                                                              monkeypatch):
    import plan_laws._security_laws as laws

    _board(tmp_path, monkeypatch)
    rows = [{"id": "AZ-01", "ownership_rule": "owner"},
            {"id": "AZ-02", "ownership_rule": "public"}]
    monkeypatch.setattr(laws, "_security_spec",
                        lambda slug: {"authorization_matrix": rows, "duties": []})

    def emit(test_rows):
        tester = dict(_unit("T1-001", "GuardTest"), stage=1,
                      targetAgent=settings.STAGE_AGENTS[1], kind=settings.STAGE_KINDS[1][0],
                      path="src/test/java/m/GuardTest.java")
        tester["ast_hints"]["test_rows"] = test_rows
        draft = tmp_path / "batch.json"
        draft.write_text(json.dumps([tester, _unit("T2-001", "Guard", ["T1-001"])]),
                         encoding="utf-8")
        return task_queue.emit_tasks([str(draft)])

    refused = emit([]) or ""
    nothing_queued = not list(settings.QUEUE_DIR.glob("*.json"))
    accepted = emit([{"ref": "AZ-01", "case": "cross-owner"}])
    engine_world.check(
        "LL7 an owned authorization row without a typed cross-owner test row refuses the "
        "whole batch; an unowned row asks nothing",
        "AZ-01" in refused and "AZ-02" not in refused and nothing_queued and accepted is None,
        str((refused, accepted))[:600])


def test_replan_and_retask_archive_scopes(engine_world, tmp_path, monkeypatch):
    _board(tmp_path, monkeypatch)
    strategy = settings.COMPLETE_DIR / "execution-strategy-laws.json"

    def seed():
        strategy.write_text("{}", encoding="utf-8")
        for folder, tid, stage in ((settings.QUEUE_DIR, "T0-001", 0),
                                   (settings.QUEUE_DIR, "T2-001", 2),
                                   (settings.COMPLETE_DIR, "T1-001", 1)):
            (folder / f"{tid}.json").write_text(
                json.dumps({"id": tid, "stage": stage, "project": "laws"}), encoding="utf-8")
        task_queue.clear_drafts("laws")
        draft = task_queue.draft_path("laws", "Alpha")
        draft.parent.mkdir(parents=True, exist_ok=True)
        draft.write_text("[]", encoding="utf-8")
        return draft

    draft = seed()
    narrow = task_queue.retask_domain("laws")
    narrow_kept = strategy.is_file() and draft.is_file()
    draft = seed()
    wide = task_queue.replan_domain("laws")
    engine_world.check(
        "LL6 retask archives stages 1-3 only and keeps strategy and drafts; replan also "
        "archives the strategy and drops drafts; stage-0 stays in both",
        narrow["tasks"] == wide["tasks"] == ["T1-001", "T2-001"] and narrow_kept
        and not narrow["strategy"] and wide["strategy"] and not strategy.is_file()
        and not draft.is_file() and (settings.QUEUE_DIR / "T0-001.json").is_file(),
        str((narrow, wide)))
