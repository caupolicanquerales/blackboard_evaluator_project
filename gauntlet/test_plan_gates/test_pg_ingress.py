"""test_plan_gates/test_pg_ingress.py: the strategy `ingress` posture is optional-field-safe.

The strategy's `ingress.dedup_key` is an OPTIONAL field. It spells "no dedup identity" three
machine-equivalent ways - absent, null, or empty - and the dedup-identity rule already reads it
with `str(get('dedup_key') or '')`. A presence check that instead refused a present-but-null key
made ONE field "absent" to one rule and "illegal" to another, parking a lawful at-most-once
strategy whose own posture omits the key. A spelling a machine normalizes must never park the plan
tier or bill a repair round (the live run this pin reproduces: a strategy published null for
at-most-once, gated red, the whole plan tier blocked behind it).

Judged on the law's own function, in memory: reverting the falsy-means-absent normalization in
`_strategy_v2_problems` turns exactly the null/empty cases below red.
"""
from pathlib import Path

import plan_drafts
import settings

from ._shared import ddd

_V2 = ddd._security._strategy_v2_problems


def _dedup_problems(ingress):
    """Only the dedup_key findings, so the unrelated rules (delivery, correction, correlation)
    never mask whether the key's representation is accepted."""
    return [p for p in _V2({"ingress": ingress}, "s") if "dedup_key" in p]


def test_ingress_dedup_key_absent_null_or_empty_is_no_identity():
    """The three equivalent spellings of 'omit the key' are all lawful, at either posture."""
    for delivery in ("at-most-once", "at-least-once"):
        assert _dedup_problems({"delivery": delivery}) == []
        assert _dedup_problems({"delivery": delivery, "dedup_key": None}) == []
        assert _dedup_problems({"delivery": delivery, "dedup_key": ""}) == []
        assert _dedup_problems({"delivery": delivery, "dedup_key": "   "}) == []


def test_task_drafts_belong_to_their_board(monkeypatch, tmp_path):
    """Two boards on one machine never share the stage-0 draft channel."""
    monkeypatch.setattr(settings, "TMP_BASE", Path("/tmp"))
    for name in ("one", "two"):
        monkeypatch.setenv("SWARM_BOARD_DIR", str(tmp_path / name))
        assert plan_drafts.draft_dir().is_relative_to(tmp_path / name)
        assert plan_drafts.draft_dir() != plan_drafts.planner_draft_dir()


def test_ingress_wording_elsewhere_in_the_strategy_never_refuses():
    """Only typed fields are judged: prose that mentions (or disclaims) a concept is not one."""
    ingress = {"delivery": "at-least-once", "dedup_key": "message-id"}
    prose = "no correction concept; nothing is backfilled or superseded"
    assert _V2({"ingress": ingress, "assumptions": [prose]}, "s") == []


def test_ingress_dedup_key_when_set_must_be_a_string():
    """A key that IS set is still judged: a real non-empty string is lawful, a truthy
    non-string (a number, a list) is a genuine shape error and stays refused."""
    assert _dedup_problems({"delivery": "at-least-once", "dedup_key": "message-id"}) == []
    assert _dedup_problems({"delivery": "at-least-once", "dedup_key": 42}) != []
    assert _dedup_problems({"delivery": "at-least-once", "dedup_key": ["message-id"]}) != []
