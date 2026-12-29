from __future__ import annotations

import argparse
import json
import shutil
import sys
import traceback
from pathlib import Path
from typing import Any

from .errors import WeaveError, payload_error
from .gates import semantic, structural, syntax
from .payload import parse_payload
from .safety import atomic_write, file_lock, read_source, resolve_target
from .weaver import weave

EXIT_CODES = {"applied": 0, "no_op": 2, "error": 1}


def parser() -> argparse.ArgumentParser:
    result = argparse.ArgumentParser(prog="ast-weaver-python")
    result.add_argument("--root", required=True)
    result.add_argument("--changes-json", required=True)
    environment = result.add_mutually_exclusive_group()
    environment.add_argument("--venv")
    environment.add_argument("--python-executable")
    result.add_argument("--semantic-mode", choices=("fail", "warn"), default=None)
    result.add_argument("--corpus-dir")
    result.add_argument("--corpus-max-files", type=int, default=100)
    result.add_argument("--no-op-exit-zero", action="store_true")
    result.add_argument("--verbose", action="store_true")
    return result


def execute(argv: list[str]) -> tuple[dict[str, Any], int]:
    args = parser().parse_args(argv)
    target_name: str | None = None
    try:
        root = Path(args.root).resolve(strict=True)
        if not root.is_dir():
            raise WeaveError("USAGE_ERROR", "environment", "--root must be a directory")
        changes = Path(args.changes_json).resolve(strict=True)
        if not changes.is_file():
            raise WeaveError("USAGE_ERROR", "environment", "--changes-json must be a file")
        if args.corpus_max_files <= 0:
            raise WeaveError("USAGE_ERROR", "environment", "--corpus-max-files must be positive")
        try:
            raw = json.loads(changes.read_text(encoding="utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise payload_error(f"invalid JSON payload: {error}") from error
        payload = parse_payload(raw)
        target = resolve_target(root, payload.target_file)
        target_name = str(target)
        with file_lock(target):
            before, crlf = read_source(target)
            outcome = weave(before, payload)
            after = outcome.source
            syntax.verify(before, after, str(target))
            _preexisting, warnings = structural.verify(before, after, str(target))
            python_executable = _python_executable(args)
            if python_executable:
                _, semantic_warnings = semantic.verify(
                    before, after, str(target), python_executable,
                    args.semantic_mode == "warn",
                )
                warnings.extend(semantic_warnings)
            if crlf:
                after = after.replace("\r\n", "\n").replace("\n", "\r\n")
            changed = after != before
            if changed:
                atomic_write(target, after)
            status = "applied" if changed else "no_op"
            result = _result(
                status, changed, target_file=payload.target_file,
                diagnostics=[] if not changed else [item for item in outcome.changes],
                warnings=warnings, changed_members=outcome.changes,
                whole_file_reprint=False,
            )
            exit_code = 0 if status == "no_op" and args.no_op_exit_zero else EXIT_CODES[status]
            return result, exit_code
    except (WeaveError, OSError, RuntimeError, ValueError, TypeError) as error:
        typed = error if isinstance(error, WeaveError) else _untyped(error)
        if typed.category == "payload" and args.corpus_dir:
            _record_corpus(Path(args.corpus_dir), Path(args.changes_json), args.corpus_max_files)
        result = _result(
            "error", False, target_file=target_name, error_code=typed.code,
            category=typed.category, diagnostics=typed.diagnostics or [str(typed)],
        )
        if args.verbose:
            print(traceback.format_exc(), file=sys.stderr)
        return result, typed.exit_code


def _python_executable(args: argparse.Namespace) -> Path | None:
    if args.python_executable:
        path = Path(args.python_executable).resolve()
        if not path.is_file():
            raise WeaveError("USAGE_ERROR", "environment",
                             f"--python-executable is not a file: {path}")
        return path
    if args.venv:
        root = Path(args.venv).resolve()
        candidate = root / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        if not candidate.is_file():
            raise WeaveError("USAGE_ERROR", "environment", f"no Python executable in --venv: {root}")
        return candidate
    return None


def _untyped(error: Exception) -> WeaveError:
    if isinstance(error, OSError):
        return WeaveError("IO_ERROR", "environment", str(error))
    return WeaveError("INTERNAL_ERROR", "internal", f"{type(error).__name__}: {error}")


def _result(status: str, changed: bool, **values: Any) -> dict[str, Any]:
    result = {
        "status": status,
        "changed": changed,
        "errorCode": None,
        "diagnostics": [],
        "targetFile": None,
        "warnings": [],
        "category": None,
        "changedMembers": [],
        "appliedFixups": [],
        "hints": [],
        "wholeFileReprint": False,
    }
    aliases = {
        "target_file": "targetFile",
        "error_code": "errorCode",
        "changed_members": "changedMembers",
        "whole_file_reprint": "wholeFileReprint",
    }
    result.update({aliases.get(key, key): value for key, value in values.items()})
    return result


def _record_corpus(directory: Path, source: Path, maximum: int) -> None:
    try:
        directory.mkdir(parents=True, exist_ok=True)
        samples = sorted(path for path in directory.iterdir() if path.is_file())
        for obsolete in samples[:max(0, len(samples) - maximum + 1)]:
            obsolete.unlink()
        shutil.copyfile(source, directory / f"{id(source):019d}-{source.name}")
    except OSError:
        pass


def main() -> int:
    try:
        result, exit_code = execute(sys.argv[1:])
    except SystemExit as error:
        if error.code == 0:
            return 0
        result = _result("error", False, error_code="USAGE_ERROR", category="environment",
                        diagnostics=["invalid command line; use --help"])
        exit_code = 1
    print(json.dumps(result, separators=(",", ":")))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())

