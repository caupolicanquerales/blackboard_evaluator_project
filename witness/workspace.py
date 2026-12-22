"""Seed and project-root resolution (the mutable part of the layout).

``PROJECT_ROOT`` is the generated project folder chosen once per engine run;
domain projects live under ``<PROJECT_ROOT>/<PROJECTS_SUBDIR>/<slug>``.
"""
import json
import os
import re
import time
from pathlib import Path

import settings


def slugify(value):
    return re.sub(r"[^A-Za-z0-9._-]+", "-", value).strip("-").lower()


def resolve_seed(seed_arg):
    seed_arg = seed_arg or os.environ.get("SWARM_SEED")
    if seed_arg:
        path = Path(seed_arg).expanduser()
        if not path.is_absolute():
            path = settings.ROOT / path
        return path.resolve()
    # An implicit read means "this run's seed", not "the first file on disk": once
    # discovery records the seed as a board fact, every seed reader must resolve to
    # that same fact, or two watchers split one run across two descriptions. Only a
    # run that has recorded nothing falls back to the on-disk default.
    recorded = run_seed()
    if recorded is not None and recorded.is_file():
        return recorded
    if not settings.SEED_DIR.is_dir():
        return None
    candidates = sorted(settings.SEED_DIR.glob("*_description.md"))
    if not candidates:
        candidates = sorted(settings.SEED_DIR.glob("*.md"))
    return candidates[0].resolve() if candidates else None


def project_name_from_description(description_path):
    try:
        text = Path(description_path).read_text(encoding="utf-8")
    except OSError:
        text = ""
    for line in text.splitlines():
        if line.startswith("# "):
            slug = slugify(line[2:].strip())
            if slug:
                return slug
    stem = Path(description_path).stem
    if stem.endswith("_description"):
        stem = stem[: -len("_description")]
    return slugify(stem) or "app"


def resolve_output_path(output, description_path):
    if output:
        candidate = Path(output).expanduser()
        return candidate if candidate.is_absolute() else (settings.ROOT / candidate)
    return settings.PROJECTS_DIR / project_name_from_description(description_path)


_PROJECT_ROOT = None


def set_project_root(path=None):
    """Record the generated project root for this process; None returns to following
    `settings.ROOT`. Returns the previous value so a caller restores what it found.

    Only records the path; the folder is created when a task actually runs."""
    global _PROJECT_ROOT
    prev = _PROJECT_ROOT
    _PROJECT_ROOT = Path(path).expanduser().resolve() if path else None
    return _PROJECT_ROOT


def snapshot_project_root():
    """The redirect in force (None = "follow settings.ROOT")."""
    return _PROJECT_ROOT


def restore_project_root(value):
    return set_project_root(value)


def get_project_root():
    """Where generated projects live, resolved AT ACCESS TIME.

    Computing it at import would freeze the value to whichever settings object existed when
    the module was first imported. A harness
    (or a rerun) that moves `settings.ROOT` to a sandbox then keeps writing - and reading -
    the ORIGINAL tree: gates ask for files in a world they are not in, and the real repo
    absorbs writes nobody directed there. Following `settings.ROOT` unless an operator pinned
    a root explicitly is the same law `settings.model_for` and `watchers/_lib.board_root()`
    follow: state is read when it is used."""
    if _PROJECT_ROOT is not None:
        return _PROJECT_ROOT
    return board_project_root() or Path(settings.ROOT)


def _root_fact():
    return settings.board_path("project-root.txt")


def record_project_root(path):
    """Make the run's project root a BOARD fact: every watcher process resolves the same
    tree the strategy pinned, and a board never inherits another run's tree."""
    fact = _root_fact()
    fact.parent.mkdir(parents=True, exist_ok=True)
    fact.write_text(str(Path(path).expanduser().resolve()), encoding="utf-8")


def board_project_root():
    try:
        text = _root_fact().read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return Path(text) if text else None


def record_run_seed(path):
    """The run's seed is a BOARD fact like the project root: gates join slices to it."""
    fact = settings.board_path("seed.txt")
    fact.parent.mkdir(parents=True, exist_ok=True)
    fact.write_text(str(Path(path).resolve()), encoding="utf-8")


def run_seed():
    try:
        text = settings.board_path("seed.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return Path(text) if text else None


STAMP_NAME = ".swarm-run.json"


def _board_id():
    return str(Path(settings.board_path()).resolve())


def stamp_project_tree(root):
    """Name the run that owns a generated project tree (run identity lives WITH the
    tree): the board, the board's recorded seed, and the moment of adoption. A tree
    stamped for another seed is identifiable as foreign, and a tree stamped before the
    seed field existed falls to the orphan-directory check in root_adoption_conflict."""
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    seed = run_seed()
    (root / STAMP_NAME).write_text(json.dumps(
        {"board": _board_id(),
         "seed": str(seed.name) if seed is not None else "",
         "stamped_at": time.strftime("%Y-%m-%dT%H:%M:%S")}, indent=2),
        encoding="utf-8")


def root_adoption_conflict(root, slugs):
    """Why this run may NOT inherit an existing project root, or None when adoption is
    lawful. A board never inherits another run's tree; two shapes of silent inheritance
    are refused, both resolved from board facts and the tree's own stamp - no names,
    dates or cases are baked here:
      * the stamp records a seed and it is not this run's seed - the tree was planned
        for a different description whose title happened to slug to the same root;
      * the tree carries domain folders this board has no slice for - leftovers of an
        earlier run sharing the root name, which would ship beside this run's projects
        as a second, sourceless application nobody planned or gates. A domain folder is
        one that BUILDS (it carries a build marker of its own): a generator's scratch
        tree or a tool cache beside the real projects is not an application, and refusing
        one would block a run that owns its whole tree.
    A fresh root (absent) and the repo fallback (no pinned fact yet) are never conflicts.
    The remedy is operator-side and reversible: retire_tree() moves a foreign tree to
    projects/_retired/, or the run is relaunched with a root it owns."""
    root = Path(root)
    if not root.is_dir() or root.resolve() == Path(settings.ROOT).resolve():
        return None
    try:
        data = json.loads((root / STAMP_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    stamped_seed = str(data.get("seed") or "").strip()
    seed = run_seed()
    if stamped_seed and seed is not None and stamped_seed != seed.name:
        return (f"{root}: the tree is stamped for seed {stamped_seed!r} but this run's "
                f"seed is {seed.name!r} - a run never inherits another run's tree; "
                "retire it (retire_tree -> projects/_retired/) or relaunch with a root "
                "this run owns")
    base = root / settings.PROJECTS_SUBDIR
    if base.is_dir():
        orphans = sorted(d.name for d in base.iterdir()
                         if d.is_dir() and d.name[:1] not in "._" and d.name not in slugs
                         and _is_application(d))
        if orphans:
            return (f"{root}: the tree carries domain projects this board has no slice "
                    f"for ({', '.join(orphans)}) - leftovers of an earlier run sharing "
                    "the root name; retire them (retire_tree -> projects/_retired/) or "
                    "relaunch with a root this run owns")
    return None


def _is_application(folder):
    """A directory under the domain root that IS a deliverable application: it carries a
    build marker of its own. The join is a filesystem fact from the engine's toolchain table
    (stacks.BUILD_MARKERS - the same markers the stage-0 gates and the assembly entry scan
    use), never a name list: a generator's scratch tree, a tool cache or an unpacked working
    directory sits beside the real projects on every ecosystem, and calling one an orphan
    application refuses a run that owns its whole tree. A directory with a marker but no
    board slice is exactly what the adoption law exists to catch."""
    import stacks
    markers = getattr(stacks, "BUILD_MARKERS", ()) or ()
    try:
        return any((folder / name).is_file() for name in markers)
    except OSError:
        return False


def foreign_trees():
    """Top-level trees under projects/ this board does not own: no stamp, or another
    board's stamp. Names starting with `_` or `.` (the retired archive) are skipped."""
    base = Path(settings.PROJECTS_DIR)
    if not base.is_dir():
        return []
    mine = _board_id()
    current = board_project_root()
    out = []
    for tree in sorted(base.iterdir()):
        if not tree.is_dir() or tree.name[:1] in "_." or (current and tree.resolve() == current):
            continue
        try:
            owner = json.loads((tree / STAMP_NAME).read_text(encoding="utf-8")).get("board")
        except (OSError, ValueError):
            owner = None
        if owner != mine:
            out.append((tree, owner))
    return out


def retire_tree(tree):
    """Archive (never delete) a foreign tree under projects/_retired/. Returns the new path."""
    tree = Path(tree)
    target = Path(settings.PROJECTS_DIR) / "_retired" / f"{tree.name}-{time.strftime('%Y%m%dT%H%M%S')}"
    target.parent.mkdir(parents=True, exist_ok=True)
    tree.rename(target)
    return target


def project_root_for(project):
    """Root folder of one domain project: <generated root>/<PROJECTS_SUBDIR>/<project>."""
    return get_project_root() / settings.PROJECTS_SUBDIR / project


def task_path(project, path):
    """ONE resolver for a task record's `path` coordinate.

    The law: a task `path` is PROJECT-relative - the same coordinate the engine joins
    against everywhere (tdd_engine, the stage-0 gates, plan_gates' migration join) and
    the same one the gauntlet fixtures carry. A repo-spelled path (`services/<slug>/...`)
    copied into `path` would double the prefix, naming a file that can never exist and
    blocking the planner on a silent false negative: every
    consumer asks HERE.

    Normalization is proven arithmetic, never invention: the repo-spelled prefix is
    stripped only when it is exactly the project's own directory relative to a known
    base, so a path that means something else keeps its spelling untouched.
    """
    root = project_root_for(project)
    raw = str(path or "").strip().replace("\\", "/")
    if not raw or raw.startswith(("/", "~")):
        return root / raw if raw else root
    parts = Path(raw).parts
    # The repo spelling the carriers themselves print: <PROJECTS_SUBDIR>/<project>/...
    prefixes = [Path(settings.PROJECTS_SUBDIR) / str(project)]
    # plus the physical spelling, whatever root an operator or a world has mounted.
    for base in (settings.ROOT, get_project_root()):
        try:
            prefixes.append(Path(root).relative_to(base))
        except ValueError:
            continue
    for pre in (p.parts for p in prefixes):
        if pre and len(parts) > len(pre) and parts[:len(pre)] == pre:
            return root.joinpath(*parts[len(pre):])
    return root / raw
