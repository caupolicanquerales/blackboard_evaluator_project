#!/usr/bin/env python3
"""tool-ast-extractor - obligation: a valid engine-stamped red record whose AST contract is missing or stale.

A deterministic tool watcher (see `_tool_agent.py`; no LLM, no profile). Wake: `red-phase/<T1>.json`
is executed, engine-verified and sealed (`test_sha256`), AND `ast-context/<T1>.json` is missing or
its `inputs_sha` = sha256(test || red record || production file || extractor jar) no longer matches.
Claim `tool-ast-extractor.<T1>`; work: `ast-dispatcher.py` (the extractor jar, or the contract derived
from the test); output: `ast-context/<T1>.json` stamped with `inputs_sha`, or a typed
`ast-context/<T1>.error.json`. Two attempts at most (an identical rerun cannot differ; the second
covers an infrastructure flake). agent-coder wakes only on `tdd_stage2.ast_context_valid(T1)`.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib  # noqa: E402
import dispatchers  # noqa: E402
import settings  # noqa: E402
import task_queue  # noqa: E402
import tdd_stage2  # noqa: E402
from _tool_agent import ToolAgent  # noqa: E402


class AstExtractor(ToolAgent):
    role = "tool-ast-extractor"
    tool = "ast-extractor"
    timeout = settings.AST_DISPATCH_TIMEOUT
    max_attempts = 2

    def _t1(self, key):
        return task_queue.load_index(include_error=True).get(key)

    def keys(self):
        out = []
        folder = settings.RED_PHASE_DIR
        for file in sorted(folder.glob("T1-*.json")) if folder.is_dir() else []:
            if tdd_stage2.red_record_valid(file.stem) and self._t1(file.stem):
                out.append(file.stem)
        return out

    def obligation(self, key):
        if tdd_stage2.ast_context_valid(key):
            return None
        return (f"{key}: ast-context is missing or stale for the current test, red record, "
                "production file and extractor jar")

    def facts(self, key):
        task = self._t1(key)
        return {"inputs": tdd_stage2.ast_inputs_sha(task) if task else "absent"}

    def blockers(self, key):
        error = tdd_stage2._read_json(settings.AST_CONTEXT_DIR / f"{key}.error.json")
        if error and error.get("inputs_sha") == self.facts(key)["inputs"]:
            return [f"{key} extractor {error.get('kind')}: {str(error.get('reason'))[:200]}"]
        return ()

    def run_inputs(self, key):
        task = self._t1(key)
        return {"input_sha": (tdd_stage2.ast_inputs_sha(task) or "")[:16] if task else None,
                "tool_sha": tdd_stage2.tool_sha("ast")}

    def run_tool(self, key):
        task = self._t1(key)
        if task is None:
            return False, f"{key} has no task record"
        context = settings.AST_CONTEXT_DIR / f"{key}.json"
        error_file = settings.AST_CONTEXT_DIR / f"{key}.error.json"
        settings.AST_CONTEXT_DIR.mkdir(parents=True, exist_ok=True)
        inputs = tdd_stage2.ast_inputs_sha(task)
        context.unlink(missing_ok=True)          # a stale contract must never outlive its inputs
        ran = dispatchers.run_ast_dispatcher(task)
        status, detail = dispatchers.LAST_AST_DISPATCH.get(key, ("", ""))
        if ran and dispatchers.ast_file_problem(key) is None:
            data = tdd_stage2._read_json(context) or {}
            data.update(inputs_sha=inputs, tool_sha=tdd_stage2.tool_sha("ast"), extracted_at=int(time.time()))
            context.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            error_file.unlink(missing_ok=True)
            return True, status
        kind = dispatchers.LAST_AST_FAULT.get(key) or "no_contract"
        error_file.write_text(json.dumps({
            "task_id": key, "kind": kind, "status": status, "reason": detail[:400],
            "inputs_sha": inputs, "tool_sha": tdd_stage2.tool_sha("ast"), "at": int(time.time())},
            indent=2) + "\n", encoding="utf-8")
        return False, f"{kind}: {detail[:200]}"


if __name__ == "__main__":
    sys.exit(AstExtractor().main())
