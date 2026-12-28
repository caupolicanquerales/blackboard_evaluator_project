import re
import sys

from ..base import Ecosystem
from .gaps import MAIN_ROOTS, python_gaps, snake


class Python(Ecosystem):
    key = "python"
    order = 80
    closure_order = 20
    markers = ("pyproject.toml", "setup.py", "setup.cfg", "requirements.txt")
    test_suffixes = (".py",)
    scoped_without_marker = True
    source_suffixes = (".py",)
    source_dirs = MAIN_ROOTS
    skip_dirs = ("__pycache__", ".venv", "venv")
    migration_dirs = ("alembic", "migrations", "src/migrations", "src/alembic",
                      "app/migrations", "backend/migrations", "db/migrations/versions")
    migration_globs = ("db/migrations/versions/*", "migrations/*", "alembic/versions/*",
                       "app/migrations/*")

    def verify(self, root, mode):
        return (sys.executable, "-m", "compileall", "-q", ".")  # same gate for both modes

    def scoped_test(self, stem, test_path, root):
        return f"python3 -m pytest {test_path}"

    def suite_command(self, tokens, command):
        if tokens[:3] != ["python3", "-m", "pytest"]:
            return None
        folder = next((t.split("::")[0].rsplit("/", 1)[0] for t in tokens[3:]
                       if not t.startswith("-")), "")
        return " ".join(tokens[:3] + [folder or "tests"] + [t for t in tokens[3:] if t.startswith("-")])

    def compile_probe(self, tokens, command):
        if tokens[:3] != ["python3", "-m", "pytest"]:
            return None
        return " ".join(["python3", "-m", "pytest", "--collect-only", "-q"] + tokens[3:])

    def smoke(self, root):
        """FastAPI probe: the scaffold smoke test that builds the app object with TestClient."""
        if not ((root / "pyproject.toml").is_file() or (root / "requirements.txt").is_file()):
            return None
        entry = next((root / c / "main.py" for c in ("app", "src", "backend")
                      if (root / c / "main.py").is_file()
                      and "FastAPI" in _read(root / c / "main.py")), None)
        tests = root / "tests"
        smoke = next((f for f in sorted(tests.rglob("test_*.py"))
                      if "TestClient" in _read(f)), None) if tests.is_dir() else None
        if entry is None or smoke is None:
            return None
        return {"stack": "python-fastapi", "class": smoke.name,
                "command": f"python3 -m pytest {smoke.relative_to(root).as_posix()}",
                "entry": entry, "test_file": smoke}

    def declared_type_names(self, text):
        return set(re.findall(r"^[ \t]*class\s+(\w+)", text, re.M))

    def claims_closure(self, root):
        # its own marker list (setup.cfg alone is not evidence), or sources under its roots
        if any((root / m).is_file() for m in ("pyproject.toml", "setup.py", "requirements.txt")):
            return True
        return any(next((root / d).rglob("*.py"), None) is not None
                   for d in self.source_dirs if (root / d).is_dir())

    def closure_gaps(self, root, slug, index):
        return python_gaps(root, slug, index)

    def gap_path(self, gap):
        return (gap.get("file_path")
                or "src/" + gap["package"].replace(".", "/") + "/" + snake(gap["class"]) + ".py")


def _read(path):
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


ECOSYSTEMS = (Python(),)
