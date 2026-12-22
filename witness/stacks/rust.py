from .base import Ecosystem


class Rust(Ecosystem):
    key = "rust"
    order = 70
    markers = ("Cargo.toml",)
    test_suffixes = (".rs",)

    def verify(self, root, mode):
        return ("cargo", "check") if mode == "typecheck" else ("cargo", "build")


ECOSYSTEMS = (Rust(),)
