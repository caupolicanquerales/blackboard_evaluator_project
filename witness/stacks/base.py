"""The ecosystem adapter contract.

One adapter per build ecosystem. An adapter owns every fact and every grammar that is true
of its toolchain only: build markers, verify/test commands, smoke detection, import-gap
parsing, derived build output. Engine modules ask the registry (`stacks`) and never branch
on a language. Every method defaults to "not applicable", so an adapter declares only what
its toolchain really offers and an unknown stack is silent, never treated as another one.
"""
import pathlib


class Ecosystem:
    key = ""
    order = 1000               # marker priority: lowest wins when several markers match
    closure_order = 1000       # which import-gap parser grounds on a mixed tree
    markers = ()               # build manifests identifying the ecosystem
    wrappers = ()              # launcher scripts that must stay executable
    test_suffixes = ()         # test-file suffixes `scoped_test` accepts
    scoped_without_marker = False
    source_suffixes = ()       # source-file suffixes of the ecosystem's language
    source_dirs = ()           # production source roots, relative to the project
    build_output_dirs = ()     # regenerable output a killed build may leave half-written
    skip_dirs = ()             # output/dependency folders never scanned for sources
    corrupt_output_globs = ()  # dumps to scan for `corrupt_output_marks`
    corrupt_output_marks = ()
    corrupt_json_suffixes = () # JSON caches that are poisoned when unparsable
    migration_dirs = ()        # in-tree migration packages (they apply the schema themselves)
    migration_globs = ()       # conventional runner folders

    def matches(self, root):
        return any((pathlib.Path(root) / m).exists() for m in self.markers)

    def verify(self, root, mode):
        """argv for 'typecheck' | 'build' (None: nothing to run)."""
        return None

    def scoped_test(self, stem, test_path, root):
        """Shell command running ONE test file (None: no scoped shape)."""
        return None

    def suite_command(self, tokens, command):
        """The whole-suite form of one of THIS ecosystem's scoped commands (else None)."""
        return None

    def compile_probe(self, tokens, command):
        """A compile-only form of one of THIS ecosystem's suite commands (else None)."""
        return None

    def smoke(self, root):
        """The boot smoke contract {stack, class, command, entry, test_file} or None."""
        return None

    def claims_closure(self, root):
        return False

    def closure_gaps(self, root, slug, index):
        """Test references with no producer, grounded in the project's own tree."""
        return []

    def gap_path(self, gap):
        """Production path of the task closing one of `closure_gaps`."""
        return gap["file_path"]

    def canonicalize(self, root):
        """Deterministic behaviour-free tree normalizations; returns the change count."""
        return 0

    def test_imports(self, text):
        """Same-project names one test source imports (prompt context)."""
        return []

    def declared_dependencies(self, manifest):
        """(effective, imported) sets of `group:name` or `name` the manifest really declares;
        None when this adapter cannot read the format."""
        return None

    def declared_type_names(self, text):
        """Names of the types one source file declares, nested ones included."""
        return set()

    def external_types(self, root):
        """simple name -> fully qualified names offered by the dependencies."""
        return {}

    def builtin_type_names(self):
        """Type names the language provides without an import: never a planning hole."""
        return set()

    def strip_builtin_references(self, text):
        """Drop fully qualified runtime-library names from a diagnostic."""
        return text
