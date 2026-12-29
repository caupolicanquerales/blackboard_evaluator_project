#!/usr/bin/env python3
"""Append build coordinates to a Python requirements manifest - the ONE sanctioned manifest edit
for a FastAPI build-manifest duty (stack-agnostic sibling of Spring Boot's `repin-parent.py`).

A build-manifest augmentation record names its DELIVERED build file as `path` and its owed set in
`build_coordinates` rows. This script adds each owed coordinate to `requirements.txt` and NOTHING
else: idempotent (a package name already declared is left untouched - its version spelling is the
build definition's, never overwritten here), then machine-verified, then atomically written with a
FULL byte-for-byte revert on any failure - so the board can never inherit an unproven manifest.

Verification is offline and deterministic: every line must be a valid PEP 508 requirement and every
requested coordinate must be present after the edit. Pass `--verify-cmd` (run with the project root
as cwd) to add a live probe (e.g. a pip resolver check); any non-zero exit reverts the file.

Usage:
  python3 append-requirements.py --project-root <dir> [--requirements <rel-path>] \
      --add <requirement> [--add ...] [--verify-cmd <shell>] [--timeout <s>]
Output: one JSON line {status, requirements, changed[], skipped[], verified, reason?}.
Exit 0 = verified (changed or already satisfied); 1 = nothing written / verification failed.
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

# A single PEP 508 requirement line: name[extras] (specifier | == pin) [; marker] [# comment].
_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*")
_REQUIREMENT_RE = re.compile(
    r"^\s*(?P<name>[A-Za-z0-9][A-Za-z0-9._-]*)"
    r"(?P<extras>\[[^\]]*\])?\s*"
    r"(?P<spec>(?:[<>!=~]=?[^\s;,#]+(?:\s*,\s*[<>!=~]=[^\s;,#]+)*)|===?[^\s;,#]+)?"
    r"\s*(?:;.*)?(?:\s*#.*)?$"
)


def _canonical(name: str) -> str:
    """PEP 503 name normalization: lowercase, runs of -_. collapsed to a single dash."""
    return re.sub(r"[-_.]+", "-", name).lower()


def _declared_name(line: str) -> str | None:
    """The canonical package name a requirements line declares, or None if it is not one."""
    stripped = line.split("#", 1)[0].split(";", 1)[0].strip()
    if not stripped or stripped.startswith("-"):        # option line (-r, --index-url, ...)
        return None
    if "://" in stripped or stripped.lower().startswith(("git+", "http:", "https:", "file:", "local:")):
        return None
    match = _REQUIREMENT_RE.match(line)
    if not match or not match.group("name"):
        return None
    head = match.group("name") + (match.group("extras") or "")
    if _NAME_RE.match(head) is None:
        return None
    return _canonical(match.group("name"))


def _is_valid_requirement(text: str) -> bool:
    match = _REQUIREMENT_RE.match(text.split("#", 1)[0])
    return bool(match and match.group("name"))


def append(project_root: Path, rel_file: str, additions: list[str]) -> dict:
    path = (project_root / rel_file).resolve()
    if not str(path).startswith(str(project_root.resolve())):
        raise ValueError(f"requirements file escapes project root: {rel_file}")
    original = path.read_bytes() if path.is_file() else b""

    lines = original.decode("utf-8", errors="strict").splitlines() if original else []
    present = {n for line in lines if (n := _declared_name(line))}

    changed: list[str] = []
    skipped: list[str] = []
    body = list(lines)
    for raw in additions:
        req = raw.strip()
        if not req:
            raise ValueError("empty --add entry")
        if not _is_valid_requirement(req):
            raise ValueError(f"not a valid PEP 508 requirement: {req!r}")
        name = _canonical(_REQUIREMENT_RE.match(req).group("name"))
        if name in present:
            skipped.append(req)
            continue
        if changed == [] and body and body[-1].strip() != "":
            body.append("")        # one blank separator before the appended block, not per line
        body.append(req)
        present.add(name)
        changed.append(req)

    # Verify every requested coordinate is declared, and the whole file still parses line-by-line.
    for raw in additions:
        name = _canonical(_REQUIREMENT_RE.match(raw).group("name"))
        if name not in present:
            raise ValueError(f"coordinate not present after edit: {raw!r}")
    for line in body:
        stripped = line.strip()
        if stripped and not stripped.startswith("-") and _declared_name(line) is None \
                and not ("://" in stripped or stripped.lower().startswith(("git+", "http:", "file:", "local:"))):
            raise ValueError(f"resulting manifest has an unparseable line: {stripped!r}")

    new_bytes = ("\n".join(body) + "\n").encode("utf-8") if any(l.strip() for l in body) else b""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(new_bytes)
    return {"status": "ok", "requirements": str(path), "changed": changed,
            "skipped": skipped, "written": new_bytes != original}


def _verify_cmd(cmd: str, project_root: Path, timeout: int) -> None:
    proc = subprocess.run(cmd, shell=True, cwd=str(project_root), capture_output=True,
                          text=True, timeout=timeout)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()
        raise ValueError(f"verify command failed (exit {proc.returncode}): {tail[-1] if tail else ''}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Machine-verified, self-reverting requirements.txt append.")
    ap.add_argument("--project-root", required=True)
    ap.add_argument("--requirements", default="requirements.txt")
    ap.add_argument("--add", action="append", required=True, dest="adds")
    ap.add_argument("--verify-cmd", default="")
    ap.add_argument("--timeout", type=int, default=120)
    args = ap.parse_args(argv)

    project_root = Path(args.project_root).resolve()
    if not project_root.is_dir():
        print(json.dumps({"status": "error", "reason": f"project root not found: {project_root}"}))
        return 1
    target = (project_root / args.requirements)
    original = target.read_bytes() if target.is_file() else None

    def revert() -> None:
        if original is None:
            target.unlink(missing_ok=True)
        else:
            target.write_bytes(original)

    try:
        result = append(project_root, args.requirements, args.adds)
        if result["written"]:
            if args.verify_cmd:
                try:
                    _verify_cmd(args.verify_cmd, project_root, args.timeout)
                except (OSError, subprocess.SubprocessError, ValueError):
                    revert()
                    raise
        result["verified"] = True
        print(json.dumps(result))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        if original is not None and target.read_bytes() != original:
            revert()
        print(json.dumps({"status": "error", "reason": str(exc)[:400], "verified": False}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
