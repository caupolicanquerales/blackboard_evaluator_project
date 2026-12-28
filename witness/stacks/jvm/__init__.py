"""JVM ecosystems. Language-level hooks live on Maven only, so they run once per tree
even though Gradle shares the language."""
import re
from xml.etree import ElementTree

from ..base import Ecosystem
from . import classpath, gaps, imports, lang

JVM_SUFFIXES = (".java", ".kt", ".kts", ".scala")


class Maven(Ecosystem):
    key = "java-maven"
    order = 10
    closure_order = 10
    markers = ("pom.xml",)
    wrappers = ("mvnw",)
    test_suffixes = JVM_SUFFIXES
    source_suffixes = JVM_SUFFIXES + (".groovy",)
    source_dirs = ("src/main/java",)
    build_output_dirs = ("target",)
    skip_dirs = ("target",)
    corrupt_output_globs = ("target/surefire-reports/**/*.dumpstream",)
    corrupt_output_marks = ("Truncated class file", "Error while running fork",
                            "The forked VM terminated without properly saying goodbye")
    migration_globs = ("src/main/resources/db/migration/*", "src/main/resources/migrations/*")

    def verify(self, root, mode):
        return (("mvn", "-q", "-DskipTests", "compile") if mode == "typecheck"
                else ("mvn", "-q", "-DskipTests", "package"))

    def declared_dependencies(self, manifest):
        try:
            root = ElementTree.parse(manifest).getroot()
        except (ElementTree.ParseError, OSError):
            return set(), set()          # an unreadable pom declares nothing
        ns = root.tag[:root.tag.index("}") + 1] if root.tag.startswith("{") else ""

        def rows(path):
            for dep in root.findall("/".join(ns + part for part in path.split("/"))):
                yield (f"{(dep.findtext(ns + 'groupId') or '').strip()}:"
                       f"{(dep.findtext(ns + 'artifactId') or '').strip()}",
                       (dep.findtext(ns + "scope") or "").strip())

        return ({name for name, _ in rows("dependencies/dependency")},
                {name for name, scope in rows("dependencyManagement/dependencies/dependency")
                 if scope == "import"})

    def scoped_test(self, stem, test_path, root):
        return f"./mvnw -Dtest={stem} test"

    def suite_command(self, tokens, command):
        if not any(t.startswith("-Dtest=") for t in tokens):
            return None
        rest = [t for t in tokens if not t.startswith("-Dtest=")]
        return " ".join(rest) if "test" in rest else None

    def compile_probe(self, tokens, command):
        if "./mvnw" not in command and " mvn " not in f" {command} ":
            return None
        new = ["test-compile" if t == "test" else t for t in tokens]
        for i, tok in enumerate(new):
            if tok.endswith("mvnw") or tok.endswith("mvn"):
                new.insert(i + 1, "-q")
                break
        return " ".join(new)

    def smoke(self, root):
        """Spring Boot probe: @SpringBootTest smoke class + @SpringBootApplication entry."""
        test_root = root / "src" / "test" / "java"
        main_root = root / "src" / "main" / "java"
        if not (main_root.is_dir() and test_root.is_dir()):
            return None
        smoke = next((f for f in sorted(test_root.rglob("*Test*.java"))
                      if "@SpringBootTest" in _read(f)), None)
        annotated = [f for f in sorted(main_root.rglob("*.java"))
                     if "@SpringBootApplication" in _read(f)]
        entry = next((f for f in annotated if "public static void main" in _read(f)),
                     annotated[0] if annotated else None)
        if smoke is None or entry is None:
            return None
        runner = "./mvnw" if (root / "mvnw").is_file() else "mvn"
        return {"stack": "java-springboot", "class": smoke.name[:-5],
                "command": f"{runner} -Dtest={smoke.name[:-5]} test", "entry": entry,
                "test_file": smoke}

    def claims_closure(self, root):
        return (root / "src" / "test" / "java").is_dir() or any(
            (root / m).is_file() for m in lang.MARKERS)

    def closure_gaps(self, root, slug, index):
        return gaps.java_gaps(root, slug, index)

    def gap_path(self, gap):
        return f"src/main/java/{gap['package'].replace('.', '/')}/{gap['class']}.java"

    def canonicalize(self, root):
        return imports.repair_test_imports(root) or 0

    def test_imports(self, text):
        package = re.search(lang.PACKAGE_REGEX, text)
        if not package:
            return []
        own_pkg = ".".join(package.group(1).split(".")[:4])
        return sorted({m.split(".")[-1] for m in re.findall(
            r"import (?:static )?([" + re.escape(own_pkg) + r"\w.]*\.[A-Z][\w]*[\w.]*);", text)})

    def external_types(self, root):
        return classpath.external_type_index(root)

    def builtin_type_names(self):
        return imports.java_lang_names() | set(lang.JDK_TYPES)

    def declared_type_names(self, text):
        return set(re.findall(r"\b(?:class|interface|enum|record|object|trait)\s+([A-Z]\w*)", text))

    def strip_builtin_references(self, text):
        return re.sub(r"\b(?:java|javax|jakarta)\.[\w.]*", "", text)


class Gradle(Ecosystem):
    key = "java-gradle"
    order = 20
    markers = ("build.gradle", "build.gradle.kts")
    wrappers = ("gradlew",)
    test_suffixes = JVM_SUFFIXES + (".groovy",)
    source_dirs = ("src/main/java",)
    build_output_dirs = ("target", "build", "out")
    skip_dirs = ("target", "build")
    corrupt_output_globs = ("build/test-results/**/*.dumpstream",)

    def verify(self, root, mode):
        gradle = str(root / "gradlew") if (root / "gradlew").exists() else "gradle"
        return ((gradle, "compileJava", "-q") if mode == "typecheck"
                else (gradle, "build", "-q"))


def _read(path):
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


ECOSYSTEMS = (Maven(), Gradle())
