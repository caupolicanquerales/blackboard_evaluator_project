# --- W11: the tester's incomplete-pair heal - a red pair is TWO artifacts (the file and
#         the engine-verified record), and an interrupted session leaves it half-written in
#         either direction. A legitimate red test fails on exactly the symbols its unit
#         never emitted, so an orphan file (or an unverified pair) poisons the whole-tree
#         compile of every SIBLING unit: one half-pair cascades quarantine across the domain
#         while every session keeps re-earning the same contaminated verdict. The heal is
#         judged from board facts only, touches only the paths records name, and never a
#         verified pair or a completed unit's frozen file.
import importlib as _il11

_tester11 = _il11.import_module("agent-tester").Tester()
settings.RED_PHASE_DIR.mkdir(parents=True, exist_ok=True)
_proj11 = TMP / "proj" / "ai-chat-agent"
(_proj11 / "src/test/java/x").mkdir(parents=True, exist_ok=True)
_t11 = {"id": "T1-701", "stage": 1, "project": "ai-chat-agent", "targetAgent": "agent-tester",
        "path": "src/test/java/x/AlphaTest.java", "dependsOn": [], "export": "AlphaTest",
        "kind": "test", "layer": "domain", "intent": "tests alpha"}
(settings.QUEUE_DIR / "T1-701-ai-chat-agent.json").write_text(json.dumps(_t11), encoding="utf-8")
_pair_file = _proj11 / "src/test/java/x/AlphaTest.java"
_pair_rec = settings.RED_PHASE_DIR / "T1-701.json"

# case 1: the orphan file (session died before sealing)
_pair_file.write_text("class AlphaTest { void missingSymbols() {} }", encoding="utf-8")
_tester11.before_wake()
check("W11 an unsealed test file of a QUEUED unit is dropped before any session is billed "
      "(the record itself stays - the heal edits pair artifacts, never board state)",
      not _pair_file.exists() and (settings.QUEUE_DIR / "T1-701-ai-chat-agent.json").is_file())

# case 2: an unverified record with its file - the pair was never accepted
_pair_file.write_text("class AlphaTest {}", encoding="utf-8")
_pair_rec.write_text(json.dumps({"task_id": "T1-701", "status": "compile_error",
                                 "missing_symbols": ["Alpha"]}), encoding="utf-8")
_tester11.before_wake()
check("W11b a red record the engine never verified drops WITH its file (a rejected pair "
      "is not evidence, and its file is the poison)",
      not _pair_rec.exists() and not _pair_file.exists())

# case 3: a verified pair is sealed evidence - frozen, untouched
_pair_file.write_text("class AlphaTest {}", encoding="utf-8")
_pair_rec.write_text(json.dumps({"task_id": "T1-701", "status": "compile_error",
                                 "engine_verified": True}), encoding="utf-8")
_tester11.before_wake()
check("W11c a VERIFIED sealed pair is never touched by the heal",
      _pair_rec.is_file() and _pair_file.is_file())

# case 4: a completed unit's file is a frozen contract even if its record aged out
_pair_rec.unlink()
(settings.COMPLETE_DIR / "T1-702-ai-chat-agent.json").write_text(json.dumps(
    {**_t11, "id": "T1-702", "path": "src/test/java/x/BetaTest.java"}), encoding="utf-8")
(_proj11 / "src/test/java/x/BetaTest.java").write_text("class BetaTest {}", encoding="utf-8")
_tester11.before_wake()
check("W11d a COMPLETED unit's test file is a frozen contract: the heal walks the queue "
      "only - tree files of closed units are never targets",
      (_proj11 / "src/test/java/x/BetaTest.java").is_file())

# mutation guard: the heal only bites files the records name - a foreign path survives
(_proj11 / "src/main/java/x").mkdir(parents=True, exist_ok=True)
(_proj11 / "src/main/java/x/Foreign.java").write_text("class Foreign {}", encoding="utf-8")
_pair_file.write_text("class AlphaTest {}", encoding="utf-8")
_tester11.before_wake()
check("W11e the heal drops only the path a queued record names: production sources "
      "(never a stage-1 path) survive untouched",
      (_proj11 / "src/main/java/x/Foreign.java").is_file() and not _pair_file.exists())

for _p in (_pair_file, _pair_rec, settings.QUEUE_DIR / "T1-701-ai-chat-agent.json",
           settings.COMPLETE_DIR / "T1-702-ai-chat-agent.json",
           _proj11 / "src/test/java/x/BetaTest.java", _proj11 / "src/main/java/x/Foreign.java"):
    _p.unlink(missing_ok=True)
