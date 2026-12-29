"""Python weaver for ast_weaver_python."""
import json
import os
import shutil
from pathlib import Path

from base_weaver import CodeWeaver

CONFIG_FILES = ("pyproject.toml", "requirements.txt", "setup.py")
PYTHON_TOOL_ROOT_KEY = "WEAVER_PYTHON_TOOL_ROOT"


class PythonWeaver(CodeWeaver):
    language = "python"
    ok_exit_codes = (0, 2)

    def detect(self, root: Path) -> str | None:
        for name in CONFIG_FILES:
            config = root / name
            if config.is_file():
                text = config.read_text(encoding="utf-8", errors="ignore").lower()
                return "fastapi" if "fastapi" in text else "none"
        return None

    def build(self, root: Path, changes: dict, changes_path: Path,
              tool_root: Path | None) -> list[str] | None:
        executable = self._executable(tool_root)
        if executable is None:
            return None
        argv = [*executable, "--root", str(root), "--changes-json", str(changes_path)]
        project_python = _project_python(root)
        if project_python is not None:
            argv += ["--python-executable", str(project_python)]
            mode = os.environ.get("WEAVER_SEMANTIC_MODE", "").strip()
            if mode in ("fail", "warn"):
                argv += ["--semantic-mode", mode]
        return argv

    def _tool_root(self, tool_root: Path | None) -> Path | None:
        configured = os.environ.get(PYTHON_TOOL_ROOT_KEY, "").strip()
        if configured:
            return Path(configured).expanduser().resolve()
        if tool_root is not None:
            candidate = tool_root.expanduser().resolve()
            if (candidate / "pyproject.toml").is_file():
                return candidate
            sibling = candidate.parent / "ast_weaver_python"
            if sibling.is_dir():
                return sibling
        return None

    def _executable(self, tool_root: Path | None) -> list[str] | None:
        package = self._tool_root(tool_root)
        if package is not None:
            virtual = package / ".venv" / ("Scripts/python.exe" if os.name == "nt"
                                             else "bin/python")
            if virtual.is_file():
                return [str(virtual), "-m", "ast_weaver_python.cli"]
        installed = shutil.which("ast-weaver-python")
        return [installed] if installed else None

    def interpret(self, stdout: str, exit_code: int | None) -> dict | None:
        for line in reversed((stdout or "").strip().splitlines()):
            line = line.strip()
            if not (line.startswith("{") and line.endswith("}")):
                continue
            try:
                data = json.loads(line)
            except ValueError:
                continue
            if isinstance(data, dict) and "status" in data:
                return {
                    key: data.get(key)
                    for key in (
                        "status", "errorCode", "category", "diagnostics",
                        "warnings", "changed",
                    )
                }
        return None

    def missing_command_reason(self, root: Path, changes: dict, changes_path: Path,
                               tool_root: Path | None) -> str:
        package = self._tool_root(tool_root)
        if package is None:
            return (f"${PYTHON_TOOL_ROOT_KEY} is not set and "
                    "no ast_weaver_python source tool could be resolved")
        return (f"{package} has no .venv executable and ast-weaver-python is not on PATH; "
                "install it with `pip install -e .[dev]`")


def _project_python(root: Path) -> Path | None:
    for virtual_name in (".venv", "venv"):
        candidate = root / virtual_name / ("Scripts/python.exe" if os.name == "nt"
                                             else "bin/python")
        if candidate.is_file():
            return candidate
    return None


BUILDER = PythonWeaver()
