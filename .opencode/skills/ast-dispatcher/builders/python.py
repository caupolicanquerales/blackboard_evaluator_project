"""Python AST extractor for pip-style projects."""
import json
import os
import shutil
from pathlib import Path

from base import AstBuilder

CONFIG_FILES = ("pyproject.toml", "requirements.txt", "setup.py")
PYTHON_TOOL_ROOT_KEY = "AST_PYTHON_TOOL_ROOT"


class PythonBuilder(AstBuilder):
    language = "python"

    def detect(self, root: Path) -> str | None:
        for name in CONFIG_FILES:
            config = root / name
            if config.is_file():
                text = config.read_text(encoding="utf-8", errors="ignore").lower()
                return "fastapi" if "fastapi" in text else "none"
        return None

    def build(self, root: Path, ctx: dict, tool_root: Path | None) -> list[str] | None:
        executable = self._executable(tool_root)
        target = ctx.get("target_class")
        method = ctx.get("target_method")
        if executable is None or not target or not method:
            return None
        return [
            *executable,
            "--src-dir", self._source_root(root),
            "--target-class", str(target),
            "--target-method", str(method),
        ]

    def test_contract(self, project_root: Path, ctx: dict) -> dict | None:
        executable = self._executable(self._configured_root())
        relative = ctx.get("test_path")
        target = ctx.get("target_class")
        if executable is None or not isinstance(relative, str) or not target:
            return super().test_contract(project_root, ctx)
        test_file = project_root / relative
        if not test_file.is_file():
            return super().test_contract(project_root, ctx)
        import subprocess
        try:
            completed = subprocess.run(
                [*executable, "--test-file", str(test_file),
                 "--target-type", str(target).rsplit(".", 1)[-1]],
                capture_output=True, text=True, timeout=60, check=False,
            )
            contract = json.loads(completed.stdout)
        except (OSError, subprocess.TimeoutExpired, ValueError):
            return super().test_contract(project_root, ctx)
        if completed.returncode != 0 or not isinstance(contract, dict):
            return super().test_contract(project_root, ctx)
        contract.pop("status", None)
        return contract

    def _configured_root(self) -> Path | None:
        configured = os.environ.get(PYTHON_TOOL_ROOT_KEY, "").strip()
        return Path(configured).resolve() if configured else None

    def _executable(self, tool_root: Path | None) -> list[str] | None:
        package = self._configured_root() or tool_root
        if package is not None:
            virtual = package / ".venv" / ("Scripts/python.exe" if os.name == "nt"
                                             else "bin/python")
            if virtual.is_file():
                return [str(virtual), "-m", "ast_extractor_python.cli"]
        installed = shutil.which("ast-extractor-python")
        return [installed] if installed else None

    @staticmethod
    def _source_root(root: Path) -> str:
        return str(root / "src") if (root / "src").is_dir() else str(root)

    def missing_command_reason(self, root: Path, ctx: dict,
                               tool_root: Path | None) -> str:
        gaps = []
        if self._executable(tool_root) is None:
            gaps.append(
                f"${PYTHON_TOOL_ROOT_KEY} has no .venv executable and "
                "ast-extractor-python is not on PATH"
            )
        if not ctx.get("target_class"):
            gaps.append("target_class unknown (task export missing)")
        if not ctx.get("target_method"):
            gaps.append("target_method unknown")
        return "; ".join(gaps)


BUILDER = PythonBuilder()
