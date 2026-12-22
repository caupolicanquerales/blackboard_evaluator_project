"""test_plan_gates/test_pt_text_policy.py: a draft is refused for facts, not for wording,
and the verdict does not depend on which stack the plan names."""
import json

import pytest

import plan_drafts
import settings
import task_queue
import tasks
from gauntlet_lib import gtask
from task_signals import _path_is_config_artifact
from typed_fields import norm_path


def _null_reject_unit(wording):
    return gtask("T2-851", "Widget", 2, deps=("T1-851",), intent=wording,
                 hints={"package": "com.demo", "implements": [], "dependencies": [],
                        "methods": [{"signature": "size() int", "returns": "int"}]})


@pytest.fixture
def default_policy(monkeypatch):
    monkeypatch.delenv("SWARM_TEXT_LAWS", raising=False)


def test_pt_wording_never_refuses_by_default(engine_world, default_policy):
    index = {"T1-851": gtask("T1-851", "Widget", 1)}
    for wording in ("Rejects null input", "Throws on null input", "Non-instantiable holder"):
        assert tasks.validate(_null_reject_unit(wording), index, planning=True) is None


def test_pt_the_detector_still_answers_under_enforcement(engine_world, monkeypatch):
    monkeypatch.setenv("SWARM_TEXT_LAWS", "enforce")
    index = {"T1-851": gtask("T1-851", "Widget", 1)}
    reason = tasks.validate(_null_reject_unit("Rejects null input"), index, planning=True)
    assert reason and "semantics" in reason


def test_pt_path_facts_hold_across_stacks(engine_world):
    assert _path_is_config_artifact("src/main/resources/application-prod.yml")
    assert not _path_is_config_artifact("src/config-loader.ts")
    assert norm_path("./.env") == ".env"


def test_pt_claim_refuses_a_single_file_defect_and_keeps_the_reason(engine_world,
                                                                    default_policy):
    path = task_queue.draft_path("ptslug", "root")
    path.parent.mkdir(parents=True, exist_ok=True)
    broken = gtask("T2-861", "Gadget", 2, project="ptslug")
    broken.pop("dependsOn")
    broken["dependsOn"] = []
    path.write_text(json.dumps([broken]), encoding="utf-8")
    try:
        problems, _ = task_queue.claim_draft("ptslug", "root")
        assert any("ast_hints" in line for line in problems), problems
        assert plan_drafts.refusal_reasons("ptslug", "root") == problems
    finally:
        path.unlink(missing_ok=True)
        plan_drafts.draft_meta_path("ptslug", "root").unlink(missing_ok=True)
