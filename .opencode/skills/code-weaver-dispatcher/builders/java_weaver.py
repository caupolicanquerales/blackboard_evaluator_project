"""Java weaver: splices coder bodies into source files through the ast_weaver_java fat JAR.

The JAR location comes from the --tool-root option. Nothing is hardcoded here.
The JAR consumes the coder-changes payload itself (--changes-json), so this
builder only validates the file reference and resolves the executable.
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from base_weaver import CodeWeaver

JAR_NAME_KEY = "WEAVER_JAR_NAME"
TOOL_BUILD_TIMEOUT_SECONDS = int(os.environ.get("TOOL_BUILD_TIMEOUT", "900"))
BUILD_MARKERS = ("pom.xml", "build.gradle", "build.gradle.kts")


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
    """Compile the weaver tool when its JAR is absent (a fresh clone ships sources only).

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


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def resolve_executable_jar(tool_root: Path) -> Path | None:
    """Accept a JAR path, a project folder with target/, or a target/ folder directly.

    When WEAVER_JAR_NAME is set (in .env), that exact file is used; otherwise the newest fat JAR.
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
    """Resolve the weaver JAR, compiling the tool project when the clone has no target/.

    A fresh clone ships the weaver as sources only, so a missing JAR is normal: the
    build runs once here and the lookup is retried. A failed build is reported as
    unavailable, never as a stale path.
    """
    jar = resolve_executable_jar(tool_root)
    if jar is not None:
        return jar
    if not build_tool_project(tool_root):
        return None
    return resolve_executable_jar(tool_root)


class JavaWeaver(CodeWeaver):
    language = "java"
    # 0 = applied, 2 = idempotent no-op; 3-6 are typed failures (stdout carries a JSON WeaveResult).
    ok_exit_codes = (0, 2)

    def detect(self, root: Path) -> str | None:
        pom = root / "pom.xml"
        if pom.is_file():
            return "spring" if "spring-boot" in _read(pom) else "none"
        for gradle in ("build.gradle", "build.gradle.kts"):
            build_file = root / gradle
            if build_file.is_file():
                return "spring" if "org.springframework.boot" in _read(build_file) else "none"
        return None

    def build(self, root: Path, changes: dict, changes_path: Path,
              tool_root: Path | None) -> list[str] | None:
        if tool_root is None:
            return None
        jar = ensure_executable_jar(tool_root)
        if jar is None:
            return None
        argv = [
            "java", "-jar", str(jar),
            "--root", str(root),
            "--changes-json", str(changes_path),
        ]
        # Optional semantic gate: javac attribution of the woven file against this classpath.
        # `warn` reports findings without refusing (siblings may not exist yet), `fail` refuses.
        classpath = os.environ.get("WEAVER_CLASSPATH", "").strip()
        if classpath:
            argv += ["--classpath", classpath]
            mode = os.environ.get("WEAVER_SEMANTIC_MODE", "").strip()
            if mode in ("fail", "warn"):
                argv += ["--semantic-mode", mode]
        return argv

    def interpret(self, stdout: str, exit_code: int | None) -> dict | None:
        """Parse the jar's single-line JSON WeaveResult (last JSON object line of stdout)."""
        for line in reversed((stdout or "").strip().splitlines()):
            line = line.strip()
            if not (line.startswith("{") and line.endswith("}")):
                continue
            try:
                data = json.loads(line)
            except ValueError:
                continue
            if isinstance(data, dict) and "status" in data:
                return {key: data.get(key) for key in
                        ("status", "errorCode", "category", "diagnostics", "warnings", "changed")}
        return None

    def missing_command_reason(self, root: Path, changes: dict, changes_path: Path,
                               tool_root: Path | None) -> str:
        if tool_root is None:
            return "--tool-root or $WEAVER_TOOL_ROOT is not set"
        if resolve_executable_jar(tool_root) is None:
            return (f"no weaver JAR under {tool_root} and its automatic build produced none "
                    "(run mvn -DskipTests package in that folder and check the [tool] lines)")
        if not changes_path.is_file():
            return f"coder payload not found: {changes_path}"
        return ""


BUILDER = JavaWeaver()
