"""Toolchain facts live in the `stacks` adapters; engine modules ask the registry."""
import ast
import sys
from pathlib import Path

import stacks

WITNESS = Path(__file__).resolve().parents[2] / "witness"


def test_engine_modules_name_no_build_manifest(engine_world):
    offenders = []
    for path in sorted(WITNESS.rglob("*.py")):
        if "stacks" in path.parts or "__pycache__" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and node.value in stacks.BUILD_MARKERS:
                offenders.append(f"{path.relative_to(WITNESS)}:{node.lineno} {node.value}")
    assert not offenders, "ask the stacks registry instead: " + ", ".join(offenders)


def test_a_new_adapter_file_is_discovered(engine_world, tmp_path):
    (tmp_path / "zigzag.py").write_text(
        "from stacks.base import Ecosystem\n"
        "class Zig(Ecosystem):\n"
        "    key = 'zig'\n"
        "    markers = ('build.zig',)\n"
        "ECOSYSTEMS = (Zig(),)\n", encoding="utf-8")
    stacks.__path__.append(str(tmp_path))
    try:
        assert "zig" in [eco.key for eco in stacks._discover()]
    finally:
        stacks.__path__.remove(str(tmp_path))
        sys.modules.pop("stacks.zigzag", None)
