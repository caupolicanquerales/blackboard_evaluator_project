"""test_plan_gates/test_pg_dg_digest.py: sections test_dg_duty_digest (source order = the chain; the folder is the module)."""
from ._shared import (
    FULL_FLOOR,
    Path,
    SEC_FILE,
    SEC_REPO,
    SEC_SLUG,
    ddd,
    draft,
    json,
    prompts,
    sec_spec,
    settings,
    task,
    task_queue,
    tasks_mod,
    test_gate,
)


def test_dg_duty_digest(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- DG. the phase-2 duty digest (2026-11-20): the engine must join duties to their rule
    #     rows BEFORE the architect session, so one read replaces three specs + three tables.
    #     Uses the SEC fixture plus a throwaway strategy (deleted after): the join is what the
    #     architect pays turns for, and a digest that misses a join is a silent recall invitation.
    sec_spec()
    _dg_strategy = settings.COMPLETE_DIR / f"execution-strategy-{SEC_SLUG}.json"
    _sec_data = json.loads(SEC_FILE.read_text())
    _dg_ctx = sorted({str(inv.get("owner_context") or "").strip() for inv in _sec_data.get("invariants", [])
                      if str(inv.get("owner_context") or "").strip()} | {"Intake"})
    _dg_strategy.write_text(json.dumps({
        "schema_version": "1.0", "report_type": "execution-strategy", "slug": SEC_SLUG,
        "bounded_contexts": _dg_ctx,
        "surfaces": [{"name": r["surface"], "kind": "http", "context": _dg_ctx[0],
                      "operations": ["post"], "traced_from": "sec", "method": "POST", "path": "/x"}
                     for r in _sec_data["authorization_matrix"] if r.get("surface")],
        "contexts_without_inbound": [], "modules": [], "layers": [], "build_order": [],
        "risks": [], "module_layout": {"base_package": "com.example.sec", "packages": [],
                                       "integration": []},
        "persistence": {"drivers": [], "data_model": [], "queries": [], "migration_plan": [],
                        "backup_recovery": "", "open_questions": []},
        "observability": {"contexts": _dg_ctx, "correlation_key": "trace",
                          "step_logs": {_dg_ctx[0]: ["sample.received"],
                                        _dg_ctx[-1]: ["window.emitted"]},
                          "audit_trail": {}, "metrics": [],
                          "export": {"schema": "jsonl", "sink": "logs/app.ndjson"}},
    }, ), encoding="utf-8")
    try:
        _dg_path, _dg_problems = ddd.write_phase2_digest(SEC_SLUG)
        _dg = json.loads(_dg_path.read_text(encoding="utf-8")) if _dg_path and _dg_path.is_file() else {}
        check("DG1 the digest carries duty->rule joins (test_duty arrives attached), expanded "
              "covers ids, and ONLY the mapping rows the duties claim - written to the scratch "
              "channel so the "
              "tasks phase reads one file where it read six (the context-blow-up root fix)",
              _dg_problems == [] and _dg.get("duties") and _dg.get("rules")
              and all(d["spec_ref"] in _dg["rules"] for d in _dg["duties"])
              and all(cid in _dg["rules"] for d in _dg["duties"] for cid in d["covers"])
              and any("test_duty" in (r.get("entry") or {}) for r in _dg["rules"].values())
              and _dg.get("mechanisms", {}).get("security", {}).get("rows")
              and _dg_path.parent == Path(settings.TMP_BASE)
              and _dg_path.name.startswith("phase2-digest-")
              and _dg["specs"]["security"] == "present",
              str(_dg_problems)[:200])
        _dg2path, _dg2problems = ddd.write_phase2_digest("no-such-domain")
        check("DG2 a domain without a strategy reports a problem instead of a half digest - the "
              "pipeline stops on it before billing an architect session that would hunt files",
              _dg2problems and "no readable execution strategy" in " ".join(_dg2problems))

        # DG3-DG5: the 2026-11-20 split made the digest PER-CONTEXT and made the MECHANISM
        # TRAVEL with the duty - the planner copies a row, it does not read a table.
        _dg_duties = _dg.get("duties") or []
        check("DG3 every duty arrives pre-joined to its matched mapping-table row (the cells "
              "the intent copies - identifier + config key), the honest None marks exactly the "
              "duties listed as unmapped, and the table's Build-coordinates ride the digest - "
              "so a lawful plan never opens a mapping table (item 3: the digest IS the "
              "pre-filtered skill read)",
              _dg_duties
              and all("table_row" in d for d in _dg_duties)
              and any((d.get("table_row") or {}).get("cells") for d in _dg_duties)
              and all(bool((d.get("table_row") or {}).get("cells"))
                      == (f"{d['spec_ref']}:{str(d.get('capability', '')).lower()}/"
                          f"{str(d.get('unit_kind', '')).lower()}"
                          not in (_dg.get("mechanisms", {}).get("security", {})
                                  .get("unmapped_duties") or []))
                      for d in _dg_duties if d["spec"] == "security")
              and _dg.get("build_coordinates", {}).get("security", {}).get("rows")
              and "starter-security" in json.dumps(_dg.get("build_coordinates")))
        _dg_first = _dg.get("draft_order")[0]
        ddd.phase2_slice_path(SEC_SLUG, "ghost-context").write_text("{}", encoding="utf-8")
        ddd.strategy_slice_path(SEC_SLUG, "ghost-context").write_text("{}", encoding="utf-8")
        _sl_path, _sl_problems = ddd.write_phase2_digest_slice(SEC_SLUG, _dg_first)
        _sl = json.loads(_sl_path.read_text(encoding="utf-8")) if _sl_path else {}
        _sl_other = ddd.write_phase2_digest_slice(SEC_SLUG, _dg.get("draft_order")[-1])[0]
        _sl_other_d = json.loads(_sl_other.read_text(encoding="utf-8")) if _sl_other else {}
        check("DG4 the per-context digest slice is PURE ACTIONABLE RECORDS (2026-11-20 audit "
              "round 2: the slice carried a 5.2KB rules map duplicating what the duties already "
              "joined, plus observability/data_model bytes that belong to the strategy slice): "
              "every duty arrives with its join keys ON the duty (surface/test_duty/measurement "
              "merged off the rule row), duty keys stay inside the declared set, table_rows are "
              "cells-only, mechanisms carry no rows array, and the slice holds NO rules, "
              "surfaces, data_model or observability keys - those ride the strategy slice or the "
              "full digest (the repair pass's input); attribution and the first-slice home still "
              "hold, and BOTH slice prefixes prune superseded context names",
              _sl_problems == [] and _sl.get("context") == _dg_first
              and len(_sl["duties"]) == len([d for d in _dg_duties
                                             if ddd._duty_context(d, _dg["rules"],
                                                                  _dg["surfaces"]) == _dg_first])
              and _dg_duties
              and len(json.loads(
                  ddd.write_phase2_digest_slice(SEC_SLUG, ddd.ROOT_CONTEXT)[0]
                  .read_text(encoding="utf-8"))["duties"]) == len([d for d in _dg_duties
                                                                   if ddd._duty_context(
                                                                       d, _dg["rules"],
                                                                       _dg["surfaces"]) is None])
              and all(ddd._duty_context(d, _dg["rules"], _dg["surfaces"]) is None
                      for d in json.loads(
                          ddd.write_phase2_digest_slice(SEC_SLUG, ddd.ROOT_CONTEXT)[0]
                          .read_text(encoding="utf-8"))["duties"])
              and all(set(d.keys()) <= set(ddd.SLICE_DUTY_KEYS) for d in _sl["duties"])
              and all(("surface" in d and "test_duty" in d) for d in _sl["duties"]
                      if d.get("spec") == "security"
                      and str(d.get("spec_ref", "")).startswith("AZ"))
              and all(not (d.get("table_row") or {}).get("header") for d in _sl["duties"])
              and all("rows" not in m for m in _sl.get("mechanisms", {}).values())
              and not any(k in _sl for k in ("rules", "surfaces", "data_model", "observability"))
              # the ROOT slice is the DOCUMENTED exemption: it owns the whole-domain keys
              and all(k in json.loads(ddd.write_phase2_digest_slice(
                  SEC_SLUG, ddd.ROOT_CONTEXT)[0].read_text(encoding="utf-8"))
                  for k in ("rules", "surfaces"))
              and not ddd.phase2_slice_path(SEC_SLUG, "ghost-context").exists()
              and not ddd.strategy_slice_path(SEC_SLUG, "ghost-context").exists()
              and (_dg.get("draft_order")[-1] == _dg_first
                   or _sl_other_d.get("duties") == []
                   or all(ddd._duty_context(d, _dg["rules"], _dg["surfaces"]) in
                          (None, _dg.get("draft_order")[-1]) for d in _sl_other_d["duties"])))
        _ss = json.loads(ddd.strategy_slice_path(SEC_SLUG, _dg_first).read_text(encoding="utf-8"))
        check("DG6 the strategy slice is what lets the session STOP reading the full plan: it "
              "carries exactly this context's surfaces, an observability block whose step_logs "
              "are keyed to this context alone, and persistence only when the domain owns a "
              "store (this fixture declares none - the slice says null instead of shipping "
              "Flyway lines the streaming context never plans against); the operator-facing "
              "phase-1 output (risks, build_order) is not planning input and stays out "
              "(2026-11-20 audit: the full 8.6KB strategy, other contexts included, rode every "
              "per-context session's every turn)",
              all(str(s.get("context", "")).strip() == _dg_first for s in _ss.get("surfaces") or [])
              and list((_ss.get("observability") or {}).get("step_logs") or {}) == [_dg_first]
              and _ss.get("persistence") is None
              and "risks" not in _ss and "build_order" not in _ss
              and _ss.get("slug") == SEC_SLUG and _ss.get("context") == _dg_first
              and set(_ss.keys()) <= {"slug", "context", "project_root", "tech_stack", "layers",
                                      "module_layout", "surfaces", "contexts_without_inbound",
                                      "persistence", "observability",
                                      "composition_root_surfaces", "rules"}
              # 2026-11-24: the root tables ride WHOLE on purpose - an entry-wide admission unit
              # decides every route of the composition root (the gateway chain's "rest denied"
              # sealed a stream route the filtered view had dropped), and the strategy's rule
              # values are the planner's only copy of the description's literals.
              and len(_ss.get("composition_root_surfaces") or []) == len(_dg.get("surfaces") or [])
              and {str(s.get("context", "")).strip()
                   for s in _ss.get("composition_root_surfaces") or []} ==
                  {str(s.get("context", "")).strip() for s in _dg.get("surfaces") or []}
              and isinstance(_ss.get("rules"), list))
        _order = _dg.get("draft_order") or []
        check("DG5 the draft order is a permutation of the bounded contexts (provider edges from "
              "the context map decide the sequence; no context dropped, none invented) - the "
              "symbol table of the drafted prefixes is therefore the ONLY pin source a session "
              "can ever legitimately need for backward references",
              sorted(_order) == sorted(_dg.get("bounded_contexts") or [])
              and ddd.context_draft_order("no-such-domain") == [])

        # BC. the build_coordinates edge (2026-11-24 operator review): the key the planner brief
        # promises must be UNCONDITIONAL (a key that sometimes exists is a field every session
        # pays to hunt and disprove), EMPTY lawful on stacks that ship no external manifest, and
        # never filled with another stack's coordinates by the table resolution.
        def _bc_fixture(slug, tech_stack):
            (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").write_text(json.dumps({
                "schema_version": "1.0", "report_type": "execution-strategy", "slug": slug,
                "bounded_contexts": ["Ctx"],
                "surfaces": [{"name": "S1", "kind": "http", "context": "Ctx",
                              "operations": ["post"], "traced_from": "x", "method": "POST", "path": "/x"}],
                "contexts_without_inbound": [], "modules": [], "layers": [], "build_order": [],
                "risks": [], "rules": [], "tech_stack": tech_stack,
                "module_layout": {"base_package": "p", "packages": [], "integration": []},
                "persistence": {}, "observability": {"contexts": ["Ctx"], "correlation_key": "t",
                    "step_logs": {"Ctx": ["a.received"]}, "audit_trail": {}, "metrics": [],
                    "export": {"schema": "jsonl", "sink": "l.ndjson"}}}), encoding="utf-8")
            (settings.COMPLETE_DIR / f"security-spec-{slug}.json").write_text(json.dumps({
                "schema_version": "1.0", "report_type": "security-spec", "slug": slug,
                "metadata": {}, "assumptions": [], "trust_boundaries": [],
                "principals": [{"id": "P-01", "name": "dev", "kind": "device", "source": "actors",
                                "authentication": "required", "credential_capability": "proof",
                                "identity_claims": []}],
                "data_classification": [],
                "authorization_matrix": [{"id": "AZ-01", "surface": "S1", "operation": "POST",
                    "principal_ids": ["P-01"], "roles": [], "scopes": [], "ownership_rule": "public",
                    "client_supplied_ids": [], "decision_point": {"layer": "application",
                    "component": "C"}, "default": "deny", "effect_on_deny": "unauthenticated",
                    "fields_read": [], "fields_written": [], "audit_event": "x",
                    "test_duty": "permitted, denied, cross-owner"}],
                "invariants": [], "secrets": {"inventory": [], "handling_rules": []},
                "error_policy": {"allowed_fields": ["code"], "never_expose": [],
                                 "security_audit_events": []},
                "duties": [{"spec_ref": "AZ-01", "obligation": "prove the device", "capability": "proof",
                            "unit_kind": "credential-handling", "owner_context": "Ctx"}],
                "risks": [], "open_questions": []}), encoding="utf-8")
        _bc_files = []
        try:
            _bc_results = {}
            for _bc_slug, _bc_ts in (("bcjava", {"language": "Java 21",
                                                "framework": "Spring Boot 3 WebFlux"}),
                                     ("bcpy", {"language": "Python 3.12", "framework": "FastAPI 0.115"}),
                                     ("bclegacy", {})):
                _bc_files += [settings.COMPLETE_DIR / f"execution-strategy-{_bc_slug}.json",
                              settings.COMPLETE_DIR / f"security-spec-{_bc_slug}.json"]
                _bc_fixture(_bc_slug, _bc_ts)
                _dp, _dprob = ddd.write_phase2_digest(_bc_slug)
                _full = json.loads(_dp.read_text(encoding="utf-8"))
                _sp, _sprob = ddd.write_phase2_digest_slice(_bc_slug, "Ctx")
                _slice = json.loads(_sp.read_text(encoding="utf-8"))
                _bc_results[_bc_slug] = (_dprob, _sprob, _full, _slice)
            _bj_p, _bj_sp, _bfull, _bslice = _bc_results["bcjava"]
            _py_p, _py_sp, _pfull, _pslice = _bc_results["bcpy"]
            _lg_p, _lg_sp, _lfull, _lslice = _bc_results["bclegacy"]
            check("BC1 build_coordinates is UNCONDITIONAL on both the whole digest and every "
                  "per-context slice (2026-11-24: the brief promises the key; a digest that "
                  "omitted it on a stack with no mapping table would send the planner hunting a "
                  "field it cannot prove absent) - Java keeps its table's coordinates, the "
                  "Python-shaped plan gets the key PRESENT AS EMPTY plus table:null plus every "
                  "duty under unmapped_duties (never Spring rows copied into a non-Java plan), "
                  "and a strategy with no tech_stack keeps the historical default map",
                  _bj_p == [] and _py_p == [] and _lg_p == [] and _bj_sp == [] and _py_sp == []
                  and "build_coordinates" in _bfull and _bfull["build_coordinates"].get("security", {})
                  and "build_coordinates" in _bslice and _bslice["build_coordinates"].get("security")
                  and "build_coordinates" in _pfull and _pfull["build_coordinates"] == {}
                  and "build_coordinates" in _pslice and _pslice["build_coordinates"] == {}
                  and _pfull["mechanisms"]["security"]["table"] is None
                  and _pslice["mechanisms"]["security"]["unmapped_duties"]
                  and "spring" not in json.dumps(_pslice).lower()
                  and "build_coordinates" in _lslice and _lslice["build_coordinates"].get("security"))

        finally:
            for _bcf in _bc_files:
                _bcf.unlink(missing_ok=True)
            for _slug in ("bcjava", "bcpy", "bclegacy"):
                for _pat in (f"phase2-digest-{_slug}.json", f"phase2-slice-{_slug}-*.json",
                             f"strategy-slice-{_slug}-*.json"):
                    for _f in ddd.tmp_base().glob(_pat):
                        _f.unlink(missing_ok=True)


        # EXP/CTX/TOOL. the 2026-11-24 planner performance pass: compact-unit expansion is
        # deterministic, the session context arrives pre-concatenated, and the profile grants
        # no search tools the brief already forbids.
        _ex_units = [
            {"n": 5, "project": "expp", "layer": "domain", "feature": None,
             "dependsOn": {"test": ["T0-001"], "code": ["T2-002"]},
             "test": {"path": "src/test/java/d/CTest.java", "export": "CTest", "intent": "i1"},
             "code": {"path": "src/main/java/d/C.java", "export": "C", "intent": "i2",
                      "ast_hints": {"package": "com.d", "implements": [], "dependencies": [],
                                    "methods": [{"signature": "go()", "returns": "void"}],
                                    "meters": [], "routes": [], "config": []},
                      "observability": {"step_logs": ["c.tick"]}}},
            {"n": 7, "project": "expp", "layer": "application", "feature": None,
             "test": {"path": "src/test/java/d/UTest.java", "export": "UTest", "intent": "u1"},
             "code": {"path": "src/main/java/d/U.java", "export": "U", "intent": "u2"}}]
        _ex_tasks, _ex_errs = task_queue.expand_unit_draft(_ex_units)
        _ex_by = {str(t.get("id")): t for t in _ex_tasks}
        check("EXP1 the compact UNIT form expands DETERMINISTICALLY (2026-11-24 performance pass):"
              " 2 units -> 6 canonical records; stage/agent/kind derived (tester/test, coder/code,"
              " evaluator/refactor); the ONE ast_hints lands byte-identical on T1 and T2 (z4 by"
              " construction); T2 dependsOn prepends its own T1 before the listed producers; T3"
              " shares the code path with a generated default intent when none is given; the unit's"
              " observability rides the STAGE-2 record; canonical records pass through untouched and"
              " malformed units are refused with ERR pointers, not crashes",
              _ex_errs == [] and len(_ex_tasks) == 6
              and _ex_by["T1-005"]["targetAgent"] == "agent-tester"
              and _ex_by["T2-005"]["targetAgent"] == "agent-coder"
              and _ex_by["T3-005"]["targetAgent"] == "agent-evaluator"
              and _ex_by["T3-005"]["kind"] == "refactor" and _ex_by["T3-005"]["path"] == "src/main/java/d/C.java"
              and _ex_by["T1-005"]["ast_hints"] == _ex_by["T2-005"]["ast_hints"]
              and _ex_by["T2-005"]["dependsOn"] == ["T1-005", "T0-001", "T2-002"]
              and _ex_by["T1-005"]["dependsOn"] == ["T0-001"]
              and _ex_by["T3-007"]["intent"] and "no behavior" in _ex_by["T3-007"]["intent"]
              and _ex_by["T2-005"]["observability"] == {"step_logs": ["c.tick"]}
              and "ast_hints" not in _ex_by["T1-007"]
              and task_queue.expand_unit_draft([{"stage": 1, "id": "T1-001"}])[0][0].get("id") == "T1-001"
              and bool(task_queue.expand_unit_draft([{"n": "x"}])[1]))
        def _ex_unit(deps):
            return {"n": 9, "project": "expp", "layer": "domain", "feature": None,
                    "dependsOn": deps,
                    "test": {"path": "t/XT.java", "export": "XT", "intent": "i"},
                    "code": {"path": "s/X.java", "export": "X", "intent": "j",
                             "ast_hints": {"package": "a", "implements": [], "dependencies": [],
                                            "methods": [], "meters": [], "routes": [],
                                            "config": []}}}
        _ex_manifest = tq1, tq2 = task_queue.expand_unit_draft(
            [_ex_unit({"test": ["T1-001"], "code": ["T0-006", "T2-002"]})])[0][:2]
        _ex_flat = task_queue.expand_unit_draft([_ex_unit(["T0-001", "T0-006"])])[0][:2]
        _ex_testonly = task_queue.expand_unit_draft(
            [_ex_unit({"test": ["T0-001", "T1-001"], "code": ["T2-002"]})])[0][:2]
        check("EXP2 stage-0 bootstrap ids are UNIT facts, not side facts (2026-11-24 edge case):"
              " a build-manifest or scaffold id listed only under code propagates to the TEST"
              " record too (the tester's first red compiles against the same classpath - the"
              " manifest-precedes-compile law survives compact dependsOn), a test-only T0 id"
              " propagates to code, a FLAT dependsOn list is honored unit-wide rather than"
              " dropped, and side-specific T1-/T2- pins never migrate across sides",
              tq1["dependsOn"] == ["T0-006", "T1-001"]
              and "T0-006" in tq2["dependsOn"] and tq2["dependsOn"][0] == "T1-009"
              and "T1-001" not in tq2["dependsOn"] and "T2-002" not in tq1["dependsOn"]
              and _ex_flat[0]["dependsOn"] == ["T0-001", "T0-006"]
              and _ex_flat[1]["dependsOn"] == ["T1-009", "T0-001", "T0-006"]
              and _ex_testonly[0]["dependsOn"] == ["T0-001", "T1-001"]
              and "T0-001" in _ex_testonly[1]["dependsOn"]
              and "T2-002" not in _ex_testonly[0]["dependsOn"])
        _ctx_dir = settings.COMPLETE_DIR
        _ctx_strategy = _ctx_dir / "execution-strategy-expc.json"
        _ctx_strategy.write_text(json.dumps({"slug": "expc", "tech_stack": {}}), encoding="utf-8")
        _ctx_ss = ddd.tmp_base() / "strategy-slice-expc-Ctx.json"
        _ctx_ds = ddd.tmp_base() / "phase2-slice-expc-Ctx.json"
        _ctx_ss.write_text('{"surfaces": []}', encoding="utf-8")
        _ctx_ds.write_text('{"duties": []}', encoding="utf-8")
        _ctx_msg = prompts.build_planner_prompt(
            "/root", "r.py", "expc", "Ctx", str(ddd.tmp_base() / "tasks" / "expc-Ctx.json"),
            str(_ctx_ds), None, {1: "T1-900"}, [],
            str(ddd.tmp_base() / "tasks" / "expc-Ctx.gaps.json"), strategy_slice_path=_ctx_ss)
        _ctx_file = ddd.tmp_base() / "planner-context-expc-ctx.md"
        _ctx_text = _ctx_file.read_text(encoding="utf-8") if _ctx_file.is_file() else ""
        check("CTX1 the engine pre-concatenates the session input: build_planner_prompt writes"
              " ONE planner-context file carrying the marked STRATEGY SLICE, DIGEST SLICE, SYMBOL"
              " TABLE and CONTRACT QUICKREF sections (the 4-6 sequential reads collapse into one"
              " round-trip), and the brief routes the session to that file while still printing"
              " the provenance paths",
              _ctx_file.is_file()
              and "SECTION: STRATEGY SLICE" in _ctx_text and "SECTION: DIGEST SLICE" in _ctx_text
              and "SECTION: SYMBOL TABLE" in _ctx_text and "SECTION: CONTRACT QUICKREF" in _ctx_text
              and "surfaces" in _ctx_text and "duties" in _ctx_text
              and str(_ctx_file) in _ctx_msg)
        _ctx_file.unlink(missing_ok=True)
        _ctx_ss.unlink(missing_ok=True); _ctx_ds.unlink(missing_ok=True)
        _ctx_strategy.unlink(missing_ok=True)
        # --- SP. the per-context PLANNING lifecycle (claim / lint / symbols / batch emit).
        _SP_SLUG = "splx"
        task_queue.clear_drafts(_SP_SLUG)
        _sp_alpha = task_queue.draft_path(_SP_SLUG, "Alpha")
        _sp_beta = task_queue.draft_path(_SP_SLUG, "Beta")
        _sp_alpha.parent.mkdir(parents=True, exist_ok=True)

        def _sp_task(tid, stage, export, deps=(), pins=()):
            return {"id": tid, "targetAgent": settings.STAGE_AGENTS[stage], "stage": stage,
                    "dependsOn": list(deps), "path": f"src/main/java/m/{export}.java",
                    "kind": settings.STAGE_KINDS[stage][0], "layer": "domain", "feature": None,
                    "export": export, "project": _SP_SLUG,
                    "intent": f"{export} owns its state and answers through the tabled methods.",
                    "ast_hints": {"package": "com.m.splx", "implements": [],
                                  "dependencies": [{"type": t, "task_id": p} for t, p in pins],
                                  "methods": [{"signature": "go()", "returns": "void"}],
                                  "meters": [], "routes": [], "config": []}}

        _sp_a1 = task_queue.next_task_id(2)  # stage 2 units: stage-correct ids from the start
        _sp_a2 = f"T2-{int(_sp_a1.split('-')[1]) + 1:03d}"
        _sp_alpha.write_text(json.dumps([
            _sp_task(_sp_a1, 2, "AlphaOne"),
            _sp_task(_sp_a2, 2, "AlphaTwo", deps=[_sp_a1])]), encoding="utf-8")
        _sp_p1, _sp_ren1 = task_queue.claim_draft(_SP_SLUG, "Alpha")
        # Beta is numbered AS IF IT WERE THE FIRST CONTEXT - the miscount the split makes
        # possible, and the arithmetic Python owns: claim renumbers Beta, never Alpha.
        _sp_beta.write_text(json.dumps([
            _sp_task(_sp_a1, 2, "BetaOne"),
            _sp_task(_sp_a2, 2, "BetaTwo", deps=[_sp_a1], pins=[("AlphaOne", _sp_a1)])]),
            encoding="utf-8")
        _sp_p2, _sp_ren2 = task_queue.claim_draft(_SP_SLUG, "Beta")
        _sp_beta_after = json.loads(_sp_beta.read_text(encoding="utf-8"))
        check("SP1 claim_draft joins a draft's ids to the board's number space IN PYTHON: a "
              "colliding id is renumbered and the file's own dependsOn and pin references "
              "follow, the earlier context keeps its ids, Beta's VALID backward pin to Alpha "
              "is NOT rewritten (it was never a collision), and no repair session is ever "
              "billed for arithmetic the machine can do",
              _sp_p1 == [] and _sp_ren1 == {}
              and set(_sp_ren2) == {_sp_a1, _sp_a2}
              and _sp_p2 == []
              and {t["id"] for t in _sp_beta_after} == set(_sp_ren2.values())
              and json.loads(_sp_alpha.read_text(encoding="utf-8"))[0]["id"] == _sp_a1
              and _sp_beta_after[1]["dependsOn"] == [_sp_ren2[_sp_a1]]
              and _sp_beta_after[1]["ast_hints"]["dependencies"][0]["task_id"] == _sp_a1)
        _sp_fwd = task_queue.draft_path(_SP_SLUG, "Gamma")
        _sp_g1 = task_queue.next_task_id(2)  # after the claims: a real 3-digit successor
        _sp_d1 = f"T2-{int(_sp_g1.split('-')[1]) + 1:03d}"
        _sp_fwd.write_text(json.dumps([
            _sp_task(_sp_g1, 2, "GammaOne", deps=["T9-999"])]), encoding="utf-8")
        _sp_lint = task_queue.lint_draft(_sp_fwd)
        _sp_ok = task_queue.draft_path(_SP_SLUG, "Delta")
        _sp_ok.write_text(json.dumps([_sp_task(_sp_d1, 2, "DeltaOne")]), encoding="utf-8")
        _sp_lint_ok = task_queue.lint_draft(_sp_ok)
        check("SP2 --lint is the deterministic single-file gate: a dangling reference (an id no "
              "drafted context or file holds - here one not even numbered right) is refused "
              "with an ERR pointer naming the unit and field, a clean file gets LINT-CLEAN "
              "with the batch laws explicitly DEFERRED (the claims a later context owns are not "
              "this file's verdict), and the refusal teaches the split's law - pin the symbol "
              "table or the queue, never a guessed or forward id",
          _sp_lint.startswith("ERR [")
          and any(line.startswith("ERR [") and "dependsOn" in line
                  for line in _sp_lint.splitlines())
          and ("not yet drafted" in _sp_lint.lower() or "cannot be pinned" in _sp_lint.lower())
          and _sp_lint_ok.startswith("LINT-CLEAN") and "DEFERRED" in _sp_lint_ok)
        _sp_batch_reason = task_queue.emit_draft_batch(_SP_SLUG, ["Alpha", "Beta"])
        check("SP3 the ENGINE-side batch emit still validates the plan as ONE unit across the "
              "per-context files (Beta's renumbered unit resolves its cross-file pin against "
              "Alpha in the same batch), and any refusal it prints is a batch of `ERR "
              "[pointer]` lines with the edit-not-rewrite remedy - the batch law F1 bought "
              "survives the split with zero sessions spent on it",
          (_sp_batch_reason is None
           or ("references no task" not in str(_sp_batch_reason)
               and all(line.startswith("ERR [") or line.startswith("Fix EVERY") or ":" not in line
                       for line in str(_sp_batch_reason).splitlines() if line.strip()))))
        _sp_symbols_path = task_queue.draft_dir() / "splx-symbols.json"
        _, _sp_sym_problems = task_queue.draft_symbol_table(
            _SP_SLUG, ["Alpha", "Beta"], _sp_symbols_path)
        _sp_syms = json.loads(_sp_symbols_path.read_text(encoding="utf-8"))
        check("SP4 the symbol table gives the NEXT context exactly its lawful pin vocabulary: "
              "every exported unit of the drafted contexts by id, signature and shared-literal "
              "tables, plus the next-free numbers - the brief's third input, built in Python so "
              "no session pays to re-read the drafts it joins against",
              _sp_sym_problems == []
              and _sp_syms["drafted_contexts"] == ["Alpha", "Beta"]
              and {u["export"] for u in _sp_syms["units"]} >= {"AlphaOne", "BetaTwo"}
              and all(v.startswith(f"{k}-") for k, v in _sp_syms["next_free"].items())
              and len(_sp_syms["units"]) == 4)

        # SP5/SP6: the stage-0 family law for the split (2026-11-20 operator edge case).
        # Every context's session shares ONE build file; two contexts may each notice a
        # missing coordinate. The domain ships ONE scaffold and ONE build-manifest - the
        # linter and the batch emit refuse the twin naming the first, and the symbol table
        # carries the scheduled manifest with its VERBATIM intent so a later context never
        # re-schedules a coordinate it already carries.
        def _sp_manifest(mid):
            return {"id": mid, "targetAgent": "agent-container", "stage": 0, "dependsOn": [],
                    "path": "pom.xml", "kind": "bootstrap", "layer": "root", "feature": None,
                    "export": "build-manifest", "project": _SP_SLUG,
                    "intent": "Add spring-boot-starter-security and spring-security-test "
                              "test-scoped to the build file; the parent owns versions."}

        _sp_m1 = task_queue.next_task_id(0)
        _sp_eps = task_queue.draft_path(_SP_SLUG, "Epsilon")
        # SP10's law now governs this fixture too: with a manifest scheduled, the stage-2
        # unit MUST reach it transitively - the lawful shape the new gate demands
        _sp_eps.write_text(json.dumps([
            _sp_manifest(_sp_m1),
            _sp_task(task_queue.next_task_id(2), 2, "EpsilonOne", deps=[_sp_m1])]),
            encoding="utf-8")
        _sp_l_eps = task_queue.lint_draft(_sp_eps)
        _sp_m2 = f"T0-{int(_sp_m1.split('-')[1]) + 1:03d}"
        _sp_m3 = f"T0-{int(_sp_m1.split('-')[1]) + 2:03d}"
        _sp_zeta = task_queue.draft_path(_SP_SLUG, "Zeta")
        _sp_zeta.write_text(json.dumps([_sp_manifest(_sp_m2)]), encoding="utf-8")
        _sp_l_zeta = task_queue.lint_draft(_sp_zeta)
        _sp_twin = task_queue.draft_path(_SP_SLUG, "Twin")
        _sp_twin.write_text(json.dumps([_sp_manifest(_sp_m2), _sp_manifest(_sp_m3)]),
                            encoding="utf-8")
        _sp_l_twin = task_queue.lint_draft(_sp_twin)
        _sp_emit_eps = task_queue.emit_draft_batch(_SP_SLUG, ["Epsilon"])
        _sp_emit_twin = task_queue.emit_tasks([str(_sp_twin)])
        check("SP5 the ONE-stage-0-family law is machine-enforced at BOTH tiers: the first "
              "build-manifest drafts and emits clean, a second context's manifest is refused at "
              "lint naming the FIRST task, a twin inside one file is refused too, and the batch "
              "emit carries the same refusal (2026-11-20 edge: the split shares one build file "
              "across sessions - without this gate both manifests run and last-write-wins picks "
              "the delivered pom while the first duty silently vanishes)",
          _sp_l_eps.startswith("LINT-CLEAN")
          and _sp_l_zeta.startswith("ERR") and "second 'build-manifest'" in _sp_l_zeta
          and _sp_m1 in _sp_l_zeta
          and "second 'build-manifest'" in _sp_l_twin
          and _sp_emit_eps is None
          and _sp_emit_twin and "second 'build-manifest'" in _sp_emit_twin)
        _sp_syms2_path = task_queue.draft_dir() / "splx-symbols-2.json"
        _, _sp_sym2_problems = task_queue.draft_symbol_table(
            _SP_SLUG, ["Epsilon"], _sp_syms2_path)
        _sp_syms2 = json.loads(_sp_syms2_path.read_text(encoding="utf-8"))
        check("SP6 the symbol table answers the duplication before it happens: `build_manifest` "
              "carries the scheduled task's id and VERBATIM intent (the session's own coordinate "
              "check), stage-0 tasks stay OUT of the pin vocabulary (a scaffold/manifest is not "
              "a collaborator), and the brief teaches consult-first / report-dont-duplicate "
              "(AS4f pins the carriers; this pins the data)",
          _sp_sym2_problems == []
          and [m["id"] for m in _sp_syms2["build_manifest"]] == [_sp_m1]
          and "spring-boot-starter-security" in _sp_syms2["build_manifest"][0]["intent"]
          and {u["stage"] for u in _sp_syms2["units"]} == {2})

        # SP7 (PHASE 1.5, 2026-11-25 root restructure): the ONE stage-0 build manifest is
        # ENGINE data. plan_build_manifest reads the digest's build_coordinates rows (the
        # stack table's machine rows), filters conditional SCOPE cells against the PLANNED
        # capability set, and queues the single task before any session runs - the first-
        # drafter bootstrap, the missing_coordinates channel and the asymmetric first-
        # context load are all deleted. Conditional rows test the safe direction: a planned
        # capability schedules its row, an unplanned one does not, and the unconditional
        # plus test-scope rows always land (an under-included coordinate kills the first
        # red compile; an over-included one costs one inert dependency).
        _SP7_SLUG = "sply"
        task_queue.clear_drafts(_SP7_SLUG)

        def _sp7_digest_file(slug, rows, caps):
            ddd.phase2_digest_path(slug).write_text(json.dumps({
                "slug": slug,
                "duties": [{"spec": "security", "spec_ref": f"AZ-{i:02d}", "capability": c}
                           for i, c in enumerate(caps, 1)],
                "build_coordinates": {"security": {"table": "t.md", "rows": rows}},
            }), encoding="utf-8")

        _sp7_rows = [["org.example:starter-security", "compile"],
                     ["org.example:starter-bearer",
                      "compile, ONLY when `bearer-jwt-proof` is planned"],
                     ["org.example:starter-validation", "compile, with `boundary-validation`"],
                     ["org.example:test-lib", "**test**"]]
        (settings.QUEUE_DIR / f"T0-730-{_SP7_SLUG}.json").write_text(json.dumps(
            {"id": "T0-730", "targetAgent": settings.STAGE_AGENTS[0], "stage": 0,
             "dependsOn": [], "path": "pom.xml", "kind": settings.STAGE_KINDS[0][0],
             "layer": "root", "feature": None, "export": "project_scaffold",
             "project": _SP7_SLUG, "intent": "Generate the project root"}))
        _sp7_real = ddd.write_phase2_digest
        try:
            ddd.write_phase2_digest = lambda slug: (
                ddd.phase2_digest_path(slug), [])
            _sp7_digest_file(_SP7_SLUG, _sp7_rows,
                             ["device-credential-proof", "bearer-jwt-proof"])
            _sp7_id, _sp7_notes, _sp7_probs = ddd.plan_build_manifest(_SP7_SLUG)
            _sp7_rec = json.loads((settings.QUEUE_DIR
                                   / f"{_sp7_id}-{_SP7_SLUG}.json").read_text())
            _sp7_again_id, _sp7_again_notes, _ = ddd.plan_build_manifest(_SP7_SLUG)
            _sp7_bytes2 = (settings.QUEUE_DIR
                           / f"{_sp7_id}-{_SP7_SLUG}.json").read_text()
            _sp7_digest_file("splm", [], [])
            _sp7_none_id, _sp7_none_notes, _sp7_none_probs = ddd.plan_build_manifest("splm")
            _sp7_digest_file("spqz", [["org.example:starter-security", "compile"]],
                             ["device-credential-proof"])
            _sp7_scaffoldless_id, _, _sp7_scaffoldless_probs = ddd.plan_build_manifest("spqz")
            check("SP7 the ONE stage-0 build manifest is PHASE 1.5 ENGINE data: the "
                  "unconditional row and the test-scope row are always scheduled, a "
                  "conditional row lands exactly when its capability is planned and stays "
                  "out when it is not, the queued record is the stage-0 bootstrap shape at "
                  "the scaffold's own build-file path, a second call keeps the already-"
                  "queued record byte-exact and names it (resume idempotence), an empty "
                  "row set schedules NOTHING with a disclosed note, and rows with no "
                  "scaffold on the board STOP naming phase 1 - no session ever schedules "
                  "or patches the manifest again (2026-11-25: before this move 'whichever "
                  "context drafts first' owned it and siblings patched through gaps files)",
              _sp7_probs == [] and _sp7_id is not None
              and _sp7_rec["export"] == "build-manifest" and _sp7_rec["path"] == "pom.xml"
              and _sp7_rec["stage"] == 0
              and _sp7_rec["targetAgent"] == settings.STAGE_AGENTS[0]
              and "org.example:starter-security" in _sp7_rec["intent"]
              and "org.example:starter-bearer" in _sp7_rec["intent"]
              and "org.example:test-lib" in _sp7_rec["intent"]
              and "starter-validation" not in _sp7_rec["intent"]
              and _sp7_again_id == _sp7_id
              and any("already" in n for n in _sp7_again_notes)
              and _sp7_bytes2 == (settings.QUEUE_DIR
                                  / f"{_sp7_id}-{_SP7_SLUG}.json").read_text()
              and _sp7_none_id is None and _sp7_none_probs == []
              and any("NO manifest" in n for n in _sp7_none_notes)
              and _sp7_scaffoldless_id is None and _sp7_scaffoldless_probs
              and "phase 1" in _sp7_scaffoldless_probs[0],
              f"{_sp7_probs} {_sp7_none_notes} {_sp7_scaffoldless_probs} "
              + json.dumps(_sp7_rec)[:200])
        finally:
            ddd.write_phase2_digest = _sp7_real
        _sp7_legacy = task_queue.apply_coordinate_gaps(_SP7_SLUG, ["Ghost"])
        check("SP7b the deleted gap channel stays callable as an honest no-op: "
              "apply_coordinate_gaps returns ([], []) for any input, so a resume that "
              "still holds an old .gaps.json can neither ghost-patch nor ghost-refuse",
          _sp7_legacy == ([], []))

        # SP8 (2026-11-20 resume economics; RE-HOMED 2026-11-25 to CONTENT HASHES - R2;
        # FACT/LAW SPLIT 2026-11-26): freshness is a FACT contract - strategy + specs.
        # The contract SKILL.md is LAW prose and is deliberately NOT hashed: a prose edit
        # must never re-bill compliant drafts (live 2026-11-26: two SKILL.md edits rotated
        # every sidecar and re-drafted 8 billed sessions). Law moves ride the explicit
        # LAW_VERSION constant and only trigger FREE re-validation (draft_state ->
        # "unjudged" -> the claim gate), never a re-draft by construction.
        import os as _os
        _SP8b_SLUG = "splw"
        task_queue.clear_drafts(_SP8b_SLUG)
        _sp8_strategy = settings.COMPLETE_DIR / f"execution-strategy-{_SP8b_SLUG}.json"
        _sp8_strategy.write_text(json.dumps({"slug": _SP8b_SLUG}), encoding="utf-8")
        _sp8_draft = task_queue.draft_path(_SP8b_SLUG, "Alpha")
        _sp8_bytes = json.dumps([{"id": "T2-950", "project": _SP8b_SLUG}])
        _sp8_draft.write_text(_sp8_bytes, encoding="utf-8")
        task_queue.stamp_draft_meta(_SP8b_SLUG, "Alpha")
        _sp8_kept = task_queue.draft_state(_SP8b_SLUG, "Alpha") == "fresh"
        _sp8_strategy.write_text(json.dumps({"slug": _SP8b_SLUG, "rewritten": True}),
                                 encoding="utf-8")
        _sp8_stale = task_queue.draft_state(_SP8b_SLUG, "Alpha") == "fresh"
        _sp8_strategy.write_text(json.dumps({"slug": _SP8b_SLUG}), encoding="utf-8")
        _sp8_rehashed_back = task_queue.draft_state(_SP8b_SLUG, "Alpha") == "fresh"
        _sp8_draft.unlink()
        _sp8_missing = task_queue.draft_state(_SP8b_SLUG, "Alpha") != "absent"
        # the map/contract hierarchy (2026-11-26): NEITHER QUICKREF nor SKILL.md is a hashed
        # FACT - a wording or law-prose edit re-bills NOTHING; a LAW change that alters
        # verdicts is an explicit LAW_VERSION bump, and the state machine maps it to
        # "unjudged": free re-validation at the claim gate, escalation only on refusal.
        _sp8_dag = SEC_REPO / ".opencode/skills/architect-practices/task-decomposition-dag"
        _sp8_qr = _sp8_dag / "QUICKREF.md"
        _sp8_sk = _sp8_dag / "SKILL.md"
        _sp8_qr_orig, _sp8_sk_orig = _sp8_qr.read_bytes(), _sp8_sk.read_bytes()
        _sp8_draft.write_text(_sp8_bytes, encoding="utf-8")
        task_queue.stamp_draft_meta(_SP8b_SLUG, "Alpha")
        try:
            _sp8_qr.write_bytes(_sp8_qr_orig + b"\n")
            _sp8_map_edit = task_queue.draft_state(_SP8b_SLUG, "Alpha") == "fresh"
            _sp8_qr.write_bytes(_sp8_qr_orig)
            _sp8_sk.write_bytes(_sp8_sk_orig + b"\n")
            _sp8_contract_edit = task_queue.draft_state(_SP8b_SLUG, "Alpha") == "fresh"
            _sp8_sk.write_bytes(_sp8_sk_orig)
            import plan_drafts as _pdr
            _saved_law, _pdr.LAW_VERSION = _pdr.LAW_VERSION, _pdr.LAW_VERSION + ".probe"
            _sp8_law_move = task_queue.draft_state(_SP8b_SLUG, "Alpha")
            _pdr.LAW_VERSION = _saved_law
        finally:
            _sp8_qr.write_bytes(_sp8_qr_orig)
            _sp8_sk.write_bytes(_sp8_sk_orig)
        _sp8_restored = task_queue.draft_state(_SP8b_SLUG, "Alpha") == "fresh"
        check("SP8 draft_state is the resume gate on the FACT/LAW/VERDICT split: a claimed "
              "draft whose fact hashes match is kept, a rewritten strategy flips it and "
              "re-writing the old bytes back re-heals it (hashes, not clocks), NEITHER a "
              "QUICKREF nor a SKILL.md content edit re-bills anything (prose is not a fact - "
              "the coupling that burned 8 sessions on 2026-11-26 is refused by construction), "
              "a LAW_VERSION move re-VALIDATES for free ('unjudged', never a session), an "
              "absent draft is 'absent', and the loop clears ONLY stale/broken bytes while "
              "kept drafts are claimed without spawning a session",
          _sp8_kept and not _sp8_stale and _sp8_rehashed_back and not _sp8_missing
          and _sp8_map_edit and _sp8_contract_edit and _sp8_restored
          and _sp8_law_move == "unjudged",
          f"kept={_sp8_kept} stale={_sp8_stale} back={_sp8_rehashed_back} "
          f"map={_sp8_map_edit} contract={_sp8_contract_edit} law={_sp8_law_move} rest={_sp8_restored}")
        _sp8_strategy.unlink(missing_ok=True)

        # SP9 the symbol-table fold (2026-11-20 context audit: 46K of symbols for one
        # provider context = 57 entries carrying 23 tables three times each; the T1/T2 pair
        # is IDENTICAL by law (z4), so the pair's table rides ONCE on the stage-2 entry and
        # the twin becomes a pointer):
        _SP9_SLUG = "spfk"
        task_queue.clear_drafts(_SP9_SLUG)
        _sp9_hint = {"package": "com.m.f", "implements": [], "dependencies": [],
                     "methods": [{"signature": "go()", "returns": "void"}],
                     "meters": [{"name": "f.meter", "duty": "owns"}],
                     "routes": [{"method": "POST", "path": "/f", "duty": "serves"}],
                     "config": [{"path": "f.limit", "kind": "value"}]}
        _sp9_units = [
            {"id": "T1-960", "targetAgent": "agent-tester", "stage": 1, "dependsOn": [],
             "path": "src/test/java/m/GoTest.java", "kind": "test", "layer": "domain",
             "feature": None, "export": "GoTest", "project": _SP9_SLUG, "intent": "t",
             "ast_hints": _sp9_hint},
            {"id": "T2-960", "targetAgent": "agent-coder", "stage": 2, "dependsOn": ["T1-960"],
             "path": "src/main/java/m/Go.java", "kind": "code", "layer": "domain",
             "feature": None, "export": "Go", "project": _SP9_SLUG, "intent": "c",
             "ast_hints": _sp9_hint},
            {"id": "T3-960", "targetAgent": "agent-evaluator", "stage": 3,
             "dependsOn": ["T2-960"], "path": "src/main/java/m/Go.java", "kind": "refactor",
             "layer": "domain", "feature": None, "export": "Go", "project": _SP9_SLUG,
             "intent": "r", "ast_hints": _sp9_hint}]
        task_queue.draft_path(_SP9_SLUG, "Fold").write_text(json.dumps(_sp9_units),
                                                           encoding="utf-8")
        _sp9_sym = task_queue.draft_dir() / "spfk-symbols.json"
        _, _sp9_problems = task_queue.draft_symbol_table(_SP9_SLUG, ["Fold"], _sp9_sym)
        _sp9 = json.loads(_sp9_sym.read_text(encoding="utf-8"))
        _sp9_by_id = {u["id"]: u for u in _sp9["units"]}
        check("SP9 the symbol-table fold is lossless for pins and heavy-byte for tables: the "
              "stage-2 entry is the table's ONE home (methods/meters/routes/config as plain "
              "lists), the twin stage-1 and stage-3 entries carry a `table_of` pointer instead "
              "of a third copy, every id a session may pin is still present, and the pair law "
              "(z4) is what makes this lossless - a symbol table a session cannot read is "
              "context, a symbol table that reads like the draft is waste",
          _sp9_problems == []
          and _sp9_by_id["T2-960"]["meters"] == ["f.meter"]
          and _sp9_by_id["T2-960"]["routes"] == ["POST /f"]
          and _sp9_by_id["T2-960"]["config"] == ["f.limit"]
          and _sp9_by_id["T2-960"]["methods"] == ["go()"]
          and _sp9_by_id["T1-960"].get("table_of") == "T2-960"
          and _sp9_by_id["T3-960"].get("table_of") == "T2-960"
          and "ast_hints" not in json.dumps(_sp9_by_id["T1-960"])
          and {"T1-960", "T2-960", "T3-960"} <= {u["id"] for u in _sp9["units"]})
        # SP10 (2026-11-20 root fix, AS15's prose law promoted to the machine tier): a
        # scheduled build-manifest adds coordinates to the module's build file, and a module
        # test compile pulls the WHOLE module classpath in every stack (Maven, Gradle, npm,
        # pip alike) - so EVERY stage-1/2 task of the project must reach the manifest
        # through dependsOn, transitively. The gate reads ONLY board structure: the export
        # marker and the dependency closure - zero framework vocabulary.
        _SP10_SLUG = "spo"
        task_queue.clear_drafts(_SP10_SLUG)

        def _sp10_task(tid, stage, deps, export_suffix=""):
            return {"id": tid, "targetAgent": settings.STAGE_AGENTS[stage], "stage": stage,
                    "dependsOn": list(deps),
                    "path": ("src/test/java/m/GTest.java" if stage == 1
                             else "src/main/java/m/G.java"),
                    "kind": settings.STAGE_KINDS[stage][0], "layer": "domain",
                    "feature": None, "export": "G" + export_suffix, "project": _SP10_SLUG,
                    "intent": f"G stage {stage} obeys the manifest ordering",
                    "ast_hints": {"package": "com.m.spo", "implements": [],
                                  "dependencies": [],
                                  "methods": [{"signature": "go()", "returns": "void"}],
                                  "meters": [], "routes": [], "config": []}}

        _sp10_m = task_queue.next_task_id(0)
        _sp10_t1 = task_queue.next_task_id(1)
        _sp10_t2 = task_queue.next_task_id(2)
        _sp10_manifest = {"id": _sp10_m, "targetAgent": "agent-container", "stage": 0,
                          "dependsOn": [], "path": "pom.xml", "kind": "bootstrap",
                          "layer": "root", "feature": None, "export": "build-manifest",
                          "project": _SP10_SLUG, "intent": "Add org.example:starter-x"}
        _sp10_draft = task_queue.draft_path(_SP10_SLUG, "Draft")
        _sp10_draft.write_text(json.dumps([
            _sp10_manifest,
            _sp10_task(_sp10_t1, 1, []),
            _sp10_task(_sp10_t2, 2, [_sp10_t1])]), encoding="utf-8")
        _sp10_rej = task_queue.emit_tasks([str(_sp10_draft)])
        # 2026-11-24 tier split: the BATCH emit wires the missing manifest edge mechanically
        # (a manifest scheduled by a LATER context could never be pinned by the first draft -
        # refusing billed a repair session to type an id into a list), and the emitted record
        # carries the edge; single-file lint still refuses the same shape at drafting time.
        _sp10_wired = None
        for _p in settings.QUEUE_DIR.glob(f"*-{_SP10_SLUG}.json"):
            _rec = json.loads(_p.read_text())
            if _rec.get("id") == _sp10_t1:
                _sp10_wired = _sp10_m in _rec.get("dependsOn", [])
        _sp10_lint = task_queue.lint_draft(_sp10_draft)
        for _q in list(settings.QUEUE_DIR.glob(f"*-{_SP10_SLUG}.json")) + \
                  list(settings.COMPLETE_DIR.glob(f"*-{_SP10_SLUG}.json")):
            _q.unlink()
        # lawful shape: T1 depends on the manifest; T2 reaches it THROUGH T1 - transitive
        _sp10_draft.write_text(json.dumps([
            _sp10_manifest,
            _sp10_task(_sp10_t1, 1, [_sp10_m]),
            _sp10_task(_sp10_t2, 2, [_sp10_t1])]), encoding="utf-8")
        _sp10_ok = task_queue.emit_tasks([str(_sp10_draft)])
        _sp10_draft.unlink(missing_ok=True)
        for _q in list(settings.QUEUE_DIR.glob("*-spo.json")) + \
                  list(settings.COMPLETE_DIR.glob("*-spo.json")):
            _q.unlink()
        check("SP10 the manifest-precedes-compile gate is machine-enforced, each tier with the "
              "remedy its actor can execute (2026-11-20 law; 2026-11-24 tier split): a single-file "
              "lint BEFORE the batch REFUSES a stage-2 with no path to the scheduled "
              "build-manifest naming both ids (drafting-time hygiene the session fixes itself), "
              "while the BATCH emit WIRES the edge mechanically and accepts - the emitted unit "
              "now dependsOn the manifest (the manifest may arrive with a LATER context, so the "
              "first draft could never pin it; the 2026-11-24 batch refused 46 objects into a "
              "billed repair pass to type ids into lists); transitive reach counts (the T2 "
              "reaching the manifest through its T1 accepts), and a project without a manifest "
              "is never touched - the law is board structure, identical for Maven, Gradle, npm "
              "and pip, with no annotation or artifact name anywhere in the check",
          _sp10_rej is None and _sp10_wired
          and _sp10_lint.startswith("ERR") and "build-manifest" in _sp10_lint
          and _sp10_ok is None)
        # SP11 (2026-11-25, PHASE 1.5 coverage wire): the ONE configuration-artifact unit
        # is scheduled by the ROOT pass and its table is COMPLETED by the engine: every
        # path any stage-2 unit of the project tables is copied VERBATIM from the binder
        # into the config unit's ast_hints.config at the batch emit (values included), so
        # no session ever seeds another context's keys and no gaps file exists to patch
        # them. The refusals that remain are the ones Python cannot invent data for: NO
        # config unit at all, and one path with two different values.
        _SP11_SLUG = "spm"
        task_queue.clear_drafts(_SP11_SLUG)

        def _sp11_task(tid, export, cfg=()):
            return {"id": tid, "targetAgent": settings.STAGE_AGENTS[2], "stage": 2,
                    "dependsOn": [],
                    "path": ("src/main/resources/application.yml" if export == "AppConfig"
                             else f"src/main/java/m/{export}.java"),
                    "kind": settings.STAGE_KINDS[2][0], "layer": "domain", "feature": None,
                    "export": export, "project": _SP11_SLUG,
                    "intent": (f"{export} seeds the externalized configuration surface."
                               if export == "AppConfig" else
                               f"{export} binds and reads its own tabled property paths."),
                    "ast_hints": {"package": "com.m.spm", "implements": [], "dependencies": [],
                                  "methods": [{"signature": "go()", "returns": "void"}],
                                  "meters": [], "routes": [],
                                  "config": [dict(c) for c in cfg]}}

        _sp11_alpha = task_queue.draft_path(_SP11_SLUG, "Alpha")
        _sp11_beta = task_queue.draft_path(_SP11_SLUG, "Beta")
        _sp11_alpha.write_text(json.dumps([
            _sp11_task("T2-756", "AppConfig"),
            _sp11_task("T2-757", "AlphaOne",
                       cfg=[{"path": "telemetry.alpha.rate", "kind": "value",
                             "value": "25"}])]), encoding="utf-8")
        _sp11_beta.write_text(json.dumps([
            _sp11_task("T2-758", "BetaOne",
                       cfg=[{"path": "telemetry.beta.window-seconds", "kind": "value",
                             "value": "60"}])]), encoding="utf-8")
        _sp11_emit = task_queue.emit_draft_batch(_SP11_SLUG, ["Alpha", "Beta"])
        _sp11_host = json.loads((settings.QUEUE_DIR / f"T2-756-{_SP11_SLUG}.json").read_text())
        _sp11_paths = sorted(str(e.get("path")) for e in _sp11_host["ast_hints"]["config"])
        # the refusal shapes: no host at all, and two values for one path
        _SP11b_SLUG = "spn"
        task_queue.clear_drafts(_SP11b_SLUG)
        _sp11n_alpha = task_queue.draft_path(_SP11b_SLUG, "Alpha")
        _sp11n_alpha.write_text(json.dumps([
            _sp11_task("T2-751", "OrphanBinder",
                       cfg=[{"path": "telemetry.orphan.key", "kind": "value"}])]),
            encoding="utf-8")
        __sp11n_alpha_batch = json.loads(_sp11n_alpha.read_text())
        for _t in __sp11n_alpha_batch:
            _t["project"] = _SP11b_SLUG
        _sp11n_alpha.write_text(json.dumps(__sp11n_alpha_batch), encoding="utf-8")
        _sp11n_refused = task_queue.emit_draft_batch(_SP11b_SLUG, ["Alpha"]) or ""
        _SP11c_SLUG = "spr"
        task_queue.clear_drafts(_SP11c_SLUG)
        _sp11c_alpha = task_queue.draft_path(_SP11c_SLUG, "Alpha")
        _sp11c_alpha.write_text(json.dumps([
            _sp11_task("T2-761", "AppConfig"),
            _sp11_task("T2-762", "BinderOne",
                       cfg=[{"path": "telemetry.shared.cap", "kind": "value",
                             "value": "10000"}]),
            _sp11_task("T2-763", "BinderTwo",
                       cfg=[{"path": "telemetry.shared.cap", "kind": "value",
                             "value": "5000"}])]), encoding="utf-8")
        __sp11c_alpha_batch = json.loads(_sp11c_alpha.read_text())
        for _t in __sp11c_alpha_batch:
            _t["project"] = _SP11c_SLUG
        _sp11c_alpha.write_text(json.dumps(__sp11c_alpha_batch), encoding="utf-8")
        _sp11c_refused = task_queue.emit_draft_batch(_SP11c_SLUG, ["Alpha"]) or ""
        check("SP11 config coverage is a WIRE, not a typing job and not a channel: the "
              "batch copies every binder's {path, kind, value} VERBATIM into the ONE "
              "configuration-artifact unit before the joins read it (no session seeds "
              "another context's key, no gaps file patches anything), the batch then "
              "passes with both paths on the emitted config record; a board with bound "
              "paths and NO config unit is refused naming the path and the ROOT pass, "
              "and one path tabled with two different values is refused naming the "
              "conflicting VALUES (rule (l)'s impossible pair made machine-visible by "
              "(z5)'s value field)",
          _sp11_emit is None
          and _sp11_paths == ["telemetry.alpha.rate", "telemetry.beta.window-seconds"]
          and any(str(e.get("path")) == "telemetry.beta.window-seconds"
                  and str(e.get("value")) == "60" for e in _sp11_host["ast_hints"]["config"])
          and "telemetry.orphan.key" in _sp11n_refused
          and "configuration-artifact unit" in _sp11n_refused
          and "telemetry.shared.cap" in _sp11c_refused and "VALUES" in _sp11c_refused,
          f"emit={str(_sp11_emit)[:200]} paths={_sp11_paths} "
          f"orphan={_sp11n_refused[:160]} vals={_sp11c_refused[:200]}")

        # SP12 (2026-11-25 bleeding stop, v6 live): the batch is ONE unit of truth - a
        # record in the FIRST file of the batch may pin an id the LAST file defines. Staging
        # used to validate file-by-file as it loaded, so the forward sibling read
        # "dependsOn T2-038 not resolvable", the rejected record skipped `staged`, the z4
        # mirror and coverage wires skipped IT, its twin then refused as a phantom
        # "delivered" drift, and the repair session answered the ordering artifact by
        # hand-inventing pins into other drafts. Batch-first indexing makes file order
        # incapable of manufacturing refusals.
        _SP12_SLUG = "spf"
        task_queue.clear_drafts(_SP12_SLUG)

        def _sp12_task(tid, export, deps):
            return {"id": tid, "targetAgent": settings.STAGE_AGENTS[2], "stage": 2,
                    "dependsOn": list(deps),
                    "path": f"src/main/java/m/{export}.java",
                    "kind": settings.STAGE_KINDS[2][0], "layer": "domain",
                    "feature": None, "export": export, "project": _SP12_SLUG,
                    "intent": f"{export} owns its tabled behavior and pins its producer.",
                    "ast_hints": {"package": "com.m.spf", "implements": [],
                                  "dependencies": [],
                                  "methods": [{"signature": "go()", "returns": "void"}],
                                  "meters": [], "routes": [], "config": []}}

        _sp12_scaffold = {"id": "T0-840", "targetAgent": settings.STAGE_AGENTS[0], "stage": 0,
                          "dependsOn": [], "path": "pom.xml",
                          "kind": settings.STAGE_KINDS[0][0], "layer": "root",
                          "feature": None, "export": "project_scaffold",
                          "project": _SP12_SLUG, "intent": "Generate the project root"}
        _sp12_gate = _sp12_task("T2-841", "Gate", ["T0-840", "T2-842"])
        _sp12_gate["ast_hints"]["dependencies"] = [{"type": "Controller", "task_id": "T2-842"}]
        _sp12_a = task_queue.draft_path(_SP12_SLUG, "Alpha")
        _sp12_b = task_queue.draft_path(_SP12_SLUG, "Beta")
        _sp12_a.write_text(json.dumps([_sp12_scaffold, _sp12_gate]), encoding="utf-8")
        _sp12_b.write_text(json.dumps([_sp12_task("T2-842", "Controller", ["T0-840"])]),
                           encoding="utf-8")
        _sp12_emit = task_queue.emit_draft_batch(_SP12_SLUG, ["Alpha", "Beta"])
        check("SP12 batch-first indexing: a draft that pins an id its SIBLING file (staged "
              "later in the same batch) defines resolves - file order cannot manufacture "
              "'not resolvable' refusals, the rejected-record cascade (skipped mirror, "
              "phantom twin-drift, hand-invented repair pins) is structurally dead, and the "
              "batch emits clean",
          _sp12_emit is None
          and (settings.QUEUE_DIR / f"T2-841-{_SP12_SLUG}.json").is_file()
          and (settings.QUEUE_DIR / f"T2-842-{_SP12_SLUG}.json").is_file(),
          str(_sp12_emit)[:260])

        # SP13/SH8 (2026-11-25 task audit): the classes the batch structurally could not
        # see - a pin without its dependsOn edge, a request-path slice naming no isolation
        # choice - are now a wire and a lint refusal, and the map + brief carry the law
        # sentence. SP13 pins the wire; SH8 pins the refusal; the carrier sentences are
        # pinned in the skills suite.
        _SP13_SLUG = "spg"
        task_queue.clear_drafts(_SP13_SLUG)
        _sp13_alpha = task_queue.draft_path(_SP13_SLUG, "Alpha")
        _sp13_beta = task_queue.draft_path(_SP13_SLUG, "Beta")

        def _sp13_rec(tid, export, deps=(), pins=()):
            return {"id": tid, "targetAgent": settings.STAGE_AGENTS[2], "stage": 2,
                    "dependsOn": list(deps),
                    "path": f"src/main/java/m/{export}.java",
                    "kind": settings.STAGE_KINDS[2][0], "layer": "domain",
                    "feature": None, "export": export, "project": _SP13_SLUG,
                    "intent": f"{export} owns its tabled behavior.",
                    "ast_hints": {"package": "com.m.spg", "implements": [],
                                  "dependencies": [{"type": t, "task_id": p} for t, p in pins],
                                  "methods": [{"signature": "go()", "returns": "void"}],
                                  "meters": [], "routes": [], "config": []}}

        # Beta drafted FIRST in its file, pinning a producer that only Alpha's later file
        # defines AND omitting the edge - the exact v7 T2-005 shape
        _sp13_beta.write_text(json.dumps([_sp13_rec("T2-851", "Consumer",
                                                    pins=[("Facade", "T2-850")])]),
                              encoding="utf-8")
        _sp13_alpha.write_text(json.dumps([_sp13_rec("T2-850", "Facade")]), encoding="utf-8")
        _sp13_reason = task_queue.emit_draft_batch(_SP13_SLUG, ["Alpha", "Beta"])
        _sp13_written = json.loads((settings.QUEUE_DIR / f"T2-851-{_SP13_SLUG}.json").read_text())
        check("SP13 pin-edge closure is a WIRE: a stage-2 that pins a producer without the "
              "dependsOn edge gets the edge appended mechanically at the batch (and at claim), "
              "disclosed like every other mechanical join - the payload contract's 'the "
              "producer must also be in dependsOn' survived three carriers and no gate, and "
              "the v7 audit found the missed edge shipping (2026-11-25)",
          _sp13_reason is None and "T2-850" in [str(d) for d in _sp13_written["dependsOn"]],
          str(_sp13_reason)[:200])
        for _q in list(settings.QUEUE_DIR.glob(f"*-{_SP13_SLUG}.json")):
            _q.unlink()
        task_queue.clear_drafts(_SP13_SLUG)

        _SH8_SLUG = "shy8"
        task_queue.clear_drafts(_SH8_SLUG)
        _sh8_draft = task_queue.draft_path(_SH8_SLUG, "Solo")

        def _sh8_slice(intent):
            return [{"id": "T1-860", "targetAgent": settings.STAGE_AGENTS[1], "stage": 1,
                     "dependsOn": [], "path": "src/test/java/m/SliceTest.java",
                     "kind": settings.STAGE_KINDS[1][0], "layer": "interface",
                     "feature": None, "export": "SliceTest", "project": _SH8_SLUG,
                     "intent": intent,
                     "ast_hints": {"package": "com.m.shy8", "implements": [],
                                   "dependencies": [],
                                   "methods": [{"signature": "go()", "returns": "void"}],
                                   "meters": [],
                                   "routes": [{"method": "POST", "path": "/sh",
                                              "duty": "serves"}],
                                   "config": []}},
                    {"id": "T2-860", "targetAgent": settings.STAGE_AGENTS[2], "stage": 2,
                     "dependsOn": ["T1-860"], "path": "src/main/java/m/Controller.java",
                     "kind": settings.STAGE_KINDS[2][0], "layer": "interface",
                     "feature": None, "export": "Controller", "project": _SH8_SLUG,
                     "intent": "Controller answers POST /sh and appends the durable row.",
                     "ast_hints": {"package": "com.m.shy8", "implements": [],
                                   "dependencies": [],
                                   "methods": [{"signature": "go()", "returns": "void"}],
                                   "meters": [],
                                   "routes": [{"method": "POST", "path": "/sh",
                                              "duty": "serves"}],
                                   "config": []}}]

        _sh8_draft.write_text(json.dumps(_sh8_slice(
            "End-to-end request-path slice drives POST /sh and asserts the appended row "
            "and the counted meter.")), encoding="utf-8")
        _sh8_lint = task_queue.lint_draft(str(_sh8_draft))
        _sh8_draft.write_text(json.dumps(_sh8_slice(
            "End-to-end request-path slice drives POST /sh; each case seeds a UNIQUE "
            "device id and asserts only its own appended row.")), encoding="utf-8")
        _sh8_lint_ok = task_queue.lint_draft(str(_sh8_draft))
        _sh8_noname = task_queue.lint_draft(str(task_queue.draft_path(_SH8_SLUG, "Ghost")))
        task_queue.clear_drafts(_SH8_SLUG)
        check("SH8 the slice isolation law has its machine leg at LINT: a stage-1 that "
              "spells a slice marker without naming UNIQUE identity / RELATIVE delta / "
              "CLEANUP is refused with the exact choice sentence (naming one passes); a "
              "draft with no slice is untouched by the check; and a missing file stays a "
              "clean refusal",
          _sh8_lint.startswith("ERR") and "isolation choice" in _sh8_lint
          and "UNIQUE" in _sh8_lint and _sh8_lint_ok.startswith("LINT-CLEAN")
          and _sh8_noname.startswith("ERR"), f"{_sh8_lint[:200]} | {_sh8_lint_ok[:120]}")

        # SP14 (2026-11-25 bleeding stop): the engine injects the domain's REAL slug into
        # the worked example. The static exemplar's fake `"project": "telemetry"` was
        # copied faithfully by live sessions, each then burning sed/edit rounds (and a
        # whole repair session) rewriting the field - a placeholder a session cannot know
        # belongs to the engine, printed exactly like every other concrete.
        _sp14_real = prompts._resolved_stack_skills
        _sp14_root = settings.ROOT
        prompts._resolved_stack_skills = lambda slug: (
            [".opencode/skills/tech-stack/java-springboot3/SKILL.md"], None, None)
        settings.ROOT = SEC_REPO  # the example is read from the REAL skill tree
        try:
            _sp14_out = prompts.worked_draft_example("spexample")
        finally:
            settings.ROOT = _sp14_root
            prompts._resolved_stack_skills = _sp14_real
        check("SP14 worked_draft_example prints the domain's slug: every record's `project` "
              "is the real slug at brief-build time, the fake exemplar slug never reaches a "
              "session, and the example still parses as the two-unit owner+consumer pair",
          '"project": "spexample"' in _sp14_out and '"project": "telemetry"' not in _sp14_out
          and _sp14_out.count('"n": 21') == 1 and _sp14_out.count('"n": 22') == 1,
          _sp14_out[:160])
        # SP18 (2026-12-03 live deadlock): the strategy's stack table was read by three
        # separate call sites, each tolerating its own spellings, and none accepted `stack` -
        # the key the model actually wrote. The engine therefore saw NO stack on a strategy
        # that named Java 21 / Spring Boot 3.4.0, the planner brief resolved no tech-stack
        # skill, and the wave refused to draft. One accessor now; this pin holds both halves:
        # tolerant of spelling, and still empty when the plan really names no stack.
        _sp18 = {}
        for _stk_slug, _payload in (("stk1", {"tech_stack": {"language": "Java 21"}}),
                                    ("stk2", {"stack": {"language": "Python 3.12"}}),
                                    ("stk3", {}),
                                    ("stk4", {"tech stack": {"language": "TypeScript 5"}})):
            _doc = {"slug": _stk_slug, "report_type": "execution-strategy",
                    "schema_version": "1.0", "bounded_contexts": ["C"], "layers": ["domain"],
                    "surfaces": [], "modules": [], "persistence": {}, "observability": {},
                    "build_order": []}
            _doc.update(_payload)
            _sp18_path = settings.COMPLETE_DIR / f"execution-strategy-{_stk_slug}.json"
            _sp18_path.write_text(json.dumps(_doc), encoding="utf-8")
            _saved_root = settings.ROOT
            settings.ROOT = SEC_REPO          # the skill tree is the real repo's
            try:
                _docs, _cp, _tb = prompts._resolved_stack_skills(_stk_slug)
            finally:
                settings.ROOT = _saved_root
            _sp18[_stk_slug] = (ddd.stack_table(ddd.strategy_for(_stk_slug)).get("language"),
                                tasks_mod.strategy_language(_stk_slug), bool(_docs), bool(_cp))
            _sp18_path.unlink()
        check("SP18 the stack table has ONE reader and survives the plan's spelling: a strategy "
              "written with tech_stack, with stack, or with 'tech stack' all resolve a language, "
              "a skill document and an architect counterpart - while a strategy that names no "
              "stack at all resolves nothing and the language-keyed rules skip exactly as before "
              "(no invented default)",
          _sp18["stk1"][0] == "Java 21" and _sp18["stk1"][1] == "java"
          and _sp18["stk1"][2] and _sp18["stk1"][3]
          and _sp18["stk2"][0] == "Python 3.12" and _sp18["stk2"][1] == "python"
          and _sp18["stk2"][2]
          and _sp18["stk4"][1] == "typescript" and _sp18["stk4"][2]
          and _sp18["stk3"] == (None, "", False, False),
          str(_sp18)[:400])
        # SP18b: the GATE and the READERS must agree (2026-12-03: a first version of the new
        # strategy gate demanded a `tech_stack` TABLE while every reader still accepted the
        # pre-split top-level `language` - it would have made legal plans unlawful and parked
        # the wave on its own gate). One accessor, asserted from both ends.
        _sp18b = {}
        for _stk_slug, _payload in (("stk5", {"language": "Java 21"}),
                                    ("stk6", {"tech_stack": {"language": "Kotlin 2"}}),
                                    ("stk7", {"language": "   "})):
            _doc = {"slug": _stk_slug, "report_type": "execution-strategy",
                    "schema_version": "1.0", "bounded_contexts": ["C"], "layers": ["domain"],
                    "surfaces": [{"name": "s in", "kind": "http", "context": "C",
                                  "operations": ["POST"], "method": "POST", "path": "/s"}],
                    "modules": [], "persistence": {}, "observability": FULL_FLOOR,
                    "build_order": [], "risks": []}
            _doc.update(_payload)
            _p = settings.COMPLETE_DIR / f"execution-strategy-{_stk_slug}.json"
            _p.write_text(json.dumps(_doc), encoding="utf-8")
            _saved_root = settings.ROOT
            settings.ROOT = SEC_REPO
            try:
                _sp18b[_stk_slug] = (ddd.validate_strategy(_stk_slug),
                                     ddd.stack_terms(_doc)[0],
                                     bool(prompts._resolved_stack_skills(_stk_slug)[0]))
            finally:
                settings.ROOT = _saved_root
            _p.unlink()
        check("SP18b the strategy gate asks for exactly what the readers use and no more: a "
              "legacy top-level `language` stays LAWFUL and still resolves a tech-stack skill, a "
              "`tech_stack.language` does the same, and a blank language is REFUSED naming the "
              "field to fix - the gate never outstricts the code it protects (no framework is "
              "demanded: it only unlocks the mapping tables)",
          _sp18b["stk5"][0] is None and _sp18b["stk5"][1] == "Java 21" and _sp18b["stk5"][2]
          # STRICT_STACK_RESOLUTION (M5): a language no tech-stack profile resolves is REFUSED
          # at the gate - Kotlin ships no profile - instead of silencing every profile law
          and "resolves to no tech-stack profile" in str(_sp18b["stk6"][0])
          and _sp18b["stk6"][1] == "Kotlin 2" and not _sp18b["stk6"][2]
          and _sp18b["stk7"][0] is not None and "language" in _sp18b["stk7"][0],
          str(_sp18b)[:300])


        # SP15 (2026-11-25 robustness primitives R1/R2/R3/R4): the four behaviors that
        # make a fresh launch unable to die from LAST launch's damage, from clock luck,
        # from whole-domain repair churn, or from hand-typed boilerplate.
        _SP15_SLUG = "spq"
        _sp15_dir = settings.COMPLETE_DIR
        _sp15_strategy = _sp15_dir / f"execution-strategy-{_SP15_SLUG}.json"
        _sp15_good = json.dumps({"slug": _SP15_SLUG, "language": "Java 21",
                                  "bounded_contexts": ["Alpha"],
                                 "surfaces": [{"name": "in", "kind": "http",
                                                "context": "Alpha", "method": "POST",
                                                "path": "/q", "operations": ["accept"]}],
                                 "observability": {"correlation_key": "c",
                                                   "step_logs": ["s"], "audit_trail": ["a"],
                                                   "metrics": [], "export": "file"},
                                 "rules": [], "contexts_without_inbound": []})
        _sp15_strategy.write_text(_sp15_good, encoding="utf-8")
        task_queue.snapshot_plan_inputs(_SP15_SLUG)
        _bad = json.loads(_sp15_good)
        _bad["surfaces"][0]["invented_key"] = "session restructured phase 1"
        _sp15_strategy.write_text(json.dumps(_bad), encoding="utf-8")
        _sp15_restored, _ = task_queue.verify_plan_inputs(_SP15_SLUG)
        _sp15_is_good = json.loads(_sp15_strategy.read_text()) == json.loads(_sp15_good)
        _lawful = json.loads(_sp15_good)
        _lawful["surfaces"][0]["operations"] = ["accept, consumed out-of-process by analytics"]
        _sp15_strategy.write_text(json.dumps(_lawful), encoding="utf-8")
        _, _sp15_amended = task_queue.verify_plan_inputs(_SP15_SLUG)
        _sp15_text_kept = "out-of-process" in _sp15_strategy.read_text()
        _sp15_strategy.write_text(_sp15_good, encoding="utf-8")

        # R3 routing
        _sp15_a = task_queue.draft_path(_SP15_SLUG, "Alpha")
        _sp15_b = task_queue.draft_path(_SP15_SLUG, "Beta")
        _sp15_a.write_text(json.dumps([{"id": "T2-901", "project": _SP15_SLUG, "stage": 2}]),
                           encoding="utf-8")
        _sp15_b.write_text(json.dumps([{"id": "T2-902", "project": _SP15_SLUG, "stage": 2}]),
                           encoding="utf-8")
        _sp15_routed, _scope = task_queue.route_refusals(
            "\n".join(["ERR [T2-901]: bad thing one", "   detail belongs to Alpha",
                        "ERR [T2-902]: bad thing two",
                        "ERR [spq]: domain-wide step log 'z' claimed by NO stage-2 unit",
                        "ERR [T2-999]: unknown id is nobody's draft blame"]),
            _SP15_SLUG, ["Alpha", "Beta"])

        # R4 completion at claim: T1 without a table, no T3 at all
        _sp15c = task_queue.draft_path(_SP15_SLUG, "Alpha")
        _sp15c.write_text(json.dumps([
            {"id": "T1-903", "project": _SP15_SLUG, "stage": 1,
             "targetAgent": settings.STAGE_AGENTS[1], "dependsOn": [],
             "path": "src/test/java/m/DoneTest.java", "kind": "test", "layer": "domain",
             "feature": None, "export": "DoneTest", "intent": "tests the tabled contract"},
            {"id": "T2-903", "project": _SP15_SLUG, "stage": 2,
             "targetAgent": settings.STAGE_AGENTS[2], "dependsOn": ["T1-903"],
             "path": "src/main/java/m/Done.java", "kind": "code", "layer": "domain",
             "feature": None, "export": "Done",
             "intent": "Done owns its tabled behavior and nothing else.",
             "ast_hints": {"package": "m", "implements": [], "dependencies": [],
                           "methods": [{"signature": "go()", "returns": "void"}],
                           "meters": [], "routes": [], "config": []}}]), encoding="utf-8")
        _sp15_cp, _ = task_queue.claim_draft(_SP15_SLUG, "Alpha")
        _sp15_claimed = json.loads(_sp15c.read_text())
        _sp15_fams = {t["id"]: t for t in _sp15_claimed}
        check("SP15 the four robustness primitives hold at the unit tier: an UNLAWFUL "
              "input mutation is restored to the snapshot (and the file is phase-1 bytes "
              "again), a LAWFUL text amendment survives verify and is reported as amended; "
              "refusals route to the owning draft file, unknown ids and domain-wide lines "
              "go to the domain bucket; claim COMPLETES a board draft - T1's table mirrored "
              "from T2, the missing T3 issued with the code path - and STAMPS the hash "
              "sidecar that makes freshness a content property, not a clock race",
          _sp15_restored == [f"execution-strategy-{_SP15_SLUG}.json"] and _sp15_is_good
          and _sp15_amended and _sp15_text_kept
          and _sp15_routed.get("Alpha") and _sp15_routed.get("Beta")
          and len(_sp15_routed.get("domain", [])) == 2
          and _sp15_cp == []
          and "T3-903" in _sp15_fams
          and _sp15_fams["T1-903"].get("ast_hints") == _sp15_fams["T2-903"]["ast_hints"]
          and _sp15_fams["T3-903"]["kind"] == "refactor"
          and task_queue.draft_meta_path(_SP15_SLUG, "Alpha").is_file()
          and task_queue.draft_is_fresh(_SP15_SLUG, "Alpha"),
          f"restored={_sp15_restored} good={_sp15_is_good} amended={_sp15_amended} "
          f"routed={_sp15_routed} claim={_sp15_cp} ids={sorted(_sp15_fams)}")
        _sp15_strategy.unlink(missing_ok=True)
        task_queue.clear_drafts(_SP15_SLUG)
        (settings.BLACKBOARD / "snapshots" / f"{_SP15_SLUG}-plan-inputs.json").unlink(missing_ok=True)
        # SP16 (2026-11-25 verdict-contract redesign O1-O5): the orchestrator stopped
        # being a semantic recovery layer. The law: every decision that can bill a token
        # binds ONLY to typed verdict fields, registry lookups, or filesystem facts.
        # Prose survives for display (_blame_lines, coder feedback digest) - never blame.

        # O1: the tool stamps the schema; the engine's phrase tables are DEAD TEXT.
        # Behavior doors (fixtures A19/A23/A25/C1-C3 already prove the typed read):
        # a pre-schema memo and a pre-schema wave are refused, never re-decided.
        _sp16_task = task(tid="T2-960", export="Door", project="sp16")
        test_gate._write_memo(_sp16_task, "red", {"status": "compile_error", "exit_code": 1,
                                                  "failures": [], "counts": {}})
        _sp16_unversioned_dropped = test_gate._read_memo(_sp16_task) is None
        test_gate._write_memo(_sp16_task, "red", {"verdict_version": 2, "status": "compile_error",
                                                  "exit_code": 1, "failures": [], "counts": {}})
        _sp16_versioned_kept = test_gate._read_memo(_sp16_task) is not None

        # O2: an ambiguous selector->class join (unit_match without a class_key) falls to
        # the scoped build - the engine may NOT fuzzy-match a stem to force an answer.
        _sp16_calls = []
        _sp16_real = test_gate._tool_result
        def _sp16_fake(root, command, timeout):
            _sp16_calls.append(command)
            return {"verdict_version": 2, "status": "compile_error", "exit_code": 1,
                    "classes": {"a.AmbTest": "failed", "b.AmbTest2": "failed"},
                    "unit_match": {"selector": "Amb", "class_key": None, "candidates": 2},
                    "missing_symbols": [], "failures": [], "counts": {}, "excerpt": []}
        test_gate._tool_result = _sp16_fake
        try:
            _sp16_ambiguous = test_gate.wave_gate_verdict(
                task(tid="T2-961", project="sp16b"), "./mvnw -Dtest=Amb test")
        finally:
            test_gate._tool_result = _sp16_real

        check("SP16 the verdict-contract doors are BEHAVIORAL: a pre-schema memo is "
              "refused while a v2 memo replays, and an ambiguous typed selector falls "
              "to the scoped build instead of a stem guess. (The former source-list "
              "clauses - deleted phrase tables, tool grammar presence - are retired per "
              "the contract-only rule: the tool's grammar belongs to the skill suite's "
              "executed tests, and these doors belong to the engine.)",
          _sp16_unversioned_dropped and _sp16_versioned_kept
          and _sp16_ambiguous is None
          and len(_sp16_calls) >= 1
          and any("test" in (c if isinstance(c, str) else " ".join(map(str, c)))
                  for c in _sp16_calls),
          f"unversioned={_sp16_unversioned_dropped} versioned={_sp16_versioned_kept} "
          f"ambiguous={_sp16_ambiguous} calls={len(_sp16_calls)}")

        # SP17 (2026-11-25 cold6 audit, DC closure): the security gate must PROVE that a
        # PII data class whose masking posture promises work is discharged by a duty.
        # The live board was lawful but UNCHECKED - duties closed every DC row through
        # `covers` by convention; one spec regeneration that drops a covers list loses
        # a redaction obligation silently. Convention is not a contract.
        _sp17_orig = SEC_FILE.read_text(encoding="utf-8")
        try:
            _sp17_spec = json.loads(_sp17_orig)
            _sp17_spec["data_classification"] = list(_sp17_spec.get("data_classification") or [])
            _sp17_spec["data_classification"].append({
                "id": "DC-90", "concept": "Device Credential", "pii": True, "class": "confidential",
                "fields": ["credential"], "at_rest": "encrypted", "in_transit": "TLS",
                "retention": "operator-defined", "deletion": "operator-defined",
                "masking": "partial", "log_visibility": "masked", "export_visibility": "masked",
                "error_visibility": "code-only", "reason": "pin"})
            SEC_FILE.write_text(json.dumps(_sp17_spec), encoding="utf-8")
            _sp17_unclaimed = str(ddd.validate_security_spec(SEC_SLUG) or "")
            # claim it the lawful way: an existing duty adds the class to its `covers`
            for d in _sp17_spec["duties"]:
                if str(d.get("spec_ref")) == "AZ-01":
                    d["covers"] = list(d.get("covers") or []) + ["DC-90"]
                    break
            SEC_FILE.write_text(json.dumps(_sp17_spec), encoding="utf-8")
            _sp17_after = str(ddd.validate_security_spec(SEC_SLUG) or "")
            # masking 'none' is a SELF-DECIDED posture - no duty needed
            for d in _sp17_spec["duties"]:
                if "DC-90" in (d.get("covers") or []):
                    d["covers"] = [c for c in d["covers"] if c != "DC-90"]
            _sp17_spec["data_classification"][-1]["masking"] = "none"
            SEC_FILE.write_text(json.dumps(_sp17_spec), encoding="utf-8")
            _sp17_none = str(ddd.validate_security_spec(SEC_SLUG) or "")
        finally:
            SEC_FILE.write_text(_sp17_orig, encoding="utf-8")
        _sp17_clean = ddd.validate_security_spec(SEC_SLUG)
        check("SP17 the PII-masking duty-closure is a MACHINE edge, not convention: a "
              "data_classification row with pii=True and masking 'partial' claimed by no "
              "duty is REFUSED naming the row and the remedy, the identical row claimed "
              "through a duty's `covers` passes, masking 'none' is a self-decided posture "
              "needing no duty, and the fixture is restored pristine afterward",
          "DC-90" in _sp17_unclaimed and "discharged by no duty" in _sp17_unclaimed.lower()
          and "DC-90" not in _sp17_after and _sp17_after != _sp17_unclaimed
          and "DC-90" not in _sp17_none and _sp17_clean is None,
          f"unclaimed={'DC-90' in _sp17_unclaimed} claimed={'DC-90' not in _sp17_after} "
          f"none={'DC-90' not in _sp17_none} restored={_sp17_clean}")
        # SP19 (2026-11-25 cold6 audit, z7 budget-assertion closure): the performance
        # spec's measurement blocks are machine-readable promises - kind + assertion
        # text per budget. Enforcement was joined to stage-2 units; the ASSERTION tier
        # had no law, and the cold6 board proved two limits (PB-05 append batch,
        # PB-06 page size) asserted by no frozen test at all. The join now refuses that
        # at both tiers: inside the drafting session (lint, named by the enforcing unit)
        # and at the batch.
        _sp19_slug = "spn"
        (settings.COMPLETE_DIR / f"performance-spec-{_sp19_slug}.json").write_text(json.dumps({
            "report_type": "performance-spec", "slug": _sp19_slug, "schema_version": 1,
            "workload": [{"surface": "ingress inbound", "expected": "1k/s"}],
            "budgets": [{"id": "PB-01", "target": "batch size", "limit": "at most 100",
                         "capability": "batch-load",
                         "measurement": {"kind": "deterministic-count",
                                         "assertion": "records per write never exceed limit"}}],
            "risks": [], "open_questions": [], "assumptions": [], "invariants": [],
            "duties": [], "metadata": {}}), encoding="utf-8")
        _sp19_unasserted = [
            {"id": "T2-940", "stage": 2, "project": _sp19_slug, "kind": "code", "layer": "domain",
             "export": "BatchWriter", "path": "src/main/java/x/BatchWriter.java",
             "intent": "PB-01 batch writer: writes at most 100 records per call.",
             "dependsOn": ["T1-940"]},
            {"id": "T1-940", "stage": 1, "project": _sp19_slug, "kind": "test", "layer": "domain",
             "export": "BatchWriterTest", "path": "src/test/java/x/BatchWriterTest.java",
             "intent": "writes rows and reads them back", "dependsOn": []}]
        _sp19_err = task_queue._perf_budget_closure_errors(_sp19_slug, _sp19_unasserted, {})
        _sp19_asserted = [dict(r) for r in _sp19_unasserted]
        _sp19_asserted[1]["intent"] = ("BatchWriterTest proves the bound PB-01: records per write "
                                       "never exceed 100 (deterministic count)")
        _sp19_ok = task_queue._perf_budget_closure_errors(_sp19_slug, _sp19_asserted, {})
        _sp19_scaffold = [{"id": "T0-941", "stage": 0, "project": _sp19_slug, "kind": "bootstrap",
                           "layer": "root", "export": task_queue.SCAFFOLD_EXPORT,
                           "path": "pom.xml", "intent": "Generate the spn root",
                           "dependsOn": []}]
        _sp19_scaffold_index = {r["id"]: r for r in _sp19_scaffold}
        # 2026-12-03: the emit tier lacked the lint tier's "nothing enforces it yet" guard, so
        # a stage-0-only batch was refused for a test only the planner can schedule - the
        # strategy architect could never mint T0 and the board deadlocked at stage 0.
        _sp19_stage0 = task_queue._perf_budget_closure_errors(
            _sp19_slug, _sp19_scaffold, _sp19_scaffold_index)
        _sp19_after = task_queue._perf_budget_closure_errors(
            _sp19_slug, _sp19_unasserted, _sp19_scaffold_index)
        check("SP19 z7 budget-assertion closure bites at both tiers: a spec-tabled "
              "measurement enforced by a stage-2 unit but cited by no stage-1 is refused "
              "naming the enforcing id, the measurement kind and assertion, and the twin "
              "test citing the PB id passes; the whole-board (emit) pool extends to every "
              "drafted record, so a budget asserted in ANY context's tests is closed - and a "
              "batch with no stage-2 enforcer anywhere is NOT refused (the scaffold must be "
              "mintable), while the same unasserted pair refuses again the moment the "
              "enforcer joins",
          len(_sp19_err) == 1 and "T2-940" in _sp19_err[0] and "PB-01" in _sp19_err[0]
          and "deterministic-count" in _sp19_err[0] and _sp19_ok == []
          and _sp19_stage0 == [] and len(_sp19_after) == 1,
          f"err={_sp19_err[:1]} ok={_sp19_ok} stage0={_sp19_stage0} after={len(_sp19_after)}")
        (settings.COMPLETE_DIR / f"performance-spec-{_sp19_slug}.json").unlink()


        # SH (2026-11-25 bottleneck pass): the HYDRATE tier - sessions REFERENCE shared
        # facts (uses_meters / uses_routes / uses_config / claims_steps / root_gate) and the
        # engine tables the canonical entries at claim; an unresolvable reference dies at
        # lint naming the closest tabled spelling, never in a billed repair guess.
        _SH_SLUG = "shy"
        task_queue.clear_drafts(_SH_SLUG)
        _sh_strategy = settings.COMPLETE_DIR / f"execution-strategy-{_SH_SLUG}.json"
        _sh_strategy.write_text(json.dumps({
            "slug": _SH_SLUG,
            "surfaces": [
                {"name": "ingress inbound", "context": "Alpha", "kind": "http",
                 "method": "POST", "path": "/ing"},
                {"name": "stream inbound", "context": "Beta", "kind": "http",
                 "method": "GET", "path": "/stream"}],
            "observability": {"correlation_key": "cid",
                              "step_logs": ["packet received"],
                              "audit_trail": ["actor/outcome"],
                              "metrics": [{"name": "shy.received"}],
                              "export": "file"}}), encoding="utf-8")
        settings.QUEUE_DIR.joinpath("T0-734-shy.json").write_text(json.dumps(
            {"id": "T0-734", "targetAgent": settings.STAGE_AGENTS[0], "stage": 0,
             "dependsOn": [], "path": "pom.xml",
             "kind": settings.STAGE_KINDS[0][0], "layer": "root", "feature": None,
             "export": "scaffold", "project": _SH_SLUG,
             "intent": "Generate the project root"}))

        def _sh_unit(n, export, layer, t_intent, c_intent, hints, refs=None):
            code = {"path": f"src/main/java/m/{export}.java", "export": export,
                    "intent": c_intent, "ast_hints": hints}
            code.update(refs or {})
            return {"n": n, "project": _SH_SLUG, "layer": layer, "feature": None,
                    "dependsOn": {"test": ["T0-734"], "code": ["T0-734"]},
                    "test": {"path": f"src/test/java/m/{export}Test.java",
                             "export": f"{export}Test", "intent": t_intent},
                    "code": code}

        def _sh_hints(deps=None, meters=None, routes=None):
            return {"package": "com.m.shy", "implements": [],
                    "dependencies": deps or [],
                    "methods": [{"signature": "go()", "returns": "void"}],
                    "meters": meters or [], "routes": routes or [], "config": []}

        _sh_alpha = task_queue.draft_path(_SH_SLUG, "Alpha")
        _sh_alpha.write_text(json.dumps([
            _sh_unit(735, "Facade", "infrastructure",
                     "FacadeTest proves the tabled contract both ways",
                     "Facade owns its tabled behavior and nothing else.",
                     _sh_hints(meters=[{"name": "shy.received", "duty": "owns"}])),
            _sh_unit(736, "Admission", "infrastructure",
                     "AdmissionTest proves the tabled contract both ways",
                     "Admission owns its tabled behavior and nothing else.",
                     _sh_hints(deps=[{"type": "Facade", "task_id": "T2-735"}]),
                     refs={"uses_meters": ["shy.received"],
                           "uses_routes": ["GET /stream"],
                           "claims_steps": ["packet received"],
                           "root_gate": True})]), encoding="utf-8")
        _sh_beta = task_queue.draft_path(_SH_SLUG, "Beta")
        _sh_beta.write_text(json.dumps([
            _sh_unit(737, "Stream", "interface",
                     "End-to-end request-path slice drives GET /stream and asserts the "
                     "durable effect",
                     "Stream owns its tabled behavior and nothing else.",
                     _sh_hints(deps=[{"type": "Admission", "task_id": "T2-736"}],
                               routes=[{"method": "GET", "path": "/stream",
                                        "duty": "serves"}]))]), encoding="utf-8")
        _sh_alpha2 = json.loads(_sh_alpha.read_text())
        _sh_alpha2.append(_sh_unit(738, "Ingress", "interface",
                                   "IngressTest proves the tabled contract both ways",
                                   "Ingress owns its tabled behavior and nothing else.",
                                   _sh_hints(routes=[{"method": "POST", "path": "/ing",
                                                      "duty": "serves"}])))
        _sh_alpha.write_text(json.dumps(_sh_alpha2), encoding="utf-8")
        _sh_lint = task_queue.lint_draft(str(_sh_alpha))
        _sh_claims = task_queue.claim_draft(_SH_SLUG, "Alpha")
        _sh_beta_claim = task_queue.claim_draft(_SH_SLUG, "Beta")
        _sh_after = json.loads(_sh_alpha.read_text())
        _sh_guard = [t for t in _sh_after if t["id"] == "T2-736"][0]
        _sh_twin = [t for t in _sh_after if t["id"] == "T1-736"][0]
        _sh_emit = task_queue.emit_draft_batch(_SH_SLUG, ["Alpha", "Beta"])

        _SH2_SLUG = "shz"
        task_queue.clear_drafts(_SH2_SLUG)
        (settings.COMPLETE_DIR / f"execution-strategy-{_SH2_SLUG}.json").write_text(
            json.dumps({"slug": _SH2_SLUG, "surfaces": [],
                        "observability": {"correlation_key": "cid",
                                          "step_logs": ["packet received"],
                                          "audit_trail": ["a"],
                                          "metrics": [{"name": "shy.received"}],
                                          "export": "file"}}), encoding="utf-8")
        _sh2_draft = task_queue.draft_path(_SH2_SLUG, "Solo")
        _sh2_draft.write_text(json.dumps([_sh_unit(
            738, "Drifter", "infrastructure",
            "DrifterTest proves the drift refusal",
            "Drifter references two facts nobody owns.",
            {"package": "com.m.shz", "implements": [], "dependencies": [],
             "methods": [{"signature": "go()", "returns": "void"}],
             "meters": [], "routes": [], "config": []},
            refs={"uses_meters": ["shy.rejected"],
                  "claims_steps": ["packet recived"]})]), encoding="utf-8")
        _sh2_lint = task_queue.lint_draft(str(_sh2_draft))

        _sh3_path = task_queue.draft_path(_SH_SLUG, "Gamma")
        _sh3_path.write_text(json.dumps([_sh_unit(
            739, "Gate", "infrastructure",
            "GateTest proves the second gate refuses",
            "A second gate collides with the ONE gate law.",
            _sh_hints(), refs={"root_gate": True})]), encoding="utf-8")
        _sh3_problems, _ = task_queue.claim_draft(_SH_SLUG, "Gamma")

        check("SH1 the hydrate tier works end-to-end: references pass LINT-CLEAN; claim "
              "hydrates the canonical entries - the meter from the owner's spelling, the "
              "sibling context's route from the strategy surface table, the step log "
              "VERBATIM from the floor, BOTH root addresses from the composition-root "
              "table - the shorthand keys are gone from the claimed bytes, the T1 twin "
              "carries the identical table (z4 by construction), root_gate STAYS as the "
              "machine marker, and the batch emit of both contexts passes every literal "
              "join",
          _sh_lint.startswith("LINT-CLEAN")
          and _sh_claims[0] == [] and _sh_beta_claim[0] == []
          and all(k not in _sh_guard for k in ("uses_meters", "uses_routes",
                                               "claims_steps"))
          and {"name": "shy.received", "duty": "uses"} in _sh_guard["ast_hints"]["meters"]
          and {"method": "GET", "path": "/stream", "duty": "uses"}
              in _sh_guard["ast_hints"]["routes"]
          and {"method": "POST", "path": "/ing", "duty": "uses"}
              in _sh_guard["ast_hints"]["routes"]
          and _sh_guard["observability"]["step_logs"] == ["packet received"]
          and _sh_guard.get("root_gate") is True
          and _sh_twin["ast_hints"] == _sh_guard["ast_hints"]
          and _sh_emit is None,
          f"lint={_sh_lint[:160]} claims={_sh_claims} beta={_sh_beta_claim} "
          f"emit={str(_sh_emit)[:220]}")
        check("SH2 an unresolvable reference is a deterministic lint refusal naming the "
              "closest tabled spelling - the drift the repair rounds used to pay for is "
              "refused BEFORE any claim",
          _sh2_lint.startswith("ERR") and "shy.rejected" in _sh2_lint
          and "closest" in _sh2_lint.lower() and "packet" in _sh2_lint,
          _sh2_lint[:300])
        check("SH3 ONE GATE PER ROOT is machine-checked by the marker: a second root_gate "
              "unit is refused naming the first, so no session can install two root-wide "
              "admissions (the v4 fatal, closed by the data path rather than by prose)",
          any("root gate" in str(p) and "T2-736" in str(p) for p in _sh3_problems),
          str(_sh3_problems)[:300])

        for _sp_p in (_sp_alpha, _sp_beta, _sp_fwd, _sp_ok, _sp_symbols_path,
                      _sp_eps, _sp_zeta, _sp_twin, _sp_syms2_path,
                      _sp8_strategy, _sp8_draft,
                      task_queue.draft_path(_SP9_SLUG, "Fold"), _sp9_sym,
                      _sh_alpha, _sh_beta, _sh_strategy, _sh2_draft,
                      _sh3_path, settings.QUEUE_DIR / "T0-734-shy.json",
                      settings.COMPLETE_DIR / "execution-strategy-shz.json",
                      ddd.phase2_digest_path("sply"), ddd.phase2_digest_path("splm"),
                      ddd.phase2_digest_path("spqz"),
                      settings.QUEUE_DIR / "T0-730-sply.json"):
            _sp_p.unlink(missing_ok=True)
        for _sp_s in ("sply", "splm", "spqz", _SP11_SLUG, _SP11b_SLUG, _SP11c_SLUG, _SP12_SLUG):
            task_queue.clear_drafts(_sp_s)
            for _sp_q in list(settings.QUEUE_DIR.glob(f"*-{_sp_s}.json")) + \
                          list(settings.COMPLETE_DIR.glob(f"*-{_sp_s}.json")):
                _sp_q.unlink(missing_ok=True)
        for _q in list(settings.QUEUE_DIR.glob("*-splx.json")) + \
                  list(settings.COMPLETE_DIR.glob("*-splx.json")):
            _q.unlink()
    finally:
        _dg_strategy.unlink(missing_ok=True)
        if SEC_FILE.exists():
            sec_spec()
