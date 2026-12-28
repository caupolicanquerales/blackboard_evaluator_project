"""test_plan_gates/test_pg_plw_message.py: the PLW section - the messages the planning
wave hands its sessions carry a RUNNABLE board-CLI command (one interpreter token, the
BOARD_CLI single home).

Behaviour, not source: the section drives the real `plan_wave._plan_domain_tasks` with a
capturing fake backend on a self-seeded fixture board, and judges the messages EXACTLY
as a session would receive them. The pinned behaviour: the
prompt templates own the literal `python3 {runner}`, so a call site that passes
`f"python3 {settings.BOARD_CLI}"` renders `python3 python3 watchers/board.py --lint ...`
in the draft and repair briefs. A composition seam (call sites + template), invisible to a test that
renders a builder with its own runner argument (the CTX1 shape) - so the wave ITSELF is
driven here, stubbed only at the backend, which is where no token is billed."""
from ._shared import (
    SEC_REPO,
    json,
    settings,
    task_queue,
)


def test_plw_wave_messages_carry_runnable_commands(engine_world):
    import importlib
    import shutil
    import workspace
    from argparse import Namespace

    W = engine_world
    check = W.check
    plan_wave = importlib.import_module("plan_wave")

    # ---- the self-seeded planable world (the K9 fixture board, in-sandbox): every plan
    #      input a real wave joins - strategy, slice, map, specs, T0 queue, delivered
    #      migration - copied from the suite's own fixtures, never from the live board.
    for d in (settings.COMPLETE_DIR, settings.DOMAIN_DIR, settings.CONTEXT_MAP_DIR,
              settings.QUEUE_DIR, settings.ERROR_DIR):
        d.mkdir(parents=True, exist_ok=True)
    src = SEC_REPO / "gauntlet" / "fixtures"
    for f in src.glob("*-ai-chat-agent.json"):
        dst = (settings.COMPLETE_DIR if f.stem.startswith(
            ("execution-strategy", "security-spec", "performance-spec", "ai-spec"))
            else settings.DOMAIN_DIR if f.stem.startswith("domain-boundary")
            else settings.CONTEXT_MAP_DIR)
        shutil.copy(f, dst / f.name)
    for q in sorted(src.glob("T0-*-ai-chat-agent.json")):
        shutil.copy(q, settings.QUEUE_DIR)
    scratch = W.ROOT / "plw-scratch"
    if scratch.exists():
        shutil.rmtree(scratch)
    root_prev = workspace.snapshot_project_root()
    proj = scratch / "projects" / "ai-chat-agent" / "src" / "main" / "resources" / "db" / "migration"
    proj.mkdir(parents=True)
    (proj / "V1__create_chat_sessions.sql").write_text("-- plw fixture\n", encoding="utf-8")
    _root_prev_settings = settings.ROOT
    settings.ROOT = SEC_REPO              # the prompt builders read the real skill tree
    settings.TMP_BASE = scratch
    settings.PLAN_PARALLEL = 1
    workspace.set_project_root(scratch)
    try:
        # ---- the capturing fake: the wave's billing seam. Draft sessions deposit task
        #      arrays; repair sessions touch no byte, so the flow's OWN starvation guard
        #      ends each wave - the run is bounded and every message is recorded.
        def _unit(tid, export, deps, pin=None):
            return {"id": tid, "targetAgent": settings.STAGE_AGENTS[2], "stage": 2,
                    "dependsOn": list(deps), "path": f"src/main/java/m/{export}.java",
                    "kind": settings.STAGE_KINDS[2][0], "layer": "domain", "feature": None,
                    "export": export, "project": "ai-chat-agent",
                    "intent": f"{export} owns its state and answers through the tabled methods.",
                    "ast_hints": {"package": "com.m.plw", "implements": [],
                                  "dependencies": ([{"type": pin[0], "task_id": pin[1]}]
                                                   if pin else []),
                                  "methods": [{"signature": "go()", "returns": "void"}],
                                  "meters": [], "routes": [], "config": []}}

        class PlwBackend:
            def __init__(self, mode):
                self.mode = mode            # "guilty": claim refuses; "clean": batch refuses
                self.messages = []
                self.first_id = None

            def run_planner(self, args, slug, context, message):
                self.messages.append(("draft", message))
                path = task_queue.draft_path(slug, context)
                path.parent.mkdir(parents=True, exist_ok=True)
                tid = task_queue.next_task_id(2)
                if self.mode == "guilty":
                    path.write_text(json.dumps(
                        [_unit(tid, "Ghost", ["T9-999"])]), encoding="utf-8")
                elif self.first_id is None:
                    self.first_id = tid
                    path.write_text(json.dumps(
                        [_unit(tid, "RealUnit", ["T0-007"])]), encoding="utf-8")
                else:
                    path.write_text(json.dumps(
                        [_unit(tid, "Consumer", ["T0-007"],
                               pin=("NoSuchExport", self.first_id))]), encoding="utf-8")
                return True, ""

            def run_planner_repair(self, args, slug, message):
                self.messages.append(("repair", message))
                return True, ""

        def _lint_line_ok(msg):
            import re as _re
            if _re.search(r"python3\s+python3", msg):
                return False
            lint = [l for l in msg.splitlines() if "--lint" in l and "LINT" in l]
            return bool(lint) and all(
                _re.search(r"python3 " + _re.escape(str(settings.BOARD_CLI)) + r" --lint", l)
                and "python3 python3" not in l for l in lint)

        # ---- RUN A: a draft the per-file claim gate refuses -> the CLAIM-REPAIR seam.
        be_a = PlwBackend("guilty")
        plan_wave._plan_domain_tasks(Namespace(replan=False, parallel=1), be_a,
                                     "ai-chat-agent")
        # ---- RUN B: claimable drafts.
        be_b = PlwBackend("clean")
        plan_wave._plan_domain_tasks(Namespace(replan=False, parallel=1), be_b,
                                     "ai-chat-agent")
        all_msgs = be_a.messages + be_b.messages

        # ---- RUN C: a repair that keeps changing bytes without ever curing the draft.
        class Churning(PlwBackend):
            def run_planner_repair(self, args, slug, message):
                super().run_planner_repair(args, slug, message)
                for path in task_queue.planner_draft_dir().glob(f"{slug}-*.json"):
                    if not path.name.endswith(".draft-meta.json"):
                        path.write_text(path.read_text(encoding="utf-8") + "\n",
                                        encoding="utf-8")
                return True, ""

        task_queue.clear_drafts("ai-chat-agent")
        be_c = Churning("guilty")
        verdict_c = plan_wave._plan_domain_tasks(Namespace(replan=False, parallel=1), be_c,
                                                 "ai-chat-agent")
        task_queue.clear_drafts("ai-chat-agent")
        repairs = lambda be: sum(1 for seam, _ in be.messages if seam == "repair")
        check("PLW4 the repair ladder is bounded: an unchanged draft bills ONE repair "
              "session, an ever-changing one stops at PLANNER_REPAIR_ROUNDS",
              repairs(be_a) == 1 and repairs(be_c) == plan_wave.PLANNER_REPAIR_ROUNDS
              and not verdict_c[0], f"noop={repairs(be_a)} churn={repairs(be_c)} {verdict_c}")
        check("PLW1 every message the planning wave bills carries a RUNNABLE lint command: "
              "driving plan_wave itself (claim-refusal AND clean waves, fake backend, "
              "zero tokens) shows both LINT templates composed with the flow's own call-site "
              "value render `python3 <settings.BOARD_CLI> --lint ...` with exactly ONE "
              "interpreter token - the doubled `python3 python3` brief "
              "cannot recur "
              "silently",
              len(be_a.messages) >= 2 and len(be_b.messages) >= 2
              and any(seam == "repair" for seam, _ in be_a.messages)
              and all(_lint_line_ok(msg) for _, msg in all_msgs),
              f"drafts={len(be_a.messages)}+{len(be_b.messages)} "
              f"first_lints={[l for _, m in all_msgs[:2] for l in m.splitlines() if '--lint' in l][:2]}")

        # ---- RUN D: a sibling anchor nothing answers refuses the batch.
        class Dangling(PlwBackend):
            def run_planner(self, args, slug, context, message):
                path = task_queue.draft_path(slug, context)
                path.parent.mkdir(parents=True, exist_ok=True)
                tid = task_queue.next_task_id(2)
                unit = _unit(tid, f"Unit{tid[3:]}", ["T0-007"])
                unit["ast_hints"]["dependencies"] = [{"type": "Missing", "context": "Nowhere"}]
                path.write_text(json.dumps([unit]), encoding="utf-8")
                return True, ""

        task_queue.clear_drafts("ai-chat-agent")
        queued_before = set(task_queue.load_index())
        be_d = Dangling("clean")
        verdict_d = plan_wave._plan_domain_tasks(Namespace(replan=False, parallel=1), be_d,
                                                 "ai-chat-agent")
        task_queue.clear_drafts("ai-chat-agent")
        check("PLW5 an unanswered sibling anchor refuses the batch: nothing is queued and "
              "the repair session is handed the line",
              not verdict_d[0] and set(task_queue.load_index()) == queued_before
              and any(seam == "repair" and "which exports no such unit" in msg
                      for seam, msg in be_d.messages), str(verdict_d)[:600])

        # ---- the watcher briefs obey the SAME single-home law (they print the queue verb).
        #      Rendered in a repo-MIRROR scratch root: build_brief resolves COMPLETE_DIR
        #      against settings.ROOT, so the whole working set moves under one ancestor.
        import importlib.util as _ilu

        def _load_brief(path, name):
            spec = _ilu.spec_from_file_location(name, path)
            mod = _ilu.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod

        mirror = W.ROOT / "plw-mirror"
        for d in ("complete", "domain", "context-map", "queue"):
            (mirror / "blackboard" / d).mkdir(parents=True, exist_ok=True)
        for f in src.glob("*-ai-chat-agent.json"):
            dst = (mirror / "blackboard" / ("complete" if f.stem.startswith(
                ("execution-strategy", "security-spec", "performance-spec", "ai-spec"))
                else "domain" if f.stem.startswith("domain-boundary") else "context-map"))
            shutil.copy(f, dst / f.name)
        for q in sorted(src.glob("T0-*-ai-chat-agent.json")):
            shutil.copy(q, mirror / "blackboard" / "queue")
        _saved = {k: getattr(settings, k) for k in
                  ("ROOT", "BLACKBOARD", "COMPLETE_DIR", "DOMAIN_DIR",
                   "CONTEXT_MAP_DIR", "QUEUE_DIR")}
        settings.ROOT = mirror
        settings.BLACKBOARD = mirror / "blackboard"
        settings.COMPLETE_DIR = settings.BLACKBOARD / "complete"
        settings.DOMAIN_DIR = settings.BLACKBOARD / "domain"
        settings.CONTEXT_MAP_DIR = settings.BLACKBOARD / "context-map"
        settings.QUEUE_DIR = settings.BLACKBOARD / "queue"
        try:
            strat = _load_brief(SEC_REPO / "watchers" / "agent-strategy-architect.py",
                                "plw_strat")
            dbrief = strat.build_brief(scratch, settings.BOARD_CLI)
            dbl = [l for l in dbrief.splitlines() if "board.py --emit" in l]
            check("PLW2 the strategy brief's QUEUE verb renders from settings.BOARD_CLI with "
                  "one interpreter token too (the emitted-command single home: a restated path "
                  "literal or a prefixed runner is the same 9f59b00 drift class that doubled "
                  "the planner lint line)",
                  len(dbl) == 1 and dbl[0].startswith("QUEUE: python3 ")
                  and "python3 python3" not in dbrief
                  and str(settings.BOARD_CLI) in dbl[0],
                  f"emit-lines={dbl}")
            ddb = _load_brief(SEC_REPO / "watchers" / "agent-database-architect.py", "plw_db")
            dline = [l for l in ddb.build_brief("ai-chat-agent", settings.BOARD_CLI).splitlines()
                     if "board.py --emit" in l]
            check("PLW3 the database brief carries the same queue verb from the same single "
                  "home (one law, one shape, every writer-CLI brief)",
                  len(dline) == 1 and "python3 python3" not in "".join(dline)
                  and str(settings.BOARD_CLI) in dline[0],
                  f"emit-lines={dline}")
        finally:
            for k, v in _saved.items():
                setattr(settings, k, v)
    finally:
        workspace.restore_project_root(root_prev)
        settings.ROOT = _root_prev_settings
        for f in (SEC_REPO / "gauntlet" / "fixtures").glob("*-ai-chat-agent.json"):
            for d in (settings.COMPLETE_DIR, settings.DOMAIN_DIR, settings.CONTEXT_MAP_DIR):
                t = d / f.name
                if t.is_file():
                    t.unlink()
        for q in (SEC_REPO / "gauntlet" / "fixtures").glob("T0-*-ai-chat-agent.json"):
            t = settings.QUEUE_DIR / q.name
            if t.is_file():
                t.unlink()
        shutil.rmtree(scratch, ignore_errors=True)
        shutil.rmtree(W.ROOT / "plw-mirror", ignore_errors=True)
