"""test_plan_gates/test_pi_identity.py: three identity joins at the plan tier.

A plan is a set of NAMES, LOCATIONS and KEYS, and the pipeline resolves all three by
simple equality long after the batch: a unit is selected and attributed by its exported
name, an artifact is written where its `path` says and identified by the namespace its
table declares, and a runtime key binds only what a table types. When any of the three
carries two answers, the joins pick one silently and a green gate proves the wrong thing.

  - one product, one name per project tree (`_product_identity_errors`, the lint tier for the
    cheap in-session rename and the batch emit authority, which routes a cross-context line to
    the domain bucket with BOTH colliding drafts open - a single-file claim cannot answer a
    two-file join);
  - a runtime key the plan names must exist in a table (`_config_claim_errors`, emit);
  - a typed namespace and the location its record names are one fact (`layout_problem`,
    planning tier, driven ONLY by the stack profile's declared source roots);
  - the correlation carrier is declared, never inferred (the strategy schema gate), and
    the guard-visibility wire never closes an edge that would cycle the schedule.

Every check runs on a public boundary: a law's own verdict string, emit/lint/claim
returns, `validate_strategy`, the wiring pass's notes. Mutations disable the rung inside
the same flow - neutering a law, removing a profile key, or skipping the cycle test - and
each case is required to fail back into the defect it exists to refuse."""
from ._shared import FULL_FLOOR, ddd, emit, gtask, settings, tasks_mod

import json

import plan_laws
import plan_obligations
import plan_wiring
import stack_profile
import task_queue
from plan_drafts import draft_path

SLUG = "idt"
FLOOR_STEP = "packet received (IngressPacket)"


def _strategy(slug=SLUG, correlation=None, language="Java 21", floor=None):
    """One lawful phase-1 artifact for the slug. `correlation` overrides the floor's own
    carrier statement, so a case can test the schema gate with and without it; `floor` replaces
    the whole observability object."""
    settings.COMPLETE_DIR.mkdir(parents=True, exist_ok=True)
    obs = dict(FULL_FLOOR) if floor is None else dict(floor)
    if correlation is not None:
        obs["correlation"] = correlation
    doc = {"slug": slug, "layers": ["domain", "application"], "bounded_contexts": ["Alpha"],
           "surfaces": [{"name": "intake write", "kind": "http", "context": "Alpha",
                         "method": "POST", "path": "/idt/in", "operations": ["accept"]}],
           "contexts_without_inbound": [],
           "tech_stack": {"language": language}, "observability": obs}
    (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").write_text(
        json.dumps(doc), encoding="utf-8")


def _hints(package, **extra):
    base = {"package": package, "implements": [], "dependencies": [],
            "methods": [{"signature": "run()", "returns": "void"}],
            "meters": [], "routes": [], "config": []}
    base.update(extra)
    return base


def _code(tid, export, package, deps=(), intent=None, hints=None, path=None, floor=False):
    record = gtask(tid, export, 2, deps=list(deps), project=SLUG,
                   path=path,
                   intent=intent or f"{export} answers through its tabled methods only.",
                   hints=hints or _hints(package))
    if floor:
        record["observability"] = {"step_logs": [FLOOR_STEP]}
    return record


def _scaffold():
    scaffold = gtask("T0-940", task_queue.SCAFFOLD_EXPORT, 0, project=SLUG, path="pom.xml",
                     intent="Generate the project root")
    scaffold["layer"] = "root"
    return scaffold


# ---------------------------------------------------------------- product identity ----
def test_pi_one_product_one_name_per_tree(engine_world):
    """Two families, one exported name: refused naming both; a rename and the T1/T2 twin
    of one family are both accepted; the collision is caught inside the session's own file
    at lint and, as a cross-context join, at the batch emit authority (whose repair reaches
    both drafts)."""
    _strategy()
    collide = [_scaffold(),
               _code("T2-941", "Cipher", "com.idt.alpha"),
               _code("T2-942", "Cipher", "com.idt.beta")]
    problems = plan_laws._product_identity_errors(collide, {})
    assert problems and "Cipher" in problems[0], problems
    for marker in ("T2-941", "T2-942", SLUG, "one tree under one name"):
        assert marker in problems[0], (marker, problems[0][:220])
    # one family's twins share the mirrored table: never a collision
    twins = [_code("T2-943", "Delta", "com.idt.delta"),
             dict(gtask("T1-943", "Delta", 1, project=SLUG),
                  ast_hints=_hints("com.idt.delta"))]
    _t = plan_laws._product_identity_errors(twins, {})
    assert _t == [], _t
    # the rename is the lawful answer, and the law opens the batch it was missing from
    renamed = [_scaffold(), _code("T2-941", "Cipher", "com.idt.alpha", floor=True),
               _code("T2-942", "HistoryCipher", "com.idt.beta")]
    assert plan_laws._product_identity_errors(renamed, {}) == []
    _rc = emit(renamed)
    assert _rc is None, str(_rc)[:400]
    # the batch authority now refuses the collision it used to emit: the join is judged where
    # a repair can reach BOTH files, so a colliding batch cannot ship an ambiguous selector
    _cc = emit(collide)
    assert _cc and "Cipher" in str(_cc), str(_cc)[:300]
    saved_emit = task_queue._product_identity_errors
    _q_dir = settings.QUEUE_DIR
    _before = {p.name for p in _q_dir.glob("*.json")}
    task_queue._product_identity_errors = lambda *a, **k: []
    try:
        # disable the rung and these very bytes emit: the pin fails back into the A1 defect
        _accepted = "Cipher" not in str(emit(collide) or "")
    finally:
        task_queue._product_identity_errors = saved_emit
        for p in _q_dir.glob("*.json"):
            if p.name not in _before:
                p.unlink()   # the stubbed emit wrote the collision: do not poison the module
    assert _accepted, "emit authority no longer enforces the product-name join"
    # the rung stands on every tier a session can still fix cheaply
    path = draft_path(SLUG, "Alpha")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(collide[1:]), encoding="utf-8")
    try:
        assert "Cipher" in str(task_queue.lint_draft(path)), task_queue.lint_draft(path)[:200]
        # without the join these very bytes claim clean: the pin fails back into the defect
        saved = task_queue._product_identity_errors
        task_queue._product_identity_errors = lambda *a, **k: []
        try:
            assert "Cipher" not in str(task_queue.lint_draft(path))
        finally:
            task_queue._product_identity_errors = saved
    finally:
        path.unlink(missing_ok=True)


def test_pi_identity_is_answerable_only_at_the_batch_that_reaches_both_files(engine_world):
    """Concurrent drafting: neither session saw the other's table, so the collision spans two
    contexts. The single-file claim repair cannot answer it (a context minting several shared
    names gets more than one bounded own-file round can rename, the bucket exhausts, the wave
    parks - the sibling-anchor class). So the claim stays silent on the join and the batch
    routes the `ERR [a, b]` line to one domain bucket whose repair scope is BOTH drafts."""
    _strategy()
    alpha, beta = draft_path(SLUG, "Alpha"), draft_path(SLUG, "Beta")
    for path in (alpha, beta):
        path.parent.mkdir(parents=True, exist_ok=True)
    alpha.write_text(json.dumps([_code("T2-941", "Shared", "com.idt.alpha")]), encoding="utf-8")
    beta.write_text(json.dumps([_code("T2-942", "Shared", "com.idt.beta")]), encoding="utf-8")
    try:
        # the batch law makes the two-context line; routing opens BOTH drafts on one domain
        # bucket - the join is judged where a repair can edit either side (claim renumbers ids
        # but raises no product-name refusal, so it can never answer this here)
        reason = "\n".join(plan_laws._product_identity_errors(
            [_code("T2-941", "Shared", "com.idt.alpha"),
             _code("T2-942", "Shared", "com.idt.beta")], {}))
        buckets, scope = task_queue.route_refusals(reason, SLUG, ["Alpha", "Beta"])
        assert set(buckets) == {"domain"}, buckets
        assert scope["domain"] == ["Alpha", "Beta"], scope
        problems, _ = task_queue.claim_draft(SLUG, "Beta")
        assert not any("product name" in str(line) for line in problems), problems
    finally:
        for path in (alpha, beta):
            path.unlink(missing_ok=True)
            task_queue.draft_meta_path(SLUG, path.stem.split("-", 1)[-1]).unlink(missing_ok=True)


# ---------------------------------------------------------------------- config keys ----
def test_pc_a_named_runtime_key_lives_in_a_table(engine_world):
    """A dotted key a sentence names but no record tables is bound by nothing: the coverage
    wire folds tabled paths, the pairing rules read tables, the paired test asserts tables."""
    _strategy()
    key = "store.reader.max-connections"
    host = dict(_code("T2-943", "RuntimeConfig", "com.idt",
                      path="src/main/resources/application.yml",
                      intent=f"The one runtime configuration document: seeds {key} and the "
                             "pool ceiling for the reader the store opens."),
                layer="application")
    host["ast_hints"] = _hints("com.idt")
    problems = plan_laws._config_claim_errors([host], {r["id"]: r for r in [host]})
    assert problems and key in problems[0], problems
    assert ".ast_hints.config" in problems[0], problems[0][:200]
    # tabled in the config unit, the same batch is silent - the law grades the gap, not the word
    host["ast_hints"]["config"] = [{"path": key, "kind": "value", "value": "${STORE_POOL_MAX:8}"}]
    assert plan_laws._config_claim_errors([host], {r["id"]: r for r in [host]}) == []
    # and the pairing rule that prose kept blind now runs against the tabled key
    naked = json.loads(json.dumps(host))
    naked["ast_hints"]["config"] = [{"path": "store.reader.locations", "kind": "value",
                                     "value": "classpath:migrations"}]
    naked["intent"] = "The one runtime configuration document: enables the reader over " \
                      "store.reader.locations"
    problems = plan_laws._config_claim_errors([naked], {naked["id"]: naked})
    assert problems == [], problems            # the key is tabled, so this law is satisfied
    joined = str(tasks_mod.plan_consistency([naked], {naked["id"]: naked}))
    assert "LOCATIONS key" in joined, joined[:300]     # ... and the pairing rule is awake
    # a name the plan already types elsewhere (a meter, a namespace) is never re-read as a key
    metered = _code("T2-944", "Counted", "com.idt.counted",
                    intent="Counts flow.received.total and answers through its tabled methods.",
                    hints=_hints("com.idt.counted",
                                 meters=[{"name": "flow.received.total", "duty": "owns"}]))
    assert plan_laws._config_claim_errors([metered], {metered["id"]: metered}) == []
    # A NAMED PACKAGE IS NOT A KEY: a run that continues into a type or a wildcard is a
    # namespace, and a law that refused one would demand a table no record can own - the
    # unanswerable line that bills a repair round on every run that says what it imports.
    for n, prose in enumerate(("Imports store.codec.writer.* and lang only.",
                  "Returns store.codec.writer.Frame when the queue is full.",
                  "Declares lang.ide.namespace.Deep at the boundary."), 1):
        qualifier = dict(_code(f"T2-94{n}", "Qualified", "com.idt.qualified", intent=prose,
                               path=f"src/main/java/com/idt/qualified/Qualified{n}.java",
                               hints=_hints("com.idt.qualified")), layer="application")
        batch = [qualifier, dict(host, intent="The one runtime configuration document.")]
        assert plan_laws._config_claim_errors(batch, {r["id"]: r for r in batch}) == [], prose


# ------------------------------------------------------------- namespace and location ----
def test_pl_a_typed_namespace_and_a_location_are_one_fact(engine_world):
    """The writer takes the location, the session takes the table: a record whose two
    spellings disagree delivers an artifact that sits where it does not claim to live.
    The join is profile data - remove the declared roots and the law is silent BY DATA."""
    _strategy()
    split = gtask("T2-945", "Misfiled", 2, project=SLUG,
                  path="src/test/java/com/idt/nested/MisfiledTest.java",
                  hints=_hints("com.idt"))
    reason = str(tasks_mod.validate(split, {}, planning=True) or "")
    assert "is not the namespace its own `path` encodes" in reason, reason[:260]
    assert "com.idt.nested" in reason, reason[:260]
    aligned = gtask("T2-946", "Filed", 2, project=SLUG,
                    path="src/main/java/com/idt/Filed.java", hints=_hints("com.idt"))
    assert tasks_mod.validate(aligned, {}, planning=True) is None
    # resume stays readable: the shape check does not quarantine a delivered board
    assert tasks_mod.validate(split, {}, planning=False) is None
    # the law consults the planned stack ONLY
    _strategy(slug="idtx", language="Java 21", correlation=FULL_FLOOR.get("correlation"))
    (settings.COMPLETE_DIR / "execution-strategy-idtx.json").unlink()
    profile = stack_profile.for_slug(SLUG)
    assert "src/main/java/com/idt/nested" not in profile.get("source_roots", [])
    assert not stack_profile.words(stack_profile.for_slug("idtpy"), "source_roots"), \
        "the unprofiled stack must declare no roots"
    unprofiled = gtask("T2-947", "Anywhere", 2, project="idtpy",
                       path="src/app/Anywhere.java", hints=_hints("nowhere.at.all"))
    assert tasks_mod.validate(unprofiled, {}, planning=True) is None


# ---------------------------------------------------------------- correlation carrier ----
# ------------------------------------------------------------- correlation carrier ----
def test_cd_published_products_are_canonical_identifiers(engine_world):
    """The boundary contract closes the business-language -> type gap: a map edge that names a
    product in the description's words ('Chat Session') yields the IDENTIFIER the producer must
    export and the consumer must anchor ('ChatSession'), one canonical join key both ways. A
    spaced anchor binds to an unspaced export; a product no draft exports is refused AT ITS OWN
    LINT (where one edit answers it), not at the batch."""
    map_path = settings.CONTEXT_MAP_DIR / f"context-map-{SLUG}.json"
    map_path.parent.mkdir(parents=True, exist_ok=True)
    map_path.write_text(json.dumps({
        "context_map": [
            {"upstream": "Alpha", "downstream": "Beta", "relationship": "Customer-supplier",
             "direction": "Alpha -> Beta",
             "exchanged_information": "the Chat Session the consumer reads",
             "products": ["Chat Session"]}],
        "cross_boundary_flows": []}), encoding="utf-8")
    try:
        assert ddd.boundary_products(SLUG) == {"Alpha": ["ChatSession"]}   # spaced term -> identifier
        assert ddd.canonical_product("Chat Session") == ddd.canonical_product("ChatSession")
        # the resolver binds a spaced anchor to an unspaced export
        a = draft_path(SLUG, "Alpha"); b = draft_path(SLUG, "Beta")
        a.parent.mkdir(parents=True, exist_ok=True)
        a.write_text(json.dumps([_code("T2-971", "ChatSession", "com.idt.alpha")]), encoding="utf-8")
        b.write_text(json.dumps([dict(gtask("T2-972", "Reader", 2, project=SLUG,
                                            hints=_hints("com.idt.beta")),
                                     ast_hints=_hints("com.idt.beta",
                                         dependencies=[{"type": "Chat Session",
                                                        "context": "Alpha"}]))]), encoding="utf-8")
        problems, notes = plan_wiring.resolve_sibling_anchors(SLUG, ["Alpha", "Beta"])
        assert problems == [], problems
        assert any("Chat Session" in n for n in notes), notes
        dep = json.loads(b.read_text())[0]["ast_hints"]["dependencies"][0]
        assert dep.get("task_id") and not dep.get("context"), dep
        # publish obligation: Beta's own lint demands it export what the map says it publishes
        b.write_text(json.dumps([_code("T2-972", "BetaThing", "com.idt.beta")]), encoding="utf-8")
        map_path.write_text(json.dumps({"context_map": [
            {"upstream": "Beta", "downstream": "Alpha", "relationship": "Customer-supplier",
             "direction": "Beta -> Alpha", "exchanged_information": "x",
             "products": ["Widget"]}], "cross_boundary_flows": []}), encoding="utf-8")
        errs = task_queue._publish_obligation_errors(SLUG, "beta",
                                                     [{"stage": 2, "export": "BetaThing"}])
        assert errs and "Widget" in errs[0], errs
        # and it is silent once the product is published
        assert task_queue._publish_obligation_errors(
            SLUG, "beta", [{"stage": 2, "export": "Widget"}]) == []
    finally:
        map_path.unlink(missing_ok=True)
        for f in (draft_path(SLUG, "Alpha"), draft_path(SLUG, "Beta")):
            f.unlink(missing_ok=True)
            task_queue.draft_meta_path(SLUG, f.stem.split("-", 1)[-1]).unlink(missing_ok=True)


def test_cc_the_carrier_is_declared_not_inferred(engine_world):
    """The observability floor makes a correlation key mandatory; the plan-level duty law
    can only schedule a carrier it can READ. A strategy that spells the key alone used to
    leave that law asleep - now the schema gate sends the decision back to phase 1, where
    it is typeable, and declares the lawful silence (an ambient carrier)."""
    silent = dict(FULL_FLOOR)
    silent.pop("correlation", None)
    (settings.COMPLETE_DIR / f"execution-strategy-{SLUG}.json").write_text(json.dumps(
        {"slug": SLUG, "layers": ["domain"], "bounded_contexts": ["Alpha"],
         "surfaces": [{"name": "intake write", "kind": "http", "context": "Alpha",
                       "method": "POST", "path": "/idt/in", "operations": ["accept"]}],
         "contexts_without_inbound": [],
         "tech_stack": {"language": "Java 21"},
         "observability": silent}), encoding="utf-8")
    reason = str(ddd.validate_strategy(SLUG) or "")
    assert "states no carrier" in reason, reason[:300]
    assert "observability.correlation" in reason, reason[:300]
    _strategy(correlation={"posture": "ambient"})
    assert ddd.validate_strategy(SLUG) is None
    _strategy(correlation={"posture": "invented"})
    assert "posture must be one of" in str(ddd.validate_strategy(SLUG) or "")[:400]
    _strategy(correlation={"mechanism": "the stack's own carrier word", "posture": "ambient"})
    assert "state one carrier story" in str(ddd.validate_strategy(SLUG) or "")[:400]
    # the shape a session reaches for: the KEY itself is an object carrying the carrier inside it.
    # The gate resolves it (no whole-board halt), and one resolver means the install-duty law and
    # the typed binding see the SAME mechanism - the relaxation is coherent across every agent.
    from task_rules import correlation_declaration, correlation_mechanism

    def _obs_write(observability):
        (settings.COMPLETE_DIR / f"execution-strategy-{SLUG}.json").write_text(json.dumps(
            {"slug": SLUG, "layers": ["domain"], "bounded_contexts": ["Alpha"],
             "surfaces": [{"name": "intake write", "kind": "http", "context": "Alpha",
                           "method": "POST", "path": "/idt/in", "operations": ["accept"]}],
             "contexts_without_inbound": [],
             "tech_stack": {"language": "Java 21"},
             "observability": observability}), encoding="utf-8")

    nested = dict(FULL_FLOOR)
    nested.pop("correlation", None)
    key = str(nested.get("correlation_key") or "requestId")
    nested["correlation_key"] = {"name": key, "correlation": {"mechanism": "ctx-prop"}}
    _obs_write(nested)
    assert ddd.validate_strategy(SLUG) is None, str(ddd.validate_strategy(SLUG))[:300]
    # canonical sibling and the nested spelling resolve to ONE mechanism (no divergence):
    assert correlation_mechanism({"observability": nested}) == "ctx-prop"
    assert correlation_declaration({"correlation_key": "requestId",
                                    "correlation": {"mechanism": "ctx-prop"}}) == \
        ("requestId", {"mechanism": "ctx-prop"})
    # and a key-object with NO carrier is STILL refused - the relaxation accepts a placement,
    # it never invents the promise: this is the exact fiction-class the rule was written for.
    bare = dict(nested)
    bare["correlation_key"] = {"name": key}
    _obs_write(bare)
    assert "states no carrier" in str(ddd.validate_strategy(SLUG) or ""), "relaxation too wide"


def test_ci_the_install_join_matches_the_token_a_statement_names(engine_world):
    """The duty law joins a tabled install token against the strategy's carrier STATEMENT by
    containment. Demanding equality asks a session to type a whole sentence into a vocabulary
    field - a refusal it cannot lawfully answer, which is the stall shape; a plan that installs
    nothing the statement names is still refused, so the teeth stand."""
    _strategy(correlation={"mechanism": "an inbound filter adopts the id into the async "
                                       "context; context-propagation carries it into logs"})
    unit = _code("T2-950", "Wiring", "com.idt.wiring", floor=True,
                 intent="Wiring installs the carrier and boots the context.")
    unit["layer"] = "application"
    refused = str(tasks_mod.plan_consistency([unit], {unit["id"]: unit}))
    assert "INSTALLS the mechanism" in refused, refused[:300]
    installed = json.loads(json.dumps(unit))
    installed["ast_hints"]["installs"] = ["context-propagation"]
    joined = str(tasks_mod.plan_consistency([installed], {installed["id"]: installed}))
    assert "INSTALLS the mechanism" not in joined, joined[:300]
    unrelated = json.loads(json.dumps(unit))
    unrelated["ast_hints"]["installs"] = ["something-else"]
    assert "INSTALLS the mechanism" in str(
        tasks_mod.plan_consistency([unrelated], {unrelated["id"]: unrelated}))
    # the shape the remedy itself suggests: TOKEN + annotation after a delimiter. An
    # entry typed this way is the join's leading-token case - a refusal of it is a
    # stall no compliant session can answer (the verdict and the join must agree).
    annotated = json.loads(json.dumps(unit))
    annotated["ast_hints"]["installs"] = [
        "context-propagation: the dependency wired once at boot, plus its activation call"]
    joined_ann = str(tasks_mod.plan_consistency([annotated], {annotated["id"]: annotated}))
    assert "INSTALLS the mechanism" not in joined_ann, joined_ann[:300]
    decoy = json.loads(json.dumps(unit))
    decoy["ast_hints"]["installs"] = ["something-else: the same annotated shape"]
    assert "INSTALLS the mechanism" in str(
        tasks_mod.plan_consistency([decoy], {decoy["id"]: decoy}))


# ----------------------------------------------------------- the wiring never cycles ----
def test_pr_adoption_counts_applications_not_directories(engine_world):
    """A root is refused to a run only for the trees it does not own, and a directory owns
    nothing until it BUILDS: a generator's scratch tree beside the real project is a
    filesystem fact, not a second application. Refusing one blocks a run that owns its whole
    tree (the brief fails every tick, the role claims and releases, and the board only looks
    idle), while a marker-bearing stranger must still be named and refused."""
    import shutil
    import tempfile
    import stacks
    from pathlib import Path
    import workspace
    marker = stacks.BUILD_MARKERS[0]
    base = Path(tempfile.mkdtemp(prefix="gauntlet-root-"))
    try:
        projects = base / "projects"
        owned = projects / "alpha"
        scratch = projects / "generator-scratch"
        stranger = projects / "beta"
        for folder in (owned, stranger):
            folder.mkdir(parents=True)
            (folder / marker).write_text("x", encoding="utf-8")
        scratch.mkdir(parents=True)
        (scratch / "notes.txt").write_text("not an application", encoding="utf-8")
        conflict = workspace.root_adoption_conflict(base, {"alpha"})
        assert conflict and "beta" in conflict, conflict
        assert "generator-scratch" not in str(conflict), conflict
        (stranger / marker).unlink()                 # no marker where it stands any more
        assert workspace.root_adoption_conflict(base, {"alpha"}) is None
        assert workspace.root_adoption_conflict(projects / "absent", {"alpha"}) is None
    finally:
        shutil.rmtree(base, ignore_errors=True)


def test_pf_the_floor_is_gated_before_anything_bills(engine_world):
    """A floor surface written under a near-miss name, or a step log nobody counts, is a fact of
    the strategy document alone. Refused at the batch it billed repair rounds no planner session
    could answer (the schema is phase 1's) and parked the domain; one body now gates it before the
    wave drafts, and the batch tier calls the SAME body so its teeth survive."""
    near = json.loads(json.dumps(FULL_FLOOR))
    near["audit"] = near.pop("audit_trail")
    _strategy(floor=near)
    gaps = plan_obligations.strategy_floor(SLUG)
    assert "audit_trail" in gaps, gaps
    assert not plan_obligations.strategy_ready(SLUG)
    blockers = " | ".join(plan_obligations.planner_blockers(SLUG))
    assert "observability floor incomplete" in blockers, blockers[:300]
    assert "agent-strategy-architect.py" in blockers, blockers[:300]
    # the batch law reads the same body: the identical floor still refuses a staged batch
    unit = _code("T2-956", "Floored", "com.idt.floored", floor=True,
                 intent="Floored crosses the declared boundary.")
    unit["layer"] = "application"
    batch_lines = plan_laws._steplog_claim_errors([unit], {unit["id"]: unit})
    assert any("audit_trail" in str(line) for line in batch_lines), batch_lines
    # second leg: an uncounted step log is refused by name, and the declared exemption releases it
    unpaired = json.loads(json.dumps(FULL_FLOOR))
    unpaired["step_logs"] = ["widget flushed to the sink"]
    _strategy(floor=unpaired)
    assert "widget flushed to the sink" in plan_obligations.strategy_floor(SLUG)
    exempt = json.loads(json.dumps(unpaired))
    exempt["uncounted_steps"] = ["widget flushed to the sink"]
    _strategy(floor=exempt)
    assert plan_obligations.strategy_floor(SLUG) == "", plan_obligations.strategy_floor(SLUG)
    # the lawful floor opens the gate again
    _strategy()
    assert plan_obligations.strategy_floor(SLUG) == ""
    assert plan_obligations.strategy_ready(SLUG)


def test_pw_guard_visibility_discloses_a_closing_edge_it_cannot_take(engine_world):
    """The guard-chain wire turns a pin into a scheduling edge. A producer that already runs
    downstream of the surface would turn that edge into a cycle - and a cycle written by
    Python is a refusal no repair round can answer, because the next batch writes it again.
    Such a pair is DISCLOSED; every other product of the guard keeps being closed."""
    _strategy()
    surface = _code("T2-950", "Entry", "com.idt.entry",
                    intent="Entry answers the request the guard stands in front of.",
                    hints=_hints("com.idt.entry", routes=[{"method": "POST", "path": "/idt/in",
                                                           "duty": "serves"}]))
    guard = _code("T2-951", "Gate", "com.idt.gate",
                  intent="Gate cites the inbound address and delegates to its collaborators.",
                  hints=_hints("com.idt.gate",
                               routes=[{"method": "POST", "path": "/idt/in", "duty": "uses"}],
                               dependencies=[{"type": "Manager", "task_id": "T2-952"},
                                             {"type": "Helper", "task_id": "T2-953"}]))
    manager = _code("T2-952", "Manager", "com.idt.manager", deps=("T2-950",))
    helper = _code("T2-953", "Helper", "com.idt.helper")
    batch = [surface, guard, manager, helper]
    notes = plan_wiring._wire_guard_visibility(batch, {r["id"]: r for r in batch})
    assert "T2-953" in [str(d) for d in surface["dependsOn"]], notes
    assert "T2-952" not in [str(d) for d in surface["dependsOn"]], notes
    assert any("Manager" in n and "cycle" in n for n in notes), notes
    assert not any("Manager" in n and "dependsOn +=" in n for n in notes), notes
    # the disclosed pair is the one the plan must order; the chain itself stays closed, so
    # the same pass on the corrected order lands the edge instead of reporting it
    fixed = json.loads(json.dumps(batch))
    next(r for r in fixed if r["id"] == "T2-952")["dependsOn"] = ["T0-940"]
    notes = plan_wiring._wire_guard_visibility(fixed, {r["id"]: r for r in fixed})
    edge = next(r for r in fixed if r["id"] == "T2-950")
    assert "T2-952" in [str(d) for d in edge["dependsOn"]], notes
