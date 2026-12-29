from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

from ..errors import gate_error


def verify(before: str, after: str, filename: str) -> tuple[list[str], list[str]]:
    found = shutil.which("ruff") or str(Path(sys.executable).with_name("ruff"))
    executable = found if Path(found).is_file() else None
    if executable is None:
        return [], ["ruff is unavailable; structural gate skipped"]
    before_findings = _run(executable, before, filename)
    after_findings = _run(executable, after, filename)
    introduced = _introduced(before_findings, after_findings)
    if introduced:
        raise gate_error("structural", introduced)
    return after_findings, []


def _introduced(before: list[str], after: list[str]) -> list[str]:
    remaining = Counter(before)
    result = []
    for item in after:
        if remaining[item]:
            remaining[item] -= 1
        else:
            result.append(item)
    return result


def _run(executable: str, source: str, filename: str) -> list[str]:
    with tempfile.TemporaryDirectory(prefix="ast-weaver-python-") as directory:
        target = Path(directory) / Path(filename).name
        target.write_text(source, encoding="utf-8")
        completed = subprocess.run(
            [executable, "check", "--output-format=json", "--select", "E,F", str(target)],
            capture_output=True, text=True, check=False,
        )
        if completed.returncode not in {0, 1}:
            return [f"ruff unavailable: {completed.stderr.strip()}"]
        try:
            findings = json.loads(completed.stdout or "[]")
        except json.JSONDecodeError:
            return [completed.stderr.strip() or "ruff returned invalid JSON"]
        return [
            f"{item.get('filename', filename)}:{item.get('location', {}).get('row')}:"
            f"{item.get('location', {}).get('column')}: {item.get('code')} {item.get('message')}"
            for item in findings
        ]

