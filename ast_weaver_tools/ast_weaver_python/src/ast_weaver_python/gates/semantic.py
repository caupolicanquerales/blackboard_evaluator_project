from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

from ..errors import gate_error


def verify(before: str, after: str, filename: str, python_executable: Path,
           warn_only: bool) -> tuple[list[str], list[str]]:
    found = shutil.which("mypy") or str(Path(python_executable).with_name("mypy"))
    mypy = found if Path(found).is_file() else None
    if mypy is None:
        return [], ["mypy is unavailable; semantic gate skipped"]
    before_findings = _run(mypy, before, filename, python_executable)
    after_findings = _run(mypy, after, filename, python_executable)
    introduced = _introduced(before_findings, after_findings)
    if introduced and not warn_only:
        raise gate_error("semantic", introduced)
    return introduced, introduced if warn_only else []


def _introduced(before: list[str], after: list[str]) -> list[str]:
    remaining = Counter(_normalize(before))
    result = []
    for item in after:
        normalized = _normalize([item])[0]
        if remaining[normalized]:
            remaining[normalized] -= 1
        else:
            result.append(item)
    return result


def _normalize(items: list[str]) -> list[str]:
    return [item.split(":", 2)[-1].strip() for item in items]


def _run(mypy: str, source: str, filename: str, python_executable: Path) -> list[str]:
    with tempfile.TemporaryDirectory(prefix="ast-weaver-python-mypy-") as directory:
        target = Path(directory) / Path(filename).name
        target.write_text(source, encoding="utf-8")
        completed = subprocess.run(
            [mypy, "--show-column-numbers", "--no-error-summary",
             "--python-executable", str(python_executable), str(target)],
            capture_output=True, text=True, check=False,
            env={**os.environ, "MYPYPATH": str(Path(filename).parent)},
        )
        return [line for line in completed.stdout.splitlines()
                if line and not line.startswith("Success:")]

