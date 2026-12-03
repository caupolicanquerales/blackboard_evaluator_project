"""Gauntlet: skill-script contracts (writer schema + runner grammar).

Fixtures distilled from real incidents. Rule of the repo: any change to a skill
script or orchestrator must ship with a case here. Engine-side decisions are
tested in the pytest layer modules (test_plan_gates / test_tdd_attribution /
test_ledger_and_waves); the weaver's own grammar lives in its JUnit
suite (run with ./mvnw test in ast_weaver_tools/ast_weaver_java).

Language neutrality contract: THIS file is the only place compiler output text
may appear - it tests the tool that owns syntax. Nothing here is imported by
the witness tree.
"""
import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CHECKS = []


def check(name, cond, detail=""):
    CHECKS.append((name, bool(cond)))
    if cond:
        print(" PASS " + name)
        return
    _fr = sys._getframe(1)   # the call site: a red line says where to look
    print(f" FAIL {name} [{Path(_fr.f_code.co_filename).name}:{_fr.f_lineno}]"
          f"  [{detail}]")


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module



def run_suite(base=None):
    """The suite body, verbatim. As a module-scope script it ended in sys.exit(),
    so a pytest collection of this file would EXECUTE the suite and terminate the
    runner process; wrapped, it is one ordinary test item and still a script."""
    writer = load_module(REPO / ".opencode/skills/read-write-file-ddd/writer-coder-changes/write-coder-changes.py", "writer")
    runner = load_module(REPO / ".opencode/skills/tester-framework/run-test-tool.py", "runner")

    # --- 1. Writer schema: accepts the shapes, REFUSES the unknown ---------------

    VALID = {"id": "T2-001", "project": "p", "targetFile": "src/main/java/x/Box.java",
         "export": "com.x.Box<T>", "method": "open", "language": "java", "framework": "java",
         "skill": "some-skill", "signature": "open(String s)", "returns": "Box<T>",
         "body": "return null;", "imports": ["java.util.Objects"], "missing": [],
         "kind": "class", "members": ["private final T seed;"],
         "implements": ["NotificationGateway"], "extends": ""}

    check("W1 valid supertypes/generics payload accepted", writer.validate(VALID, "T2-001") == [],
      str(writer.validate(VALID, "T2-001")))
    check("W2 unknown key refused loudly with schema",
      any("unknown payload key" in e and "superTypes" in e
          for e in writer.validate({**VALID, "superTypes": ["A"]}, "T2-001")))
    check("W3 implements as string refused (was silently dropped at the weaver)",
      any("implements must be an array" in e
          for e in writer.validate({**VALID, "implements": "NotificationGateway"}, "T2-001")))
    check("W4 implements blank entry refused",
      any("implements must be an array" in e
          for e in writer.validate({**VALID, "implements": [" "]}, "T2-001")))
    check("W5 extends non-string refused",
      any("extends must be a string" in e
          for e in writer.validate({**VALID, "extends": 7}, "T2-001")))
    check("W6 empty body without members refused",
      any("body must not be empty" in e
          for e in writer.validate({**VALID, "body": "", "members": []}, "T2-001")))
    check("W7 id mismatch refused", any("does not match" in e for e in writer.validate(VALID, "T2-999")))


    _own_base = base is None
    base = Path(tempfile.mkdtemp(prefix="gauntlet-skill-")) if _own_base else Path(base)
    root = base / "root"; root.mkdir(parents=True, exist_ok=True)
    payload_file = root / "in.json"
    payload_file.write_text(json.dumps(VALID))
    good = subprocess.run([sys.executable, str(REPO / ".opencode/skills/read-write-file-ddd/writer-coder-changes/write-coder-changes.py"),
                           "--root", str(root), "--task-id", "T2-001", "--input", str(payload_file)],
                          capture_output=True, text=True)
    check("W8 end-to-end write exits 0", good.returncode == 0, good.stdout)
    bad = json.loads(json.dumps(VALID)); bad["targetFile"] = ""
    payload_file.write_text(json.dumps(bad))
    rejected = subprocess.run([sys.executable, str(REPO / ".opencode/skills/read-write-file-ddd/writer-coder-changes/write-coder-changes.py"),
                               "--root", str(root), "--task-id", "T2-001", "--input", str(payload_file)],
                              capture_output=True, text=True)
    check("W9 schema violation exits 1, writes nothing new", rejected.returncode == 1, rejected.stdout)
    payload_file.write_text(json.dumps(VALID))
    exists = subprocess.run([sys.executable, str(REPO / ".opencode/skills/read-write-file-ddd/writer-coder-changes/write-coder-changes.py"),
                             "--root", str(root), "--task-id", "T2-001", "--input", str(payload_file)],
                            capture_output=True, text=True)
    check("W10 existing payload without --retry exits 2 (no silent overwrite)", exists.returncode == 2, exists.stdout)

    # W11-W14: table-drift guard (live 2026-11-12: `String headerName()` pinned as
    # instance, coder shipped a STATIC impostor - this unit's own test compiled, the
    # sibling frozen test that STUBS the member failed for every payload, forever).
    def writer_run(task_id, payload, retry=False):
        pf = root / f"{task_id}-in.json"
        pf.write_text(json.dumps(payload))
        cmd = [sys.executable, str(REPO / ".opencode/skills/read-write-file-ddd/writer-coder-changes/write-coder-changes.py"),
               "--root", str(root), "--task-id", task_id, "--input", str(pf)]
        if retry:
            cmd.append("--retry")
        return subprocess.run(cmd, capture_output=True, text=True)

    def with_table(sig):
        (root / "blackboard" / "queue").mkdir(parents=True, exist_ok=True)
        (root / "blackboard" / "queue" / f"{DRIFT_ID}-p.json").write_text(json.dumps(
            {"id": DRIFT_ID, "stage": 2, "project": "p", "path": "src/main/java/x/Box.java",
             "export": "Box", "targetAgent": "agent-coder", "dependsOn": [], "kind": "code",
             "layer": "domain", "feature": None, "intent": "x",
             "ast_hints": {"package": "x", "implements": [], "dependencies": [],
                           "methods": [{"signature": sig, "returns": "Box<T>"}]}}))

    DRIFT_ID = "T2-902"
    drift_payload = {**VALID, "id": DRIFT_ID}
    with_table("open(String s)")
    static_drift = writer_run(DRIFT_ID, {**drift_payload, "signature": "static Box<T> open(String s)"})
    check("W11 STATIC impostor against an instance table entry refused in-session",
          static_drift.returncode == 1 and "signature drift" in static_drift.stdout, static_drift.stdout[:150])
    instance_ok = writer_run(DRIFT_ID, drift_payload)
    check("W12 table-matching instance payload accepted", instance_ok.returncode == 0, instance_ok.stdout[:150])
    with_table("static Box<T> open(String s)")
    static_ok = writer_run(DRIFT_ID, {**drift_payload, "signature": "static Box<T> open(String s)"}, retry=True)
    check("W13 static payload accepted when the table pins static (no over-block)",
          static_ok.returncode == 0, static_ok.stdout[:150])
    members_drift = writer_run(DRIFT_ID, {**drift_payload, "signature": "static Box<T> open(String s)",
                                          "members": ["Box<T> open(String s) { return null; }"]}, retry=True)
    check("W14 members[] entry drifting from a static table binding refused",
          members_drift.returncode == 1 and "drift" in members_drift.stdout, members_drift.stdout[:150])
    no_table = writer_run("T2-903", {**VALID, "id": "T2-903"})
    check("W15 legacy board (no task record) unaffected: guard inert, payload lands",
          no_table.returncode == 0, no_table.stdout[:150])

    # --- 2. Runner grammar: every toolchain phrasing -> one normalized field -----

    def demands_of(output):
        return runner.parse(output)[5]


    def mocks_of(output):
        return runner.parse(output)[8]


    # Mockito sealed/final mock gap -> normalized `mock_impossible` simple type name.
    # The engine attributes such a red to whoever CLOSED the type, never to the mocking
    # unit whose frozen test it cannot edit (2026-11-16: sealed event interface died 7 of
    # a consumer's tests and its own unit was charged for a foreign file).
    _m_sealed = mocks_of(
        "org.mockito.exceptions.base.MockitoException: \n"
        "Mockito cannot mock this class: interface com.x.TelemetryIngestionEvent.\n"
        "Sealed interfaces or abstract classes can't be mocked.\n")
    check("R-mock: 'Mockito cannot mock this class: interface X' normalizes to [X]",
          _m_sealed == ["TelemetryIngestionEvent"], str(_m_sealed))

    # javac: symbol/method + location/class pair, with and without the [ERROR] prefix
    # (Maven's logger wraps some detail lines and not others - one incident each way).
    BOX = root / "Consumer.java"
    BOX.write_text("class Consumer {\n    void use(Channel c) { c.compute(new Object()); }\n}\n")
    JAVAC = (f"[ERROR] {BOX}:[2,30] cannot find symbol\n"
             f"  symbol:   method compute(java.lang.Object)\n"
             f"  location: class com.x.Channel<java.lang.Integer>\n")
    dem = demands_of(JAVAC)
    check("G1 javac method demand normalized (owner = receiver class, generics stripped)",
          dem and dem[0]["owner"] == "Channel" and dem[0]["kind"] == "method"
          and dem[0]["member"].startswith("compute("), str(dem))
    check("G2 demand carries the quoted failing call as context",
          dem and "c.compute" in str(dem[0].get("context", "")), str(dem))
    check("G3 prefixed detail lines parse like bare ones",
          len(demands_of("[ERROR] x/Foo.java:[1,1] cannot find symbol\n"
                         "[ERROR]   symbol:   method compute(java.lang.Object)\n"
                         "[ERROR]   location: class com.x.Channel\n")) == 1)

    dem_var = demands_of("[ERROR] x/Foo.java:[5,9] cannot find symbol\n"
                         "  symbol:   method publish(com.x.Event)\n"
                         "  location: variable streamPublications of type com.x.Channel<com.x.Event>\n")
    check("G4 'location: variable v of type T' names T as owner",
          dem_var and dem_var[0]["owner"] == "Channel", str(dem_var))

    dem_nested = demands_of("x/Y.java:[4,1] cannot find symbol\n"
                            "  symbol:   class Row\n"
                            "  location: class com.x.Box\n")
    check("G5 nested class demand kind preserved",
          dem_nested and dem_nested[0]["kind"] == "class" and dem_nested[0]["member"] == "Row", str(dem_nested))

    check("G6 class demands carry the located owner; nested-vs-top-level is the ENGINE's call",
          demands_of("x/Z.java:[2,1] cannot find symbol\n"
                     "  symbol:   class Ghost\n"
                     "  location: class com.x.Ghost\n")
          == [{"member": "Ghost", "owner": "Ghost", "kind": "class"}])

    check("G7 no symbol/location pair -> no demand (conversion defects attribute elsewhere)",
          demands_of("[ERROR] x/A.java:[9,3] error: incompatible types: com.x.A cannot be converted to com.x.B\n") == [])

    d8 = demands_of("x/W.java:[2,1] cannot find symbol\n"
                    "  symbol:   method compute(java.lang.Object)\n"
                    "[ERROR] x/W.java:[9,1] cannot find symbol\n"
                    "  symbol:   method other()\n"
                    "  location: class com.x.Later\n")
    check("G8 no cross-block pairing (window stops at the next error header)",
          not any("compute" in str(d["member"]) for d in d8), str(d8))

    check("G9 tsc property demand normalized",
          demands_of("src/Order.ts(7,3): error TS2339: Property 'total' does not exist on type 'Order'.")
          == [{"member": "total", "owner": "Order", "kind": "property"}])
    check("G10 python attribute demand normalized",
          demands_of("AttributeError: 'Cart' object has no attribute 'addItems'")
          == [{"member": "addItems", "owner": "Cart", "kind": "attribute"}])
    check("G11 go field/method demand normalized",
          demands_of("./a.go:5:4: x.addItems undefined (type cart.Cart has no field or method addItems)")
          == [{"member": "addItems", "owner": "Cart", "kind": "method"}])
    check("G12 duplicate blocks dedupe by (member, owner, kind)",
          len(demands_of(JAVAC + JAVAC)) == 1, str(demands_of(JAVAC + JAVAC)))

    # statuses: decisive tree-wide failures must classify so the engine can share them
    full = runner.parse("[ERROR] x/A.java:[1,1] cannot find symbol\n"
                        "  symbol:   class Ghost\n"
                        "  location: class com.x.A\n")
    check("G13 missing class -> compile_error + missing_symbols",
          runner.classify(1, full[0], full[1], full[3], full[4], "") == "compile_error"
          and "Ghost" in full[1], str(full[1]))
    check("G14 non-compile exit without evidence classifies decisively",
          runner.classify(1, False, [], [], {}, "surefire-boot error") == "error")

    # problem_kinds: the cascade-vs-structural and supertype-conflict classifications the
    # engine needs, normalized from every toolchain's phrasing HERE.
    SUP = root / "Adapter.java"
    SUP.write_text("package com.x;\npublic class Adapter implements NotificationGateway {\n"
                   "    public void send(String s) { }\n}\n")
    probs = runner.parse(f"[ERROR] {SUP}:[2,1] method does not override or implement a method "
                         "from a supertype\n", root=str(root))[6]
    check("G15 supertype problem classified with the file's declared supertypes",
          probs and probs[0]["kind"] == "supertype" and "NotificationGateway" in probs[0].get("supertypes", []),
          str(probs))
    probs_missing = runner.parse("[ERROR] a/b/Caller.java:[4,9] cannot find symbol\n"
                                 "  symbol:   class Ghost\n  location: class com.x.Caller\n",
                                 root=str(root))[6]
    check("G16 missing-symbol problem classified (cascade family) by position",
          probs_missing and probs_missing[0]["kind"] == "missing-symbol"
          and probs_missing[0]["file"] == "Caller.java", str(probs_missing))
    probs_tsc = runner.parse("src/Order.ts(7,3): error TS2420: Class 'Order' incorrectly "
                             "implements interface 'Line'.\n", root=str(root))[6]
    check("G17 tsc implements phrasing normalizes to the same kind",
          probs_tsc and probs_tsc[0]["kind"] == "supertype", str(probs_tsc))
    check("G18 a missing enum CONSTANT on a foreign type normalizes to a variable demand, and a "
          "nested type keeps its OUTER segment as the owner (the blanket `variable` exclusion hid "
          "the gap from attribution 2026-11-18 live: LATE/TELEMETRY_VALIDATED charged nobody and "
          "75 units deferred on one another), while the same variable line located in the FAILING "
          "FILE'S OWN type stays a file-internal defect, not a demand on another surface",
          {"member": "LATE", "owner": "ValidationStatus", "kind": "variable"} in demands_of(
              "[ERROR] x/IngestPacketUseCase.java:[71,99] cannot find symbol\n"
              "  symbol:   variable LATE\n"
              "  location: class com.x.ValidationStatus\n")
          and not demands_of("[ERROR] x/ValidationStatus.java:[9,12] cannot find symbol\n"
                             "  symbol:   variable LATE\n"
                             "  location: class com.x.ValidationStatus\n")
          and {"member": "TELEMETRY_VALIDATED", "owner": "TelemetryEvent.Type",
               "kind": "variable"} in demands_of(
              "[ERROR] x/IngestPacketUseCase.java:[84,99] cannot find symbol\n"
              "  symbol:   variable TELEMETRY_VALIDATED\n"
              "  location: class com.x.TelemetryEvent.Type\n"))

    # bean_demands: Spring context-boot phrasing normalizes HERE (the engine never reads it)
    beans = runner.parse(
        "[ERROR] Tests run: 3, Failures: 0, Errors: 3 -- in x.R2dbcEventLogRepositoryTest\n"
        "java.lang.IllegalStateException: Failed to load ApplicationContext\n"
        "Caused by: org.springframework.beans.factory.UnsatisfiedDependencyException: "
        "Error creating bean with name 'ingressController': Unsatisfied dependency expressed "
        "through constructor parameter 0: No qualifying bean of type "
        "'com.pulsestream.telemetry.ingestion.domain.SampleValidator' available: expected at "
        "least 1 bean which qualifies as autowire candidate. Dependency annotations: {}\n")[7]
    check("G18b context-boot bean demand normalized to simple name in bean_demands",
          beans == ["SampleValidator"], str(beans))

    # surefire CONSOLE summary style (`Class.method:line » Kind message`) must produce
    # NAMED failures: the live T2-003 pair-defect arrived as errors=3 with an EMPTY
    # message and coders iterated blind.
    console = runner.parse(
        "[ERROR] Tests run: 3, Failures: 0, Errors: 3, Skipped: 0\n"
        "[ERROR]   SampleValidatorTest.validate_sameInputTwice_isDeterministic:18 "
        "\u00bb IllegalArgument validationStatus must not be null\n")
    named = [f for f in console[3] if f["test"]]
    check("G19 console summary failure lines are named with their message",
          named and "validate_sameInputTwice" in named[0]["test"]
          and "validationStatus must not be null" in named[0]["message"], str(console[3]))

    # --- K5: the text writer accepts MULTI-document YAML (seed-002 rerun T2-001) ---
    # safe_load refused the profiled config the plan and the frozen test require;
    # the write gate must validate the exact surface Spring/SnakeYAML parse: loadAll.
    text_exec = REPO / ".opencode/skills/code-weaver-dispatcher/builders/_text_write_exec.py"
    wroot = base / "wroot"; wroot.mkdir(parents=True, exist_ok=True)
    def weave(body):
        p = wroot / "changes.json"
        p.write_text(json.dumps({"body": body, "targetFile": "src/main/resources/application.yml"}),
                     encoding="utf-8")
        r = subprocess.run([sys.executable, str(text_exec), str(p), str(wroot)],
                           capture_output=True, text=True)
        return r.returncode, r.stdout
    ok_multi, out_multi = weave("spring.application.name: x\n---\nspring:\n  config:\n"
                                "    activate:\n      on-profile: test\n  flyway:\n"
                                "    enabled: false\n")
    check("K5 multi-document YAML payload WEAVES (profiled config was 'not parseable', "
          "making a correct plan unweavable, T2-001)", out_multi.find('"status": "ok"') >= 0
          and ok_multi == 0, out_multi.strip()[:200])
    ok_broken, out_broken = weave("a: [1, 2\n")
    check("K6 broken YAML is still refused", ok_broken == 1 and "not parseable" in out_broken,
          out_broken.strip()[:120])


    # --- P. scaffold tooling: the repin script's surefire guardrail (live 2026-11-16
    #    14:01: the stage-0 intent demanded a test-run timeout guardrail, NO sanctioned
    #    tool could add it - the generator has no option, hand-editing the pom is
    #    forbidden - so the container agent correctly refused to deliver an incomplete
    #    scaffold and the whole run died fatal on 'pom.xml was not created'. The one
    #    sanctioned pom editor now carries the capability.)
    import xml.etree.ElementTree as _ET
    repin = load_module(REPO / ".opencode" / "skills" / "mcp-server-alternatives" /
                        "mcp-server-springboot" / "repin-parent.py", "repin_parent")
    POM_WITH_PLUGINS = ('<project>\n\t<build>\n\t\t<plugins>\n\t\t\t<plugin>'
                        '<artifactId>spring-boot-maven-plugin</artifactId></plugin>\n'
                        '\t\t</plugins>\n\t</build>\n</project>')
    out_p, ch_p = repin.transform(POM_WITH_PLUGINS, "3.5.16", [], surefire_timeout=300)
    _ET.fromstring(out_p)
    check("P1 the sanctioned scaffold script adds forkedProcessTimeoutInSeconds when the "
          "plan names a test-run guardrail (agents never hand-edit the pom)",
          ch_p == ["surefire forkedProcessTimeoutInSeconds=300"]
          and "<forkedProcessTimeoutInSeconds>300</forkedProcessTimeoutInSeconds>" in out_p
          and "spring-boot-maven-plugin" in out_p)
    out_p2, ch_p2 = repin.transform(out_p, "3.5.16", [], surefire_timeout=300)
    check("P2 idempotent: the guardrail is never duplicated on a re-run",
          ch_p2 == [] and out_p2 == out_p)
    POM_NO_BUILD = '<project><modelVersion>4.0.0</modelVersion></project>'
    out_p3, ch_p3 = repin.transform(POM_NO_BUILD, "3.5.16", [], surefire_timeout=120)
    _ET.fromstring(out_p3)
    check("P3 a pom without any <build> receives the full block (valid XML both ways)",
          ch_p3 and "<build><plugins>" in out_p3.replace("\n\t", "").replace("\t", "")
          or "<build>" in out_p3)
    out_p4, ch_p4 = repin.transform(POM_WITH_PLUGINS, "3.5.16", [])
    check("P4 timeout=0 keeps a plain re-pin pure (no unrequested pom edits)", ch_p4 == [])
    _POM_WITH_DEPS = ('<project><dependencies><dependency><groupId>org.springframework.boot</groupId>'
                      '<artifactId>spring-boot-starter-webflux</artifactId></dependency>'
                      '</dependencies></project>')
    out_p5, ch_p5 = repin.transform(_POM_WITH_DEPS, "3.5.16", ["spring-security-test"])
    _ET.fromstring(out_p5)
    _sec_decl = out_p5.split("<artifactId>spring-security-test</artifactId>")[0].split("<dependency>")[-1]
    _sec_after = out_p5.split("<artifactId>spring-security-test</artifactId>")[1][:90]
    check("P4b the require table carries spring-security-test as a BOM-managed test-scope entry "
          "(2026-11-18 live: the architect-tier table ordered --require for it while the script "
          "knew only test and reactor-test; the container halted honestly, and the engine's "
          "existence guard marked that halt as done)",
          "org.springframework.security" in _sec_decl and "<version>" not in _sec_decl
          and "<scope>test</scope>" in _sec_after and any("spring-security-test" in c for c in ch_p5))


    sys.path.insert(0, str(REPO / "witness"))
    import ddd  # noqa: E402
    import settings as engine_settings  # noqa: E402
    ddd_writer = load_module(REPO / ".opencode/skills/read-write-file-ddd/writer-file/scripts/writer_file.py", "ddd_writer")

    # --- Q19-Q20: the security step's inputs, proven by running the tool it is told to run.
    #     (2026-11-17) The profile first said "read the three plan files with the reader" - and the
    #     reader REFUSES an execution strategy, which carries no `schema_version`. A doc that names
    #     a command which fails on its own input does not slow the agent down: it costs the session
    #     its budget, and the phase dies reporting an unreadable board.
    import subprocess as _sp  # noqa: E402

    READER = REPO / ".opencode/skills/read-write-file-ddd/reader-file/scripts/reader_file.py"
    _TMP = REPO / "gauntlet" / "__pycache__"


    def _reader_report(payload, extra=()):
        target = _TMP / "sec-docs-reader-fixture.json"
        target.write_text(json.dumps(payload))
        done = _sp.run([sys.executable, str(READER), "--report", str(target),
                        "--expect", "any", *extra], capture_output=True, text=True,
                       cwd=str(REPO))
        return done.returncode, (done.stderr or done.stdout).strip(), done.stdout


    _rc_strategy, _msg_strategy, _ = _reader_report({"slug": "demo", "modules": [], "layers": [],
                                                     "bounded_contexts": [], "persistence": {}})
    check("Q19a the reader really does refuse a strategy file (the fact the routing rests on, "
          "asserted against the tool rather than remembered in prose)",
          _rc_strategy != 0 and "schema_version" in _msg_strategy, f"{_rc_strategy} {_msg_strategy[:90]}")
    _rc_slice, _msg_slice, _out_slice = _reader_report({
        "schema_version": "1.0", "report_type": "domain-slice",
        "metadata": {"generated_at": "2026-11-17T00:00:00-03:00", "agent": "domain-boundary-discovery"},
        "subdomain": {"name": "Demo", "type": "core", "capability": "c", "why_distinct": "w"},
        "ubiquitous_language": [{"term": "Sample", "context": "Intake", "definition": "d"}],
        "bounded_contexts": [{"name": "Intake", "responsibility": "r", "in_scope": [], "out_of_scope": [],
                              "ubiquitous_language": [], "invariants": [], "source_of_truth": [],
                              "publishes": [], "consumes": [], "actors": ["device"],
                              "external_systems": [], "confidence": "high"}],
        "assumptions": []})
    check("Q19b and it really does accept the DDD report the same profile tells the agent to "
          "read through it (a refusal test alone proves nothing about the working path) - and "
          "ACCEPTANCE PRINTS THE PAYLOAD: the taught command must return the fields the carrier "
          "orders the agent to use, exit-0-with-empty-stdout is a blind session (2026-12-02)",
          _rc_slice == 0 and '"bounded_contexts"' in _out_slice,
          f"{_rc_slice} out={len(_out_slice)}B {_msg_slice[:90]}")
    _rc_summary, _msg_summary, _out_summary = _reader_report(
        json.loads((REPO / "gauntlet" / "__pycache__" / "sec-docs-reader-fixture.json").read_text()),
        extra=("--summary",))
    check("Q19c the reader's --summary mode survives the single-slice schema (2026-12-02 live: "
          "build_summary still indexed the retired report['subdomains'] list and answered a "
          "lawful slice with a KeyError traceback - an agent's improvisation fallback must not "
          "be a crash)",
          _rc_summary == 0 and '"bounded_contexts"' in _out_summary,
          f"{_rc_summary} {_msg_summary[:120]}")
    # --- SC: the one lawful security waiver is discovery TRANSCRIBING the user, not deciding.
    _SLICE_BASE = {"schema_version": "1.0", "report_type": "domain-slice",
                   "metadata": {"generated_at": "2026-11-18T00:00:00Z",
                                "agent": "domain-boundary-discovery",
                                "source_description": "seed-002_description.md"},
                   "subdomain": {"name": "S", "type": "core", "capability": "c", "why_distinct": "w"},
                   "ubiquitous_language": [{"term": "Sample", "context": "In", "definition": "d"}],
                   "bounded_contexts": [{"name": "In", "responsibility": "r", "in_scope": [],
                                         "out_of_scope": [], "ubiquitous_language": [], "invariants": [],
                                         "source_of_truth": [], "publishes": [], "consumes": [],
                                         "actors": ["rig"], "confidence": "high"}],
                   "assumptions": []}


    def _sc(directive):
        return ddd_writer.validate_domain_slice(dict(_SLICE_BASE, security_directive=directive))


    # --- the engine's TRUTH gates, driven on PUBLIC verdicts, never on function text.
    #     (The redesign retires inspect.getsource from this suite: what matters is that
    #     a verbatim quote waives, a paraphrase refuses, an unverifiable source refuses
    #     - observable through ddd._waiver_note / ddd.ai_required / validate_security_spec.)
    import shutil as _truth_shutil
    _truth_settings = engine_settings  # settings is imported later in this file; same module
    _TRUTH_ROOT = base / "truth"; _TRUTH_ROOT.mkdir(parents=True, exist_ok=True)
    _TRUTH_SAVED = (_truth_settings.ROOT, _truth_settings.DOMAIN_DIR)
    _truth_settings.ROOT = _TRUTH_ROOT
    _truth_settings.DOMAIN_DIR = _TRUTH_ROOT / "domain"
    _truth_settings.DOMAIN_DIR.mkdir(parents=True, exist_ok=True)
    (_TRUTH_ROOT / "seed-002_description.md").write_text(
        "The nightly job reaps stale rows every hour.\n", encoding="utf-8")


    def _truth(kind, directive, slug, keep_source=True):
        # one slice on a scratch domain dir, one public engine verdict back
        slice_doc = dict(_SLICE_BASE, metadata=dict(_SLICE_BASE["metadata"]))
        if not keep_source:
            slice_doc["metadata"].pop("source_description", None)
        if directive is not None:
            slice_doc[kind] = directive
        (_truth_settings.DOMAIN_DIR / f"domain-boundary-{slug}.json").write_text(
            json.dumps(slice_doc), encoding="utf-8")
        return (ddd._waiver_note(slug) if kind == "security_directive"
                else ddd.ai_required(slug))


    check("SC1 the writer refuses a waiver it cannot verify: a one-word quote, a source other than the "
          "description, a non-boolean decision - each shape was written to the board as an unusable field "
          "in earlier designs, and the engine would have had to guess at it later",
          "at least 20 characters" in str(_sc({"required": False, "quote": "no auth",
                                               "source": "description"}))
          and "only the business description can waive" in str(
              _sc({"required": False, "quote": "this internal tool needs no authentication whatsoever",
                   "source": "assumption"}))
          and "must be a boolean" in str(_sc({"required": "no",
                                              "quote": "this internal tool needs no authentication",
                                              "source": "description"})))
    check("SC2 an absent directive is legal and means REQUIRED; a well-shaped waiver is accepted at the "
          "writer and verified against the file by the engine (the shape gate and the truth gate are "
          "different parties on purpose)",
          ddd_writer.validate_domain_slice(dict(_SLICE_BASE)) is None
          and ddd_writer.validate_domain_slice(dict(
              _SLICE_BASE, security_directive={"required": False, "source": "description",
                                               "quote": "No authentication or authorization is required."}
          )) is None
          # ...and the ENGINE's truth gate on the same shapes, judged on the returned verdict:
          # a VERBATIM quote waives; a paraphrase refuses naming the file; required=True is no
          # waiver; an unrecorded source is unverifiable and therefore no waiver either.
          and _truth("security_directive", {"required": False, "source": "description",
                                            "quote": "The nightly job reaps stale rows every hour."},
                     "wv-ok")[0] is True
          and _truth("security_directive", {"required": False, "source": "description",
                                            "quote": "The job deletes old rows nightly."}, "wv-par")[1]
          .startswith("wv-par") and "not a sentence of" in _truth(
              "security_directive", {"required": False, "source": "description",
                                     "quote": "The job deletes old rows nightly."}, "wv-par")[1]
          and _truth("security_directive", {"required": True, "source": "description",
                                            "quote": "The nightly job reaps stale rows every hour."},
                     "wv-req")[0] is False
          and "source_description" in _truth("security_directive",
                                             {"required": False, "source": "description",
                                              "quote": "The nightly job reaps stale rows every hour."},
                                             "wv-nosrc", keep_source=False)[1])
    
    def _ac(directive):
        return ddd_writer.validate_domain_slice(dict(_SLICE_BASE, ai_directive=directive))


    check("SC5 the AI trigger is the waiver's mirror and gets the same shape law at the writer: "
          "required must be TRUE (the opt-out IS the absent default - recording false buys "
          "nothing and could launder a missing quote), the quote must be a real sentence, the "
          "source must be the description; every refusal names the channel that fixes it",
          "must be true" in str(_ac({"required": False, "quote": "the service answers questions",
                                     "source": "description"}))
          and "at least 20 characters" in str(_ac({"required": True, "quote": "it has ai",
                                                   "source": "description"}))
          and "only the business description can request" in str(
              _ac({"required": True, "quote": "the service answers operator questions with text",
                   "source": "assumption"})))
    _truth_settings.ROOT, _truth_settings.DOMAIN_DIR = _TRUTH_SAVED
    _truth_shutil.rmtree(_TRUTH_ROOT, ignore_errors=True)


    # --- DOC: the structural floor of the carriers (contract-only redesign). NOTHING
    #     here reads prompt prose: .md bodies are fluid, and asserting words inside them
    #     was the brittleness this pass removes. What must hold across ANY prompt
    #     refactor is STRUCTURE: the skill folder ships a parseable SKILL.md frontmatter
    #     (name+description), and every reference schema in it is valid JSON. Agent
    #     profile structure is policed by settings.agent_profiles_problems() itself - the
    #     same preflight the launch runs. The artifact LAWS (what a spec must contain,
    #     what the board accepts) are enforced by the gates (ddd/tasks/spec_contracts)
    #     and tested by the pytest layer - never by greping English.
    import yaml as _doc_yaml

    _doc_problems = []
    for _skill in sorted((REPO / ".opencode" / "skills").glob("*/*/SKILL.md")):
        _txt = _skill.read_text(encoding="utf-8")
        if not _txt.startswith("---"):
            _doc_problems.append(f"{_skill.parent.name}: SKILL.md has no frontmatter block")
            continue
        _parts = _txt.split("---\n", 2)
        try:
            _head = _doc_yaml.safe_load(_parts[1]) if len(_parts) > 2 else None
        except Exception as _exc:  # noqa: BLE001
            _doc_problems.append(f"{_skill.parent.name}: frontmatter is not parseable YAML: {_exc}")
            continue
        if not isinstance(_head, dict) or not {"name", "description"} <= set(_head):
            _doc_problems.append(f"{_skill.parent.name}: frontmatter must be a mapping "
                                 "with name and description")
        for _ref in sorted((_skill.parent / "references").glob("*.json")):
            try:
                json.loads(_ref.read_text(encoding="utf-8"))
            except (OSError, ValueError) as _exc:
                _doc_problems.append(f"{_skill.parent.name}/{_ref.name}: reference schema is "
                                     "not valid JSON")
    check("DOC1 every skill ships a parseable SKILL.md frontmatter (name+description) and "
          "valid JSON reference schemas - structure only: rewrite any prompt you like, "
          "this stays green; corrupt one header, it stops the launch",
          not _doc_problems, "; ".join(_doc_problems)[:300])
    
    if _own_base:
        import shutil as _sh
        _sh.rmtree(base, ignore_errors=True)
    bad_names = [n for n, c in CHECKS if not c]
    print(f"\nSKILL-SCRIPTS SUITE: {len(CHECKS) - len(bad_names)}/{len(CHECKS)}")
    print("FAILED:", bad_names if bad_names else "none")
    return 1 if bad_names else 0


def test_skill_scripts(tmp_path):
    assert run_suite(tmp_path) == 0


if __name__ == "__main__":
    sys.exit(run_suite())
