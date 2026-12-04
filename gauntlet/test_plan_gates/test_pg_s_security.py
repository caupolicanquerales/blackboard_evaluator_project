"""test_plan_gates/test_pg_s_security.py: sections test_s_security_laws_a, test_s_security_laws_b, test_s_security_laws_c, test_sep_concerns (source order = the chain; the folder is the module)."""
from ._shared import (
    Path,
    SEC_BOARD,
    SEC_FILE,
    SEC_SLUG,
    ddd,
    emit,
    gtask,
    json,
    sec_reset,
    sec_spec,
    sec_task,
    settings,
    task_queue,
    tasks_mod,
)


def test_s_security_laws_a(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    sec_spec()
    # 2026-11-24 seed-002: the stream surface's principal carried credential_capability
    # bearer-jwt-proof and NO duty discharged it - duty coverage stayed complete while no
    # unit could ever authenticate the caller (the consumer chain was never scheduled).
    sec_spec(lambda s: s["duties"].pop(4))
    check("S1p an in-matrix principal whose credential_capability is discharged by no duty is "
          "REFUSED (a row addressed to a credential nothing establishes is a guard on an "
          "unbuilt road - the bearer-jwt-proof hole, machine-killed at the spec)",
          "credential_capability" in str(ddd.validate_security_spec(SEC_SLUG))
          and "device-credential-proof" in str(ddd.validate_security_spec(SEC_SLUG)))
    _sec_tokens = ddd._security_capability_tokens()
    _sec_map = (Path(__file__).resolve().parents[2]
                / ".opencode/skills/tech-stack-architect/spring-security-architect/SKILL.md").read_text()
    check("S1w the closed security set is PARSED LIVE from the skill's family table (not a "
          "second list to drift): the parser yields a non-empty set, it contains the posture "
          "anchor the whole seed relies on (deny-by-default), and EVERY parsed token has a "
          "row in the architect table - the closure the performance gate enforces since v4. "
          "The token list is NOT restated here: restating it is what made this check a third "
          "copy of the vocabulary (2026-12-03 decoupling - the set is law in the skill, this "
          "is a property of the parser)",
          bool(_sec_tokens) and "deny-by-default" in _sec_tokens
          and all(f"`{tok}`" in _sec_map for tok in _sec_tokens),
          str(sorted(_sec_tokens))[:220])
    sec_spec()
    # S1q (2026-11-24 seed-002 v2, the mirror hole): P-04 mutual-tls-proof addressed NO row -
    # the plan shipped a network identity with no route that ever admits it (SI-10 claimed on
    # the device chain, x509/ssl configured nowhere). Entry law, machine-killed at the spec.
    sec_spec(lambda s: [r.update(principal_ids=[]) for r in s["authorization_matrix"]])
    check("S1q a principal with authentication 'required' addressing NO authorization_matrix "
          "row is REFUSED (the consumer-entry law: an identity no declared face admits has "
          "nothing to enforce - the dangling mutual-tls/SI-10 class)",
          "addresses NO authorization_matrix row" in str(ddd.validate_security_spec(SEC_SLUG)))
    sec_spec()
    # DIG1 (2026-11-24 seed-002 v2): the digest matched an UNTABLED duty to a sibling row by
    # unit_kind (SI-03 append-only-write, kind policy-adapter, got scope-check's hasAuthority
    # mechanism) and the planner faithfully copied the manufactured poison. Row matching is
    # TOKEN-only now; a shape says WHERE a duty lives, never WHICH mechanism holds it.
    sec_spec(lambda s: s["duties"][1].update(capability="invented-write"))
    _dig_strategy = settings.COMPLETE_DIR / f"execution-strategy-{SEC_SLUG}.json"
    _dig_had_strategy = _dig_strategy.is_file()
    if not _dig_had_strategy:
        _dig_strategy.write_text(json.dumps({
            "slug": SEC_SLUG, "report_type": "execution-strategy",
            "bounded_contexts": ["Intake"],
            "surfaces": [{"name": r["surface"], "kind": "http", "context": "Intake",
                          "operations": ["x"], "traced_from": "sec", "method": "POST", "path": "/x"}
                         for r in json.loads(SEC_FILE.read_text())["authorization_matrix"]],
            "persistence": {}, "observability": {}}), encoding="utf-8")
    _dig_path, _dig_problems = ddd.write_phase2_digest(SEC_SLUG)
    _dig = json.loads(_dig_path.read_text(encoding="utf-8")) if _dig_path else {}
    _dig_duty = next((x for x in _dig.get("duties", []) if x.get("spec_ref") == "AZ-02"), {})
    _dig_gaps = (_dig.get("mechanisms", {}).get("security") or {}).get("unmapped_duties") or []
    if not _dig_had_strategy:
        _dig_strategy.unlink(missing_ok=True)
    check("DIG1 an untabled capability token NEVER inherits a sibling row through a unit_kind "
          "collision: the duty arrives with table_row null AND lands in unmapped_duties (the "
          "channel that lawfully sends the planner to the table - where an absent token is a "
          "reported flow defect, never a borrowed mechanism)",
          _dig_problems == [] and _dig_duty.get("table_row") is None
          and any(g.split(":", 1)[0] == "AZ-02" for g in _dig_gaps))


def test_s_security_laws_b(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    sec_spec()
    sec_spec(lambda s: s["authorization_matrix"][1].update(ownership_rule="none"))
    check("S3 a row addressed by client-supplied ids with no ownership predicate is REFUSED "
          "(the IDOR law, machine-checkable in the artifact)",
          "IDOR" in str(ddd.validate_security_spec(SEC_SLUG)))
    sec_spec(lambda s: s["duties"][0].update(spec_ref="AZ-99"))
    check("S4 a duty pointing at a rule the spec never declares is REFUSED (broken handoff)",
          "no entry" in str(ddd.validate_security_spec(SEC_SLUG)))
    sec_spec(lambda s: s["duties"].pop(1))
    check("S5 a matrix row that discharges no duty is REFUSED (a rule nobody schedules is prose)",
          "no owning duty" in str(ddd.validate_security_spec(SEC_SLUG)))
    sec_spec(lambda s: s["data_classification"][0].update(
        **{"class": "restricted", "log_visibility": "allowed"}))
    check("S6 restricted data visible anywhere is REFUSED (the disclosure law)",
          "disclosure" in str(ddd.validate_security_spec(SEC_SLUG)))
    sec_spec(lambda s: s["authorization_matrix"][0].update(principal_ids=["P-77"]))
    check("S7 a row granting an undeclared principal is REFUSED",
          "no principals entry" in str(ddd.validate_security_spec(SEC_SLUG)))


def test_s_security_laws_c(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    sec_spec(lambda s: s["authorization_matrix"][0].update(default="permit"))
    check("S8 deny-by-default is enforced, not advised",
          "must be 'deny'" in str(ddd.validate_security_spec(SEC_SLUG)))
    sec_spec(lambda s: s["duties"][0].update(capability="TenantScopedQuery"))
    check("S9 a capability token that is not an abstract token is REFUSED",
          "abstract token" in str(ddd.validate_security_spec(SEC_SLUG)))
    sec_spec(lambda s: s["duties"][0].update(unit_kind="web-filter"))
    check("S10 an invented duty kind is REFUSED (closed enumeration, not a suggestion)",
          "unit_kind" in str(ddd.validate_security_spec(SEC_SLUG)))


def test_sep_concerns(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    global mutate
    # --- the separation-of-concerns law: the spec may not decide the architect's job.
    for label, mutate, at_path in (
            ("a framework product name",
             lambda s: s["duties"][0].update(
                 obligation="Spring Security denies the row at the filter"), "duties[0].obligation"),
            ("an annotation",
             lambda s: s["authorization_matrix"][0].update(
                 test_duty="@PreAuthorize rejects the caller"), "authorization_matrix[0].test_duty"),
            ("a class with a framework suffix",
             lambda s: s["authorization_matrix"][0].update(
                 decision_point={"layer": "application", "component": "IntakeController"}),
             "authorization_matrix[0].decision_point.component"),
            ("a file name",
             lambda s: s["error_policy"].update(never_expose=["application.yml"]),
             "error_policy.never_expose[0]"),
            ("an assumption source citing an input FILE (the shape the reference itself used to "
             "teach: 2026-11-18 live - the agent obeyed '<input file or baseline rule>' and the "
             "gate refused it - only metadata.inputs may cite files)",
             lambda s: s["assumptions"][0].update(
                 source="domain-boundary-sec.json assumption: security required"),
             "assumptions[0].source"),
            ("a package path",
             lambda s: s["duties"][0].update(obligation="declare com.sec.intake.Admission"),
             "duties[0].obligation"),
            ("a task id",
             lambda s: s["duties"][0].update(obligation="claimed by T2-004"), "duties[0].obligation"),
            ("a stage number",
             lambda s: s["duties"][0].update(obligation="installed at stage 0 by the scaffold"),
             "duties[0].obligation"),
            ("an agent name",
             lambda s: s["duties"][0].update(obligation="agent-container wires the keystore"),
             "duties[0].obligation"),
    ):
        sec_spec(mutate)
        refused = str(ddd.validate_security_spec(SEC_SLUG))
        check(f"S11 the gate refuses {label} at {at_path} - realization vocabulary is the "
              "architect's, with the tech-stack skill",
              "REALIZATION" in refused and at_path in refused, refused[:200])
    sec_spec()
    spec = sec_spec()
    spec["duties"][0]["obligation"] = ("a traveller's passport number, a lab flask, the buffer queue, "
                                       "and how fast sensors react are all ordinary requirements")
    spec["error_policy"]["allowed_fields"] = ["code", "message", "correlation_key"]
    SEC_FILE.write_text(json.dumps(spec))
    check("S11z ordinary domain English that merely LOOKS technical stays legal (passport is PII, "
          "a flask is glassware, a queue is a buffer, react is a verb, a stage is a phase of work)",
          ddd.validate_security_spec(SEC_SLUG) is None, ddd.validate_security_spec(SEC_SLUG))
    print("== stage 0 identity and the emit gate")
    sec_reset()
    rc = emit(SEC_BOARD)
    check("S12 emit ACCEPTS a decomposition that claims every duty by token",
          rc is None or not any("security duty" in line for line in str(rc).splitlines()), str(rc)[:260])
    sec_reset()
    rc = emit([t for t in SEC_BOARD if t["id"] != "T2-502"])
    check("S13 an unclaimed security duty is REFUSED naming the token (the rule would ship in no "
          "unit while every per-unit gate stays green)",
          any("security duty AZ-02" in line for line in str(rc).splitlines()), str(rc)[:260])
    bare = [dict(t) for t in SEC_BOARD]
    bare[3]["intent"] = ("Enforce the read path per AZ-02 and DC-01 with a scoped query and masked "
                         "output")  # ids named, capability tokens paraphrased away
    sec_reset()
    rc = emit(bare)
    check("S14b a claim that cites the duty id but never names its capability token is REFUSED "
          "(a citation is not a mapping: the duty looks covered and nothing was realized)",
          any("citation, not a mapping" in line for line in str(rc).splitlines()), str(rc)[:280])
    shifted = [dict(t) for t in SEC_BOARD]
    shifted[3]["intent"] = "Enforce AZ-07 on the read path"
    sec_reset()
    rc = emit(shifted)
    check("S14 a spec_ref the spec never declared is REFUSED too (one plan, one vocabulary)",
          any("security entry AZ-07" in line for line in str(rc).splitlines()), str(rc)[:260])
    sec_reset()
    rc = emit([t for t in SEC_BOARD if int(t["stage"]) == 0])
    check("S15 skip (b): a stage-0-only batch is never refused for duties it cannot claim - the "
          "database step would otherwise livelock on a board whose spec arrived late",
          rc is None, str(rc)[:220])
    sec_reset()
    settings.QUEUE_DIR.joinpath(f"T0-501-{SEC_SLUG}.json").write_text(json.dumps(SEC_BOARD[0]))
    settings.QUEUE_DIR.joinpath(f"T0-509-{SEC_SLUG}.json").write_text(json.dumps(
        sec_task("T0-509", 0, "bootstrap-notes.md", "A dependency-free stage 0 sibling", "notes")))
    check("S16 the scaffold resolves by its export marker even beside another dependency-free "
          "stage 0 task (the shape heuristic alone would credit whichever id sorted first)",
          task_queue.scaffold_task_id(SEC_SLUG) == "T0-501", task_queue.scaffold_task_id(SEC_SLUG))
    sec_reset()
    settings.QUEUE_DIR.joinpath(f"T0-510-{SEC_SLUG}.json").write_text(json.dumps(
        sec_task("T0-510", 0, "pom.xml", "A board written before the marker was taught", "notes")))
    settings.QUEUE_DIR.joinpath(f"T0-511-{SEC_SLUG}.json").write_text(json.dumps(
        sec_task("T0-511", 0, "db/migrations/V1__x.sql", "A migration task", "V1__x", deps=("T0-510",))))
    check("S17 the legacy fallback still finds the dependency-free non-migrations task, and a "
          "migration task is never mistaken for the scaffold",
          task_queue.scaffold_task_id(SEC_SLUG) == "T0-510", task_queue.scaffold_task_id(SEC_SLUG))


def test_lv_layer_vocabulary_one_spelling(engine_world):
    """LV: strategy `layers` has ONE spelling, decided by the accessor. Live defect
    2026-12-04: the strategy wrote 'interface: WebFlux controllers and SSE endpoints,
    request/response mapping...' - a natural architect annotation - while every
    consumer resolves bare names; the security decision_point join became UNFIXABLE
    (the refusal told the spec role to 'name a declared layer', but no layer word
    equals a paragraph). The same field/two-spelings disease as tech_stack and the
    task path; the same cure: single accessor + producer law + pin from both ends."""
    import task_rules
    W = engine_world
    check = W.check
    slug = "layq"
    (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").write_text(json.dumps({
        "schema_version": "1.0", "report_type": "execution-strategy", "slug": slug,
        "layers": ["domain",
                   "interface: WebFlux controllers and SSE endpoints; imports application only",
                   "composition root: the single app class and wiring"],
    }), encoding="utf-8")
    declared = task_rules.strategy_layers(slug)
    check("LV1 a sentence entry resolves to its single-token head name (the live deadlock class)",
          "interface" in declared and "domain" in declared, str(sorted(declared)))
    check("LV2 a multi-token head is NOT chopped: normalization is delimiter arithmetic "
          "on name-shaped heads only, never a silent rename of an odd vocabulary",
          "composition root: the single app class and wiring" in declared
          and "composition" not in declared, str(sorted(declared)))
    unit = gtask("T2-770", "BoxL", 2, project=slug, intent="pins the declared layer")
    unit["layer"] = "interface"
    err = tasks_mod.validate(unit, {}, planning=True)
    check("LV3 the consumer join accepts the bare layer against the sentence-shaped plan "
          "(before the fix this exact call refused the name the plan declares)",
          err is None or "not declared" not in str(err), str(err)[:140])
    (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").unlink()
