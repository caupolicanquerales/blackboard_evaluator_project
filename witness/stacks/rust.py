import re

from .base import Ecosystem


class Rust(Ecosystem):
    key = "rust"
    order = 70
    markers = ("Cargo.toml",)
    test_suffixes = (".rs",)
    source_suffixes = (".rs",)

    def declared_type_names(self, text):
        return set(re.findall(r"\b(?:struct|enum|trait)\s+(\w+)", text))

    def verify(self, root, mode):
        return ("cargo", "check") if mode == "typecheck" else ("cargo", "build")


ECOSYSTEMS = (Rust(),)
