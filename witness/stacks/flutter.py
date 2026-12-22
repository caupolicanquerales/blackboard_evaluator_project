from .base import Ecosystem


class Flutter(Ecosystem):
    key = "flutter"
    order = 30
    markers = ("pubspec.yaml",)

    def verify(self, root, mode):
        return ("flutter", "analyze") if mode == "typecheck" else ("flutter", "build", "bundle")


ECOSYSTEMS = (Flutter(),)
