"""Dependency-classpath index of a JVM project (simple name -> fully qualified names)."""
import hashlib
import json
import pathlib
import subprocess
import zipfile

from .lang import MARKERS

# wrapper preference, then the default tool
PROBE_WRAPPERS = ("mvnw", "gradlew")
PROBE_DEFAULT = "mvn"

_CACHE = {}   # (marker path, mtime_ns) -> parsed index, per process


def probe_runner(root):
    """Runner argv for `dependency:build-classpath` (wrapper if present, else maven)."""
    root = pathlib.Path(root)
    for name in PROBE_WRAPPERS:
        if (root / name).is_file():
            return [str(root / name)]
    return [PROBE_DEFAULT]


def external_type_index(project_root):
    """Built ONCE per build-manifest (cached at blackboard/external-index.json AND
    in-process: the 1.3 MB parse must not repeat per gate). Trees without a JVM build
    marker return {}.
    """
    import settings
    import test_gate
    project_root = pathlib.Path(project_root)
    marker = next((project_root / m for m in MARKERS if (project_root / m).is_file()), None)
    if marker is None:
        return {}
    try:
        stamp_mtime = marker.stat().st_mtime_ns
    except OSError:
        return {}
    cache_hit = _CACHE.get((str(marker), stamp_mtime))
    if cache_hit is not None:
        return cache_hit
    cache = settings.board_path("external-index.json")
    stamp = hashlib.sha1(marker.read_bytes()).hexdigest()
    if cache.is_file():
        try:
            cached = json.loads(cache.read_text(encoding="utf-8"))
            if cached.get("stamp") == stamp:
                index = cached.get("index") or {}
                _CACHE[(str(marker), stamp_mtime)] = index
                return index
        except (OSError, json.JSONDecodeError):
            pass
    cp_file = pathlib.Path("/tmp/opencode") / f"cp-{stamp}.txt"
    if not cp_file.is_file():
        try:
            subprocess.run(probe_runner(project_root) + ["-q", "dependency:build-classpath",
                                                         f"-Dmdep.outputFile={cp_file}"],
                           cwd=str(project_root), stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                           timeout=300)
        except (OSError, subprocess.TimeoutExpired):
            return {}
    if not cp_file.is_file():
        return {}
    index = {}
    for entry in cp_file.read_text().split(":"):
        if not entry.endswith(".jar") or not pathlib.Path(entry).is_file():
            continue
        try:
            with zipfile.ZipFile(entry) as zf:
                for name in zf.namelist():
                    if not name.endswith(".class") or "/" not in name:
                        continue
                    if "$" in name or name.startswith("META-INF") or name == "module-info.class":
                        continue
                    fq = name[:-len(".class")].replace("/", ".")
                    index.setdefault(fq.rsplit(".", 1)[-1], set()).add(fq)
        except (OSError, zipfile.BadZipFile):
            continue
    index = {k: sorted(v) for k, v in index.items() if k[:1].isupper()}
    try:
        test_gate._atomic_write(cache, json.dumps({"stamp": stamp, "index": index}))
    except OSError:
        pass
    _CACHE[(str(marker), stamp_mtime)] = index
    return index
