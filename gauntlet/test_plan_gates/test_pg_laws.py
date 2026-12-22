"""test_plan_gates/test_pg_laws.py: sections test_layer_law_is_plan_declared, test_conventions_follow_the_seed_declaration (source order = the chain; the folder is the module)."""
from ._shared import (
    gtask,
    json,
    tasks_mod,
)


# --- LAW: the layer vocabulary belongs to the PLAN, not the engine ------------
def test_layer_law_is_plan_declared(engine_world):
    """Process-strict, structure-permissive: the emit gate no longer owns an
    architectural vocabulary. A task's layer must be a name the plan's own strategy
    declares - a kernel/plugins seed passes untouched, a task citing a layer the plan
    never declared is refused (that IS a process break: the board would carry units
    no module layout can host). Legacy plans that declare no `layers` keep the
    historical default set (backward-compatible, never silently widened)."""
    W = engine_world
    check = W.check
    s = W.settings
    s.COMPLETE_DIR.mkdir(parents=True, exist_ok=True)
    (s.COMPLETE_DIR / "execution-strategy-layq.json").write_text(json.dumps({
        "slug": "layq",
        "layers": ["kernel", "plugins", "edge"],
        "tech_stack": {"language": "java"},
    }), encoding="utf-8")

    def unit(tid, layer, project):
        t = gtask(tid, "Box" + layer[:2].upper() + project[-1:], 2, deps=(), project=project)
        t["layer"] = layer
        t["ast_hints"] = {"package": "com.demo.ing", "implements": [], "dependencies": [],
                          "methods": [{"signature": "go()", "returns": "void"}]}
        t["path"] = "src/main/java/com/demo/ing/" + t["path"].rsplit("/", 1)[-1]
        return t

    ok = tasks_mod.validate(unit("T2-780", "kernel", "layq"), {}, planning=True)
    flat_ok = tasks_mod.validate(unit("T2-781", "plugins", "layq"), {}, planning=True)
    bad = str(tasks_mod.validate(unit("T2-782", "domain", "layq"), {}, planning=True) or "")
    legacy = tasks_mod.validate(unit("T2-783", "domain", "layz"), {}, planning=True)
    legacy_bad = str(tasks_mod.validate(unit("T2-784", "kappa", "layz"), {}, planning=True) or "")
    check("LAY1 a layer the strategy declares is ACCEPTED even when it names no "
          "hexagon word (kernel/plugins - the seed owns the architecture)",
          ok is None and flat_ok is None, f"{ok} {flat_ok}")
    check("LAY2 a layer the plan never declares is REFUSED naming the declared set "
          "(self-consistency, not convention)",
          "not declared by this plan" in bad and "kernel" in bad, bad[:180])
    check("LAY3 a strategy that declares no layers keeps the historical default set "
          "(legacy boards stay emittable) while unknown words still refuse",
          legacy is None and "not declared" in legacy_bad, f"{legacy} {legacy_bad[:120]}")
    for f in ("execution-strategy-layq.json",):
        (s.COMPLETE_DIR / f).unlink(missing_ok=True)


# --- LAW: stack conventions are seed-scoped or claim-triggered, never global ---
def test_conventions_follow_the_seed_declaration(engine_world):
    """The treadmill-killer property, stated once: a rule keyed to a STACK may only
    fire when the PLAN declares that stack (language-keyed maps skip unknown/other
    languages), and a rule keyed to a CLAIM may fire for any stack because it grades
    the unit's own words (a 'INSERT INTO' intent demands an un-mocked store in
    Python as much as in Java). A seed is never blocked by a convention it never
    chose."""
    W = engine_world
    check = W.check
    s = W.settings
    s.COMPLETE_DIR.mkdir(parents=True, exist_ok=True)
    (s.COMPLETE_DIR / "execution-strategy-pyq.json").write_text(json.dumps({
        "slug": "pyq",
        "layers": ["api", "models"],
        "tech_stack": {"language": "python (fastapi)"},
        "surfaces": [{"name": "health", "protocol": "http"}],
    }), encoding="utf-8")

    def unit(tid, layer, project, intent, path):
        t = gtask(tid, "BoxQ", 2, deps=(), project=project, intent=intent)
        t["layer"] = layer
        t["path"] = path
        t["ast_hints"] = {"package": "app." + layer, "implements": [], "dependencies": [],
                          "methods": [{"signature": "go()", "returns": "None"}]}
        return t

    flat = tasks_mod.validate(unit("T2-790", "api", "pyq", "pins the surface",
                                   "app/api/health.py"), {}, planning=True)
    reserved_java_only = tasks_mod.validate(
        unit("T2-791", "api", "pyq", "handler holds class-style state",
             "app/api/interface/health.py"), {}, planning=True)
    claim_fired = tasks_mod.plan_consistency(
        [unit("T2-792", "models", "pyq",
              "persists via INSERT INTO orders directly", "app/models/orders.py"),
         gtask("T1-792", "OrdersTest", 1, project="pyq",
               path="app/models/orders_test.py", intent="Mocks the database client "
               "and asserts the INSERT call shape")], {})
    check("CON1 a python plan emits under ITS OWN layer words and flat paths - no "
          "java tuple, no java layout assumption blocks it", flat is None, str(flat)[:160])
    check("CON2 the java reserved-segment law SKIPS the python plan (language-keyed "
          "maps are seed-scoped: 'interface' is a java keyword, not a python crime)",
          reserved_java_only is None, str(reserved_java_only)[:200])
    check("CON3 the claim-triggered honesty rule still fires for ANY stack (a DML "
          "intent with a mocked store is the same defect in every language) - the "
          "gate grades promises, not conventions",
          bool(claim_fired) and any("substrate" in str(e).lower() or "mock" in str(e).lower()
                                    for e in claim_fired), str(claim_fired)[:220])
    (s.COMPLETE_DIR / "execution-strategy-pyq.json").unlink()
