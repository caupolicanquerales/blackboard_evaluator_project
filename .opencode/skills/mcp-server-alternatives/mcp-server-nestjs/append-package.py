#!/usr/bin/env python3
"""Append build coordinates to a Node package manifest - the ONE sanctioned manifest edit for a
NestJS build-manifest duty (stack-agnostic sibling of Spring Boot's `repin-parent.py` and the
FastAPI `append-requirements.py`).

A build-manifest record names its DELIVERED build file as `path` and its owed set in
`build_coordinates`. This adds each owed dependency to `package.json` and NOTHING else: idempotent
(a package already listed is left untouched - its version is the build definition's), then
machine-verified (valid JSON round-trip + every requested name present), then atomically written
with a full byte-for-byte revert on any failure.

Usage:
  python3 append-package.py --project-root <dir> [--manifest <rel>] \
      --add <name[@version][:scope]> [--add ...] [--verify-cmd <shell>] [--timeout <s>]
  scope: "dependencies" (default) or "dev" (-> devDependencies). A name with no @version is added
  as "*" unless already present. Coordinates and versions are caller-supplied plan data.
Output: one JSON line {status, manifest, changed[], skipped[], verified, reason?}.
Exit 0 = verified (changed or already satisfied); 1 = nothing written / verification failed.
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


def _parse_add(entry: str) -> tuple[str, str, str]:
    """`name[@version][:scope]` -> (name, version, scope). Handles @scoped/pkg names."""
    text = entry.strip()
    scope = "dependencies"
    for tail in (":dev", ":dependencies", ":devDependencies"):
        if text.lower().endswith(tail.lower()):
            scope = "devDependencies" if "dev" in tail else "dependencies"
            text = text[: -len(tail)]
            break
    if text.startswith("@"):                 # scoped: @org/pkg[@version]
        rest = text[1:]
        name, sep, version = rest.partition("@")
        name = "@" + name
    else:
        name, sep, version = text.partition("@")
    name = name.strip()
    version = version.strip() if sep else ""
    if not name:
        raise ValueError(f"empty package name in --add {entry!r}")
    return name, version or "*", scope


def _present(pkg: dict) -> set[str]:
    out = set()
    for field in ("dependencies", "devDependencies", "optionalDependencies", "peerDependencies"):
        block = pkg.get(field)
        if isinstance(block, dict):
            out.update(block)
    return out


def edit(project_root: Path, rel_file: str, adds: list[str]) -> dict:
    path = (project_root / rel_file).resolve()
    if not str(path).startswith(str(project_root.resolve())):
        raise ValueError(f"manifest escapes project root: {rel_file}")
    if not path.is_file():
        raise ValueError(f"manifest not found: {path} (the scaffold must exist first)")
    original = path.read_bytes()
    try:
        pkg = json.loads(original.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"manifest is not valid JSON: {exc}") from exc
    if not isinstance(pkg, dict):
        raise ValueError("manifest is not a JSON object")

    have = _present(pkg)
    changed: list[str] = []
    skipped: list[str] = []
    for entry in adds:
        name, version, scope = _parse_add(entry)
        if name in have:
            skipped.append(entry)
            continue
        block = pkg.setdefault(scope, {})
        if not isinstance(block, dict):
            raise ValueError(f"{scope} is not an object")
        block[name] = version
        have.add(name)
        changed.append(name)

    for entry in adds:                      # verify every requested name is now present
        if _parse_add(entry)[0] not in _present(pkg):
            raise ValueError(f"coordinate not present after edit: {entry!r}")
    text = json.dumps(pkg, indent=2, ensure_ascii=False) + "\n"
    json.loads(text)                        # machine-verify: the re-serialized file parses
    path.write_text(text, encoding="utf-8")
    return {"status": "ok", "manifest": str(path), "changed": changed,
            "skipped": skipped, "written": text.encode("utf-8") != original}


def _verify_cmd(cmd: str, project_root: Path, timeout: int) -> None:
    proc = subprocess.run(cmd, shell=True, cwd=str(project_root), capture_output=True,
                          text=True, timeout=timeout)
    if proc.returncode != 0:
        raise ValueError(f"verify command failed (exit {proc.returncode})")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Machine-verified, self-reverting package.json append.")
    ap.add_argument("--project-root", required=True)
    ap.add_argument("--manifest", default="package.json")
    ap.add_argument("--add", action="append", required=True, dest="adds")
    ap.add_argument("--verify-cmd", default="")
    ap.add_argument("--timeout", type=int, default=120)
    args = ap.parse_args(argv)

    project_root = Path(args.project_root).resolve()
    if not project_root.is_dir():
        print(json.dumps({"status": "error", "reason": f"project root not found: {project_root}"}))
        return 1
    target = project_root / args.manifest
    original = target.read_bytes() if target.is_file() else None

    try:
        result = edit(project_root, args.manifest, args.adds)
        if result["written"] and args.verify_cmd:
            try:
                _verify_cmd(args.verify_cmd, project_root, args.timeout)
            except (OSError, subprocess.SubprocessError, ValueError):
                if original is not None:
                    target.write_bytes(original)
                raise
        result["verified"] = True
        print(json.dumps(result))
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        if original is not None and target.is_file() and target.read_bytes() != original:
            target.write_bytes(original)
        print(json.dumps({"status": "error", "reason": str(exc)[:400], "verified": False}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
