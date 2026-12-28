"""Java builder: Maven or Gradle projects, executed through an AST extractor fat JAR.

The extractor location comes from the --tool-root option. Nothing is hardcoded here.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from base import AstBuilder


CONTRACT_TIMEOUT_SECONDS = 60
TOOL_BUILD_TIMEOUT_SECONDS = int(os.environ.get("TOOL_BUILD_TIMEOUT", "900"))
BUILD_MARKERS = ("pom.xml", "build.gradle", "build.gradle.kts")

RE_METHOD_CALL = re.compile(r"\b([a-z][A-Za-z0-9_]*)\s*\(")
RE_TEST_METHOD = re.compile(r"\bvoid\s+([a-z][A-Za-z0-9_]*)\s*\(")
LIFECYCLE_HELPERS = {"setup", "teardown", "beforeeach", "aftereach", "init", "cleanup", "main"}


def tool_project_dir(tool_root: Path) -> Path | None:
    """Project folder able to rebuild the tool, from a JAR path, a target/ or a project dir."""
    tool_root = tool_root.expanduser().resolve()
    if tool_root.is_file():
        parent = tool_root.parent
        return parent.parent if parent.name == "target" else None
    if tool_root.name == "target":
        return tool_root.parent if any((tool_root.parent / marker).is_file()
                                       for marker in BUILD_MARKERS) else None
    if (tool_root / "target").is_dir() or any((tool_root / marker).is_file() for marker in BUILD_MARKERS):
        return tool_root
    return None


def _build_command(project: Path) -> list[str] | None:
    """Maven or Gradle command that produces the tool artifact without running its tests."""
    if (project / "pom.xml").is_file():
        args, script, binary = ["-q", "-DskipTests", "package"], "mvnw", "mvn"
    elif (project / "build.gradle").is_file() or (project / "build.gradle.kts").is_file():
        args, script, binary = ["-q", "build", "-x", "test"], "gradlew", "gradle"
    else:
        return None
    wrapper = project / script
    if wrapper.is_file():
        return ([str(wrapper)] if os.access(wrapper, os.X_OK) else ["sh", str(wrapper)]) + args
    return [binary, *args] if shutil.which(binary) else None


def build_tool_project(tool_root: Path, timeout: int = TOOL_BUILD_TIMEOUT_SECONDS) -> bool:
    """Compile the AST tool when its JAR is absent (a fresh clone ships sources only).

    Messages go to stderr: the dispatcher writes its JSON contract on stdout and any
    extra line there would corrupt it.
    """
    project = tool_project_dir(tool_root)
    command = _build_command(project) if project else None
    if command is None:
        print(f"[tool] no Maven/Gradle project found from {tool_root}; cannot generate the JAR",
              file=sys.stderr)
        return False
    print(f"[tool] {project.name}: JAR missing, building with {' '.join(command)}", file=sys.stderr)
    try:
        result = subprocess.run(command, cwd=str(project), capture_output=True, text=True,
                                timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"[tool] build failed: {exc}", file=sys.stderr)
        return False
    if result.returncode != 0:
        tail = (result.stdout + "\n" + result.stderr).strip().splitlines()[-8:]
        print(f"[tool] build exit {result.returncode}: {' | '.join(tail)}", file=sys.stderr)
        return False
    return True


def _contract_jar() -> Path | None:
    """The extractor jar used for greenfield contracts: $AST_TOOL_ROOT (project .env), no build."""
    root = os.environ.get("AST_TOOL_ROOT", "").strip()
    return resolve_executable_jar(Path(root)) if root else None


def extract_java_contract(test_file: Path, simple_type: str) -> dict | None:
    """The API a brand-new Java unit must implement, read from its own test AS AST.

    The production class cannot exist yet (that is the red phase), so the executable
    specification is the test. The extractor jar parses it (`--test-file`/`--target-type`):
    constructions, static and instance calls, stubbed returns and verified interactions of the
    unit's type, so the coder writes the API the tests demand instead of guessing. A mention in a
    comment or a string literal is not a call - no text pattern is involved. None when the jar is
    unavailable or the test pins nothing of the type.
    """
    jar = _contract_jar()
    if jar is None or not simple_type:
        return None
    try:
        done = subprocess.run(["java", "-jar", str(jar), "--test-file", str(test_file),
                               "--target-type", simple_type],
                              capture_output=True, text=True, timeout=CONTRACT_TIMEOUT_SECONDS)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if done.returncode != 0:
        return None
    try:
        contract = json.loads(done.stdout)
    except ValueError:
        return None
    if not isinstance(contract, dict):
        return None
    contract.pop("status", None)
    return contract


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


JAR_NAME_KEY = "AST_JAR_NAME"


def resolve_executable_jar(tool_root: Path) -> Path | None:
    """Accept a JAR path, a project folder with target/, or a target/ folder directly.

    When AST_JAR_NAME is set (in .env), that exact file is used; otherwise the newest fat JAR.
    """
    if tool_root.is_file() and tool_root.suffix == ".jar":
        return tool_root
    target_dir = tool_root / "target" if (tool_root / "target").is_dir() else tool_root
    if not target_dir.is_dir():
        return None
    jar_name = os.environ.get(JAR_NAME_KEY, "").strip()
    if jar_name:
        named = target_dir / jar_name
        return named if named.is_file() else None
    candidates = [
        jar for jar in target_dir.glob("*.jar")
        if not jar.name.startswith("original-")
        and not jar.name.endswith(("-sources.jar", "-javadoc.jar", ".original"))
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda jar: jar.stat().st_mtime)


def ensure_executable_jar(tool_root: Path) -> Path | None:
    """Resolve the extractor JAR, compiling the tool project when the clone has no target/.

    A fresh clone ships the extractor as sources only, so a missing JAR is normal:
    the build runs once here and the lookup is retried. A build that fails or yields
    no JAR is reported as unavailable, never as a stale path.
    """
    jar = resolve_executable_jar(tool_root)
    if jar is not None:
        return jar
    if not build_tool_project(tool_root):
        return None
    return resolve_executable_jar(tool_root)


class JavaBuilder(AstBuilder):
    language = "java"

    def is_method_symbol(self, name: str) -> bool:
        return name[:1].islower()

    def method_from_test_name(self, test: str) -> str | None:
        """The tester names every case `method_condition_expected` (java-junit5 skill),
        optionally class-qualified."""
        candidate = test.rsplit(".", 1)[-1].split("_", 1)[0].strip()
        return candidate if candidate and candidate[0].islower() else None

    def method_from_failure_text(self, text: str) -> str | None:
        match = RE_METHOD_CALL.search(text)
        return match.group(1) if match else None

    def method_from_test_source(self, text: str) -> str | None:
        """First method under test by the naming convention, so a red phase that only
        reports missing types still says which production method the unit is about.
        Lifecycle helpers (setUp/tearDown) are never the unit."""
        names = [n for n in RE_TEST_METHOD.findall(text)
                 if n.split("_", 1)[0].strip().lower() not in LIFECYCLE_HELPERS]
        conventional = [n for n in names if "_" in n]
        for name in conventional or names:
            candidate = self.method_from_test_name(name)
            if candidate:
                return candidate
        return None

    def test_contract(self, project_root: Path, ctx: dict) -> dict | None:
        """Precise Java extraction: overrides the language-neutral base with the test AST facts."""
        relative = ctx.get("test_path")
        target = ctx.get("target_class")
        if not isinstance(relative, str) or not relative.strip() or not target:
            return None
        test_file = project_root / relative
        if not test_file.is_file():
            return None
        simple = str(target).split(".")[-1]
        # JVM AST first; without the jar (or a pinned type) the language-neutral usage-line
        # contract of the base class still pins what the test literally shows.
        return extract_java_contract(test_file, simple) or super().test_contract(project_root, ctx)

    def detect(self, root: Path) -> str | None:
        pom = root / "pom.xml"
        if pom.is_file():
            return "spring" if "spring-boot" in _read(pom) else "none"
        for gradle in ("build.gradle", "build.gradle.kts"):
            build_file = root / gradle
            if build_file.is_file():
                return "spring" if "org.springframework.boot" in _read(build_file) else "none"
        return None

    def source_dir(self, project_root: Path) -> Path:
        return project_root / "src" / "main" / "java"

    def resolve_class(self, project_root: Path, target_class: str) -> str | None:
        """Fully qualified name of the target class.

        The queue exports the simple name; the extractor wants `package.Simple`
        and reads `src/main/java/<path>/<Simple>.java`, so a simple name is
        resolved by locating the file. A class that is not on disk yet (brand-new
        unit) has no context to extract, so None is returned.
        """
        if not target_class:
            return None
        src_dir = self.source_dir(project_root)
        if "." in target_class:
            relative = target_class.replace(".", "/") + ".java"
            return target_class if (src_dir / relative).is_file() else None
        matches = sorted(src_dir.rglob(f"{target_class}.java")) if src_dir.is_dir() else []
        if not matches:
            return None
        relative = matches[0].relative_to(src_dir).with_suffix("")
        return ".".join(relative.parts[:-1] + (relative.parts[-1],))

    def build(self, project_root: Path, ctx: dict, tool_root: Path | None) -> list[str] | None:
        target_class = ctx.get("target_class")
        target_method = ctx.get("target_method")
        if tool_root is None or not target_class or not target_method:
            return None
        jar = ensure_executable_jar(tool_root)
        if jar is None:
            return None
        resolved = self.resolve_class(project_root, target_class)
        if resolved is None:
            return None
        return [
            "java", "-jar", str(jar),
            "-s", str(self.source_dir(project_root)),
            "-t", resolved,
            "-m", target_method,
        ]

    def missing_command_reason(self, project_root: Path, ctx: dict, tool_root: Path | None) -> str:
        gaps = []
        if tool_root is None:
            gaps.append("--tool-root or $AST_TOOL_ROOT is not set")
        elif resolve_executable_jar(tool_root) is None:
            gaps.append(f"no extractor JAR under {tool_root} and its automatic build produced none "
                        "(run mvn -DskipTests package in that folder and check the [tool] lines)")
        if not ctx.get("target_class"):
            gaps.append("target_class unknown (task export missing)")
        elif self.resolve_class(project_root, ctx["target_class"]) is None:
            gaps.append(f"target class {ctx['target_class']} not in {self.source_dir(project_root)} yet")
        if not ctx.get("target_method"):
            gaps.append("target_method unknown (red-phase has no method hint)")
        return "; ".join(gaps)


BUILDER = JavaBuilder()
