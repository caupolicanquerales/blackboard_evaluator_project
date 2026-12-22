"""TypeScript import-gap scan over relative specifiers."""
import posixpath
import re
from pathlib import Path

TS_RELATIVE_RE = re.compile(r"^\.{1,3}[\w./-]*$")


def ts_gaps(service_root, slug, index):
    """TypeScript named imports from RELATIVE specifiers with no export behind them.

    Bare specifiers (`@scope/pkg`) are third-party and never gaps. A relative import is
    a gap when its target file (`.ts/.tsx/.js/index.ts` resolution) is missing, or exists
    without that named export while no queued producer writes it. The gap keeps the raw
    specifier and the importing folder so the emitted path lands beside its consumers.
    """
    import settings
    import tasks
    src = service_root / "src"
    main_files = [f for f in src.rglob("*.ts") if not f.name.endswith((".spec.ts", ".test.ts"))]
    exports = set()
    for f in main_files:
        text = f.read_text(encoding="utf-8", errors="ignore")
        exports |= set(re.findall(r"export\s+(?:default\s+)?(?:abstract\s+)?"
                                  r"(?:class|interface|enum|type|const|function)\s+(\w+)", text))
        for group in re.findall(r"export\s*\{([^}]+)\}", text):
            exports |= {part.strip().split(" as ")[-1].strip() for part in group.split(",") if part.strip()}
    producers = {tasks.exported_product(t) for t in index.values()
                 if t.get("project") == slug and isinstance(t.get("stage"), int)
                 and t["stage"] == settings.TDD_STAGE and tasks.exported_product(t)}
    missing = {}
    for f in src.rglob("*.spec.ts"):
        text = f.read_text(encoding="utf-8", errors="ignore")
        for group, spec in re.findall(
                r"import\s*(?:type\s*)?\{([^}]+)\}\s*from\s*['\"]([^'\"]+)['\"]", text):
            if not TS_RELATIVE_RE.match(spec):
                continue
            target = str(f.parent / spec)
            resolved = next((Path(target + ext) for ext in ("", ".ts", ".tsx", ".js", "/index.ts")
                             if Path(target + ext).is_file()), None)
            if resolved is None:
                tail = spec.split("/")[-1]
                missing.setdefault((spec, tail), {"class": tail, "package": spec,
                                                  "test": f.name,
                                                  "file_path": posixpath.normpath(
                                                      str(f.parent / spec)).replace(
                                                      str(service_root) + "/", "") + ".ts"})
                continue
            for part in group.split(","):
                name = part.strip().split(" as ")[0].strip()
                if not name or name in exports or name in producers:
                    continue
                missing.setdefault((spec, name), {"class": name, "package": spec,
                                                  "test": f.name,
                                                  "file_path": resolved.relative_to(service_root).as_posix()})
    return list(missing.values())
