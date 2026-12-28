import re

from .base import Ecosystem


class Flutter(Ecosystem):
    key = "flutter"
    order = 30
    markers = ("pubspec.yaml",)
    source_suffixes = (".dart",)

    def declared_type_names(self, text):
        return set(re.findall(r"\b(?:class|enum|mixin)\s+([A-Za-z_]\w*)", text))

    def verify(self, root, mode):
        return ("flutter", "analyze") if mode == "typecheck" else ("flutter", "build", "bundle")


ECOSYSTEMS = (Flutter(),)
