import json
import re

from ..base import Ecosystem
from .gaps import ts_gaps


class Angular(Ecosystem):
    key = "angular"
    order = 40
    markers = ("angular.json",)
    test_suffixes = (".ts",)

    def verify(self, root, mode):
        return (("npx", "tsc", "--noEmit") if mode == "typecheck"
                else ("npx", "ng", "build", "--configuration", "development"))


class Node(Ecosystem):
    key = "node"
    order = 50
    closure_order = 30
    markers = ("package.json",)
    test_suffixes = (".ts", ".tsx", ".js", ".jsx", ".mjs")
    source_suffixes = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".vue", ".svelte")
    build_output_dirs = ("build", "out")
    skip_dirs = ("dist", "node_modules")
    corrupt_json_suffixes = (".tsbuildinfo",)
    migration_dirs = ("migrations", "src/migrations")
    migration_globs = ("migrations/*", "src/migrations/*")

    def declared_type_names(self, text):
        return set(re.findall(r"\b(?:class|interface|enum|type)\s+([A-Za-z_$][\w$]*)", text))

    def verify(self, root, mode):
        # typechecks only where TypeScript is configured; it always "builds"
        if mode == "typecheck":
            if (root / "tsconfig.json").exists() or (root / "tsconfig.app.json").exists():
                return ("npx", "tsc", "--noEmit")
            return None
        return ("npm", "run", "build")

    def declared_dependencies(self, manifest):
        try:
            package = json.loads(manifest.read_text(encoding="utf-8"))
            return ({name for key in ("dependencies", "devDependencies", "peerDependencies",
                                      "optionalDependencies")
                     for name in (package.get(key) or {})}, set())
        except (OSError, json.JSONDecodeError, AttributeError, TypeError):
            return set(), set()

    def scoped_test(self, stem, test_path, root):
        return f"npx jest {stem}"

    def suite_command(self, tokens, command):
        if tokens[:2] != ["npx", "jest"]:
            return None
        return " ".join(tokens[:2] + [t for t in tokens[2:] if t.startswith("-")])

    def compile_probe(self, tokens, command):
        return "npx tsc --noEmit" if tokens[:2] == ["npx", "jest"] else None

    def smoke(self, root):
        """NestJS probe: e2e spec compiled by the package's own test:e2e script."""
        manifest = root / "package.json"
        entry = root / "src" / "main.ts"
        if not manifest.is_file() or not entry.is_file():
            return None
        try:
            package = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        script = next((name for name in (package.get("scripts") or {})
                       if name.startswith("test:e2e") or name == "test-e2e"), None)
        test_root = root / "test"
        smoke = next(iter(sorted(test_root.rglob("*.e2e-spec.ts"))), None) if test_root.is_dir() else None
        if script is None or smoke is None:
            return None
        return {"stack": "typescript-nestjs", "class": smoke.name,
                "command": f"npm run {script}", "entry": entry, "test_file": smoke}

    def claims_closure(self, root):
        return (root / "package.json").is_file() and (root / "src").is_dir()

    def closure_gaps(self, root, slug, index):
        return ts_gaps(root, slug, index)

    def gap_path(self, gap):
        return gap.get("file_path") or "src/" + gap["package"].lstrip("./") + ".ts"


ECOSYSTEMS = (Angular(), Node())
