"""test_agent_contracts/test_ac_specs.py: sections test_contract_registration_is_complete, test_contract_gates_are_data_not_prose (source order = the chain; the folder is the module)."""
from ._shared import (
    COINED,
    CONTRACTS,
    _REPO,
    ddd,
    importlib,
    json,
    pytest,
    settings,
    shutil,
    spec_contracts,
)


@pytest.mark.parametrize("c", CONTRACTS)
def test_contract_registration_is_complete(c, engine_world):
    """A contract is DATA; this check makes a stub data red: the ddd trio must resolve,
    the closed-token carrier must exist, tokens_at/leak_probe_at must name registered
    sections, and the valid fixture must ship beside the registration."""
    problems = []
    for fn in (f"{c.name}_spec_path", f"validate_{c.name}_spec", f"{c.name}_open_questions"):
        if not callable(getattr(__import__("ddd"), fn, None)):
            problems.append(f"ddd.{fn} missing")
    if c.closed_token_skill_path and not (_REPO / c.closed_token_skill_path).is_file():
        problems.append(f"closed-token carrier gone: {c.closed_token_skill_path}")
    if not c.fixture().is_file():
        problems.append(f"valid fixture gone: {c.fixture().name}")
    for section in (c.tokens_at[0], c.leak_probe_at[0]):
        if section not in c.required_sections:
            problems.append(f"probe section {section!r} is not a required section of {c.name}")
    engine_world.check(f"K7.{c.name} the SpecContract resolves whole: ddd trio, "
                            "carrier, probe sections, fixture",
                            not problems, "; ".join(problems)[:300])


@pytest.mark.parametrize("c", CONTRACTS)
def test_contract_gates_are_data_not_prose(c, engine_world, monkeypatch):
    """THE parameterized spec suite - everything generic the bespoke S/PG/SA/SB blocks proved
    about a spec GATE, judged through ddd + the owning watcher's public wake/gate:
    absent refuses; every required section is demanded by name; coined tokens and
    realization leaks refuse; empty duties refuse; the open-question stop lives in
    the gate AND the wake agrees; facts hash the whole join; replan archives the
    registered artifact. A fourth architect joins by REGISTERING - zero test edits."""
    w = engine_world
    board = w.ROOT / f"contract-{c.name}"
    for name in ("complete", "domain", "context-map", "queue", "error", "archive"):
        (board / name).mkdir(parents=True, exist_ok=True)
    for key, val in (("ROOT", board), ("BLACKBOARD", board),
                     ("COMPLETE_DIR", board / "complete"),
                     ("DOMAIN_DIR", board / "domain"),
                     ("CONTEXT_MAP_DIR", board / "context-map"),
                     ("QUEUE_DIR", board / "queue"), ("ERROR_DIR", board / "error")):
        monkeypatch.setattr(settings, key, val)
    slug = c.fixture_slug
    path = board / "complete" / f"{c.artifact_prefix}-{slug}.json"
    src = _REPO / "gauntlet" / "fixtures"
    shutil.copy(src / f"execution-strategy-{slug}.json", board / "complete")
    for _pre in ("security-spec", "performance-spec", "ai-spec"):
        shutil.copy(src / f"{_pre}-{slug}.json", board / "complete")
    shutil.copy(src / f"domain-boundary-{slug}.json", board / "domain")
    shutil.copy(src / f"context-map-{slug}.json", board / "context-map")
    for _q in sorted(src.glob(f"T0-*-{slug}.json")):
        shutil.copy(_q, board / "queue")

    def artifact():
        return json.loads(path.read_text(encoding="utf-8"))

    def put(doc):
        path.write_text(json.dumps(doc), encoding="utf-8")

    watcher = importlib.import_module(c.watcher)
    ag = next(v() for v in vars(watcher).values()
              if isinstance(v, type) and getattr(v, "role", None) == c.watcher)
    problems = []

    c.installed(slug)
    # (0) discriminating self-test: the shipped fixture PASSES the gate
    if c.validate(slug) is not None:
        problems.append(f"valid fixture refused: {str(c.validate(slug))[:150]}")
    if slug in ag.wake():
        problems.append("valid board still wakes the watcher (wake reads the live gate)")
    # (1) absent artifact refuses as "spec not found"
    path.unlink()
    if spec_contracts.EX_ABSENT not in str(c.validate(slug)):
        problems.append("absent artifact did not refuse as spec-not-found")
    # (2) each content section is demanded BY NAME
    for section in c.required_sections:
        if section in ("schema_version", "report_type", "slug", "metadata"):
            continue
        c.installed(slug)
        doc = artifact()
        doc.pop(section)
        put(doc)
        reason = str(c.validate(slug) or "")
        if not reason:
            problems.append(f"dropping {section!r} passed the gate")
        elif section not in reason:
            problems.append(f"dropping {section!r} refused, but not naming it")
    # (3) closed vocabulary: a shape-legal, table-absent token refuses
    c.installed(slug)
    if c.closed_tokens and len(c.closed_tokens()) > 0:
        section, field = c.tokens_at
        doc = artifact()
        rows = doc.get(section)
        if isinstance(rows, list) and rows and isinstance(rows[0], dict):
            rows[0][field] = COINED
            put(doc)
            reason = str(c.validate(slug) or "")
            if spec_contracts.EX_CLOSED_TOKEN not in reason:
                problems.append(f"coined token {COINED!r} passed the closed vocabulary "
                                f"({section}) - or the live parser failed open: {reason[:80]}")
    # (4) realization leaks: an unmapped token must not smuggle a mechanism word
    for term in c.forbidden_realization_terms:
        c.installed(slug)
        section, field = c.leak_probe_at
        doc = artifact()
        rows = doc.get(section) or []
        rows[0][field] = f"{rows[0].get(field, '')} via {term} wiring"
        put(doc)
        if c.leak_probe_expect not in str(c.validate(slug) or ""):
            problems.append(f"realization term {term!r} passed the gate")
    # (5) duty closure: an empty duties table is a spec that reaches no unit
    c.installed(slug)
    doc = artifact()
    doc["duties"] = []
    put(doc)
    if spec_contracts.EX_DUTY_OPEN not in str(c.validate(slug) or ""):
        problems.append("empty duties sailed through")
    # (6) the open-question stop in gate(), wake() agreeing, facts() covering the join
    c.installed(slug)
    doc = artifact()
    doc["open_questions"] = ["gauntlet contract: which declared input answers this?"]
    put(doc)
    gate = ag.gate(slug)
    if not (gate and spec_contracts.EX_OPEN_QUESTIONS in str(gate)):
        problems.append(f"gate() passed an unanswered spec (returned {str(gate)[:70]!r})")
    if slug not in ag.wake():
        problems.append("wake() ignores what gate() refuses - the infinite-loop shape returns")
    facts_keys = " ".join(ag.facts(slug))
    for stem in ("execution-strategy", "domain-boundary", "context-map"):
        if stem not in facts_keys:
            problems.append(f"facts() does not hash {stem} - dead-park shape returns")
    # (7) replan archival is NOT re-asserted here (dedup 2026-12-03): Z15 (full plan
    #     archive: strategy+specs+stage1-3 records, stage-0 kept, /tmp state purged)
    #     and RV1-RV3 (bounded routing of the remedy) own that law in the deep layer.
    w.check(f"K8.{c.name} the whole spec law is gate data: sections by name, "
                 "closed vocabulary, realization leaks, duty closure, the open-question "
                 "stop agreed by wake, facts over the full join, replan archival",
                 not problems, "; ".join(problems)[:500])
