import re

from .base import Ecosystem


class Go(Ecosystem):
    key = "go"
    order = 60
    markers = ("go.mod",)
    test_suffixes = (".go",)
    source_suffixes = (".go",)

    def declared_type_names(self, text):
        return set(re.findall(r"\btype\s+(\w+)(?:\[[^\]]*\])?\s+(?:struct|interface)\b", text))

    def verify(self, root, mode):
        return ("go", "vet", "./...") if mode == "typecheck" else ("go", "build", "./...")

    def scoped_test(self, stem, test_path, root):
        return f"go test -run {stem} ./..."

    def suite_command(self, tokens, command):
        if "-run" not in tokens:
            return None
        i = tokens.index("-run")
        return " ".join(tokens[:i] + tokens[i + 2:]) or None

    def compile_probe(self, tokens, command):
        if tokens[:2] == ["go", "test"]:
            return " ".join(["go", "vet"] + tokens[2:])
        return None


ECOSYSTEMS = (Go(),)
