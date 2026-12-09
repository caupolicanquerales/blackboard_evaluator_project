"""test_tdd_attribution/test_ta_assembly_rows.py: AS1-AS4 - the assembly contract rows are DATA in
each tech-stack skill's `stack-profile.json` (`assembly`), no longer a fourth registry in Python.

The legacy `assembly.STACKS` literal is frozen as gauntlet/fixtures/assembly_rows_legacy.json
(taken from the last commit that carried it); the profile-derived rows must reproduce it."""
import json

from ._shared import _REPO, assembly, settings

LEGACY = _REPO / "gauntlet" / "fixtures" / "assembly_rows_legacy.json"


def _flat(rows):
    return {fw: {k: (list(v) if isinstance(v, tuple) else v) for k, v in row.items()
                 if k != "not_applicable"} for fw, row in rows.items()}


def test_as1_profile_rows_match_the_legacy_registry(engine_world):
    import stack_profile
    legacy = json.loads(LEGACY.read_text(encoding="utf-8"))
    derived = _flat(stack_profile.assembly_rows())
    assert set(derived) == set(legacy), (sorted(derived), sorted(legacy))
    for framework, row in legacy.items():
        assert derived[framework] == row, (framework, set(row) ^ set(derived[framework]))
    assert _flat(assembly.STACKS) == legacy                     # assembly builds from the profiles
    assert not hasattr(assembly, "SKILL_FAMILY") or "STACKS" not in vars(assembly).get("__annotations__", {})


def test_as2_null_groups_report_not_applicable_instead_of_silence(engine_world, tmp_path):
    import stack_profile
    rows = stack_profile.assembly_rows()
    assert rows["java-springboot"]["not_applicable"] == []
    for framework in ("python-fastapi", "typescript-nestjs"):
        assert rows[framework]["not_applicable"] == ["slice", "base_config", "config_doc", "package"]
        assert "slice_markers" not in rows[framework]           # absent, and now SAID to be absent
    svc = tmp_path / "svc"
    (svc / "app").mkdir(parents=True)
    (svc / "tests").mkdir()
    (svc / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")
    (svc / "app" / "main.py").write_text("from fastapi import FastAPI\napp = FastAPI()\n", encoding="utf-8")
    (svc / "tests" / "test_smoke.py").write_text(
        "from fastapi.testclient import TestClient\ndef test_boot():\n    TestClient\n", encoding="utf-8")
    found = assembly.detect(svc)
    assert found and found["stack"] == "python-fastapi"
    assert found["not_applicable"] == ["slice", "base_config", "config_doc", "package"], found


def test_as3_unknown_framework_is_an_explicit_error_not_none(engine_world, tmp_path, monkeypatch):
    monkeypatch.setattr(assembly, "DETECTORS",
                        (lambda root: {"stack": "cobol-mainframe", "class": "T", "command": "true"},))
    found = assembly.detect(tmp_path)
    assert found is not None and found["skill"] is None
    assert any("cobol-mainframe" in p and "no `assembly` row" in p for p in found["problems"]), found


def test_as4_every_profile_declares_every_group_and_the_ratchet_is_empty(engine_world):
    import stack_profile
    assert stack_profile.assembly_problems() == []
    for name, prof in stack_profile._profiles().items():
        block = prof.get("assembly")
        if block is None:
            continue
        assert {g for g in stack_profile.ASSEMBLY_GROUPS} <= set(block), name
        assert all(block[g] is None or isinstance(block[g], dict) for g in stack_profile.ASSEMBLY_GROUPS)
    gaps = json.loads((_REPO / "gauntlet" / "fixtures" / "known_gaps.json").read_text(encoding="utf-8"))
    assert "assembly_absent" not in gaps
