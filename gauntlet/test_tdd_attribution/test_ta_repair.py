"""test_tdd_attribution/test_ta_repair.py: sections test_r_import_repair, test_q_quarantine_rollback, test_s_hollow_boot (source order = the chain; the folder is the module)."""
from ._shared import (
    assembly,
    json,
    task,
    tdd_engine,
    test_gate,
    time,
)


def test_r_import_repair(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- R. import repair reads CODE, never prose ---------------------------------
    # The run6 self-inflicted tree break: a word inside a COMMENT ('// A lone late
    # sample...') resolved to a unique classpath class and the engine inserted a real
    # import into a MAIN file between gates, freezing every unit on compile_error.
    rroot = ROOT / "repairtree"
    (rroot / "src" / "main" / "java" / "x").mkdir(parents=True)
    (rroot / "src" / "test" / "java" / "x").mkdir(parents=True)
    holder = rroot / "src" / "main" / "java" / "x" / "Holder.java"
    holder.write_text("package x;\n\n// A lone late sample mentions LocalDate in prose.\n"
                      "public class Holder { String s = \"InOrder\"; }\n")
    user = rroot / "src" / "test" / "java" / "x" / "HolderTest.java"
    user.write_text("package x;\n\npublic class HolderTest { Zeta w; }\n")
    _real_ext = test_gate.external_type_index
    test_gate.external_type_index = lambda root: {"A": ("org.checker.qual.A",),
                                                  "LocalDate": ("java.time.LocalDate",),
                                                  "Zeta": ("com.ext.Zeta",)}
    try:
        test_gate.repair_test_imports(rroot)
    finally:
        test_gate.external_type_index = _real_ext
    check("R1 comment/string words never trigger import insertion (run6 tree-break pin)",
          "org.checker.qual" not in holder.read_text()
          and "java.time" not in holder.read_text()
          and "com.ext" not in holder.read_text(), holder.read_text()[:220])
    check("R2 repair still fires for a real bare use in code (no over-correction)",
          "import com.ext.Zeta;" in user.read_text(), user.read_text()[:220])


def test_q_quarantine_rollback(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    # --- Q. quarantine rollback must not hole MAIN sources (inspection 2026-11-13 F1) ---
    (ROOT / "proj" / "src" / "main" / "java" / "x").mkdir(parents=True, exist_ok=True)
    holder_m = ROOT / "proj" / "src" / "main" / "java" / "x" / "WiredHolder.java"
    holder_m.write_text("package x;\nimport x.VanishedArtifact;\n"
                        "public class WiredHolder { VanishedArtifact a; }\n")
    completed_rec = task(tid="T2-770", export="WiredHolder", deps=())
    completed_rec["path"] = "src/main/java/x/WiredHolder.java"
    (ROOT / "blackboard" / "complete" / "T2-770-p.json").write_text(json.dumps(completed_rec))
    rolled = task(tid="T2-771", export="VanishedArtifact", deps=())
    rolled["path"] = "src/main/java/x/VanishedArtifact.java"
    check("A27 rolled-back artifact NAMES the main file still importing it",
          tdd_engine._dangling_main_consumers(rolled)
          == ["src/main/java/x/WiredHolder.java"],
          str(tdd_engine._dangling_main_consumers(rolled)))
    notice_q = tdd_engine._surface_rollback_hole(rolled)
    tdd_engine.task_queue.apply_reopen_requests(2)     # the owner's watcher consumes the request
    check("A28 the rollback REOPENS the completed consumer's owner (hole becomes adjudicated)",
          "T2-770" in notice_q and (ROOT / "blackboard" / "queue" / "T2-770-p.json").is_file(),
          notice_q)
    holder_m.unlink()
    (ROOT / "blackboard" / "queue" / "T2-770-p.json").unlink(missing_ok=True)


def test_s_hollow_boot(engine_world):
    W = engine_world
    ROOT = W.ROOT
    check = W.check
    svc = ROOT / "svc" / "hollow-demo"
    (svc / "src" / "main" / "java" / "com" / "a").mkdir(parents=True)
    (svc / "src" / "main" / "java" / "com" / "z").mkdir(parents=True)
    (svc / "src" / "test" / "java" / "com" / "a").mkdir(parents=True)
    (svc / "pom.xml").write_text("<project><artifactId>hollow-demo</artifactId></project>")
    (svc / "src" / "test" / "java" / "com" / "a" / "AppTests.java").write_text(
        "package com.a;\n@SpringBootTest\nclass AppTests {\n  void entryRoundTrip() { WebTestClient client = null; client = null; }\n}\n")
    app = svc / "src" / "main" / "java" / "com" / "a" / "App.java"
    app.write_text("package com.a;\n@SpringBootApplication\npublic class App {\n"
                   "  public static void main(String[] a) {}\n}\n")
    (svc / "src" / "main" / "java" / "com" / "z" / "Svc.java").write_text(
        "package com.z;\npublic class Svc {}\n")
    def hollow_problems():
        contract = assembly.detect(svc)
        return [p for p in (contract or {}).get("problems", []) if "cannot see" in p]
    def hollow_problems_all():
        contract = assembly.detect(svc)
        return list((contract or {}).get("problems", []))
    check("S1 assembly gate refuses a composition root that cannot see the code packages "
          "(green boot over an empty context is not boot, seed-002 F3)",
          bool(hollow_problems()), str(assembly.detect(svc)["problems"]))
    app.write_text('package com.a;\n@SpringBootApplication(scanBasePackages = "com")\n'
                   "public class App {\n  public static void main(String[] a) {}\n}\n")
    check("S2 the same tree accepted once the entry DECLARES scan coverage",
          not hollow_problems(), str(hollow_problems()))
    app.write_text("package com.a;\n@SpringBootApplication\npublic class App {\n"
                   "  public static void main(String[] a) {}\n}\n")
    (svc / "src" / "main" / "java" / "com" / "z" / "Svc.java").write_text(
        "package com.a.deep;\npublic class Svc {}\n")
    check("S3 same tree accepted when every package sits under the entry root",
          not hollow_problems(), str(hollow_problems()))
    # S4/S5 pin the 13:45 live class: scanBasePackages fixed the MAIN visibility but two
    # slice units stayed red forever - package-upwards discovery ignores the marker.
    (svc / "src" / "test" / "java" / "com" / "other").mkdir(parents=True)
    (svc / "src" / "test" / "java" / "com" / "other" / "SliceCheckTest.java").write_text(
        "package com.other;\n@SpringBootTest\nclass SliceCheckTest {}\n")
    app.write_text('package com.a;\n@SpringBootApplication(scanBasePackages = "com")\n'
                   "public class App {\n  public static void main(String[] a) {}\n}\n")
    check("S4 a declared scan marker does NOT waive @SpringBootTest package-upwards discovery "
          "(the exact 13:45 hollow-fix the gate accepted)",
          any("UPWARDS" in p for p in hollow_problems_all()), str(hollow_problems_all()))
    app.write_text("package com;\n@SpringBootApplication\npublic class App {\n"
                   "  public static void main(String[] a) {}\n}\n")
    check("S5 moving the composition root to the shared package ancestor waives both halves",
          not hollow_problems_all(), str(hollow_problems_all()))
