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
