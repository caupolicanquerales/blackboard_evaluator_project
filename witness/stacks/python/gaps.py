"""Python import-gap scan (stdlib AST only - no grammar guessing)."""
import ast
import re

MAIN_ROOTS = ("src", "app", "backend")


def snake(name):
    """CamelCase to snake_case for python module/file names."""
    return re.sub(r"(?<=[a-z0-9])([A-Z])", r"_\1", name).lower()


def _new_module_path(module, module_files):
    """Best path for a module that does not exist yet: attach it to the nearest existing
    ancestor (sibling-module dir or package dir), else mirror under the roots in use."""
    parts = module.split(".")
    for cut in range(len(parts) - 1, 0, -1):
        prefix = ".".join(parts[:cut])
        tail = "/".join(parts[cut:]) + ".py"
        if prefix in module_files and module_files[prefix].endswith(".py"):
            return module_files[prefix][:-3] + "/" + tail
        inner = prefix + "."
        hosts = [p for m, p in module_files.items() if m.startswith(inner)]
        if hosts:
            return hosts[0].rsplit("/", 1)[0] + "/" + tail
    root = next((p.split("/")[0] for p in module_files.values()), "src")
    return "/".join([root, *parts]) + ".py"


def python_gaps(service_root, slug, index):
    """`from pkg.mod import Thing` / `import pkg.mod` with no module or symbol behind them.

    A reference is a gap only when its dotted module roots in a top-level package of THIS
    project, and neither an existing production module defines the symbol nor a queued
    stage-2 producer exports it. The gap's `package` is the dotted module; `class` is the
    missing symbol (or the missing module's own tail).
    """
    import settings
    import tasks
    main_roots = [service_root / d for d in MAIN_ROOTS if (service_root / d).is_dir()]
    defined, module_paths, module_files = set(), set(), {}
    for root in main_roots:
        for f in root.rglob("*.py"):
            if any(part in ("tests", "test", "__pycache__") for part in f.parts):
                continue
            try:
                dotted = ".".join(f.relative_to(root).with_suffix("").parts)
            except ValueError:
                continue
            if not dotted or dotted.split(".")[0] == "tests":
                continue
            module_paths.add(dotted)
            module_files[dotted] = f.relative_to(service_root).as_posix()
            try:
                tree = ast.parse(f.read_text(encoding="utf-8", errors="ignore"))
            except (SyntaxError, OSError):
                continue
            for node in getattr(tree, "body", []):
                if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    defined.add((dotted, node.name))
                elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                    for alias in node.names:
                        defined.add((dotted, alias.asname or alias.name.split(".")[0]))
    top_packages = {p.split(".")[0] for p in module_paths if p}
    producers = {tasks.exported_product(t) for t in index.values()
                 if t.get("project") == slug and isinstance(t.get("stage"), int)
                 and t["stage"] == settings.TDD_STAGE and tasks.exported_product(t)}
    missing = {}
    test_files = []
    for d in ("tests", "src/tests", "test"):
        folder = service_root / d
        if folder.is_dir():
            test_files += list(folder.rglob("test_*.py"))
    for f in test_files:
        try:
            tree = ast.parse(f.read_text(encoding="utf-8", errors="ignore"))
        except (SyntaxError, OSError):
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                if node.level:
                    continue  # test-local relative import: no production producer expected
                module = node.module or ""
                names = [a.asname or a.name.split(".")[0] for a in node.names if a.name != "*"]
            elif isinstance(node, ast.Import):
                module, names = "", []
                for alias in node.names:
                    if alias.name.split(".")[0] in top_packages:
                        module, names = alias.name, [alias.asname or alias.name.split(".")[0]]
            else:
                continue
            if not module or module.split(".")[0] not in top_packages:
                continue
            if module in module_paths:
                for name in names:
                    if (module, name) in defined or name in producers or (module, name) in missing:
                        continue
                    missing[(module, name)] = {"class": name, "package": module,
                                               "test": f.name,
                                               "file_path": module_files.get(module)}
            elif (module, module) not in missing:
                missing[(module, module)] = {"class": module.split(".")[-1], "package": module,
                                             "test": f.name,
                                             "file_path": _new_module_path(module, module_files)}
    return list(missing.values())
