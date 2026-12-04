"""spec_contracts - the registry every spec-producing architect joins in ONE place.

Before this module, each spec gate was bespoke three times over: a validator in
ddd, a watcher script, and a block of gauntlet checks (S, PG, SA, SB...) written
AGAIN per spec. Adding a fourth spec producer meant copying 100+ lines of test
logic, and the copies drifted (open questions stopped one phase and silently
passed another; facts hashed one input while the gate joined three).

A SpecContract is pure DATA + three callables resolved by name from ddd:
  spec_path(slug) / validate(slug) / open_questions(slug)
so the gauntlet can iterate registered contracts instead of per-spec prose:
absent artifact, required sections, closed token vocabulary, realization leaks,
the open-question stop, duty closure, --replan archival and the wake/gate
agreement of the owning watcher are ALL verified generically.

Adding an architect (say agent-data-architect) requires exactly:
  1. one SpecContract entry here (its ddd trio follows the established naming),
  2. a valid artifact fixture in gauntlet/fixtures/ (<prefix>-<slug>.json).
Zero new test logic - and zero old test logic silently stops covering it.
"""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional, Sequence, Tuple
import json
import re
from pathlib import Path

import ddd
import settings

# the tree name, once (2026-12-04 audit: every consumer restated ".opencode/skills"
# by hand - the relative form is root-independent, which is what makes it safe to
# compute at import: the value is the same under every world's settings.ROOT)
_SKILL_REL = settings.SKILLS_REL

REPO = Path(__file__).resolve().parents[1]
FIXTURES = REPO / "gauntlet" / "fixtures"

# The refusal substrings the generic suite asserts on. They are LAW text (the
# messages ddd and the watchers emit), not test chatter: renaming a message is a
# contract change and must fail the gauntlet exactly like a broken gate.
EX_ABSENT = "spec not found"
EX_SHELL = "missing keys"
EX_CLOSED_TOKEN = "outside the closed"
EX_REALIZATION_LEAK = "REALIZATION"
EX_DUTY_OPEN = "duties is empty"
EX_OPEN_QUESTIONS = "open question"


@dataclass(frozen=True)
class SpecContract:
    """One spec-producing role's whole behavioral shape, as data.

    Fields named exactly as the redesign asked: artifact_prefix, required_sections,
    closed_token_skill_path, forbidden_realization_terms, duty_claim_target_stage;
    the rest resolves the ddd trio and the fixture pair the suite mutates."""
    name: str                                # registry key: "security" | "performance" | "ai"
    watcher: str                             # watchers/<watcher>.py and its Agent.role
    artifact_prefix: str                     # blackboard/complete/<prefix>-<slug>.json
    required_sections: Tuple[str, ...]       # the schema keys the gate demands VERBATIM
    closed_token_skill_path: Optional[str]   # the SKILL.md carrier of the vocabulary (None: constant)
    closed_tokens: Optional[Callable[[], frozenset]]  # live parser (None: forbidden_token_probe None)
    tokens_at: Tuple[str, str]               # (section, field) whose entry carries a capability token
    forbidden_realization_terms: Tuple[str, ...]      # one probe term is injected into the text field
    leak_probe_at: Tuple[str, str]           # (section, text field) the probe term lands in
    duty_claim_target_stage: int             # the stage the plan must schedule the claiming unit at
    leak_probe_expect: str = EX_REALIZATION_LEAK      # the refusal word that probe must earn
    fixture_slug: str = "ai-chat-agent"      # the domain the valid/invalid fixtures encode
    waivable: bool = False                   # description-verified waiver skips the obligation
    trigger: Optional[Callable[[str], bool]] = None  # extra wake predicate (AI's directive)

    # --- the ddd trio, resolved by the established naming law -------------------
    @property
    def _spec_path(self):
        return getattr(ddd, f"{self.name}_spec_path")

    @property
    def _validate(self):
        return getattr(ddd, f"validate_{self.name}_spec")

    @property
    def _open_questions(self):
        return getattr(ddd, f"{self.name}_open_questions")

    def path(self, slug):
        return self._spec_path(slug)

    def validate(self, slug):
        return self._validate(slug)

    def open_questions(self, slug):
        return self._open_questions(slug)

    def fixture(self, slug=None):
        """The versioned valid artifact the suite copies and mutates."""
        return FIXTURES / f"{self.artifact_prefix}-{slug or self.fixture_slug}.json"

    @property
    def replan_moved_key(self):
        """plan_board.replan_domain's archival key for this artifact (security's is
        the legacy "spec"; the phases added after it key by their own name)."""
        return "spec" if self.name == "security" else self.name

    def installed(self, slug):
        """Place this contract's valid fixture as the domain's live artifact."""
        import shutil
        dst = self.path(slug)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(self.fixture(), dst)
        return dst


SECURITY = SpecContract(
    name="security",
    watcher=settings.SECURITY_AGENT,
    artifact_prefix="security-spec",
    required_sections=tuple(ddd.SECURITY_SPEC_KEYS),
    closed_token_skill_path=f"{_SKILL_REL}/architect-practices/security-strategy/SKILL.md",
    closed_tokens=ddd._security_capability_tokens,
    tokens_at=("duties", "capability"),
    forbidden_realization_terms=("@PreAuthorize",),
    leak_probe_at=("duties", "obligation"),
    duty_claim_target_stage=2,
    waivable=True,
)

PERFORMANCE = SpecContract(
    name="performance",
    watcher=settings.PERFORMANCE_AGENT,
    artifact_prefix="performance-spec",
    required_sections=tuple(ddd.PERFORMANCE_SPEC_KEYS),
    closed_token_skill_path=f"{_SKILL_REL}/architect-practices/performance-strategy/SKILL.md",
    closed_tokens=ddd._performance_capability_tokens,
    tokens_at=("duties", "capability"),
    forbidden_realization_terms=("@Cacheable",),
    leak_probe_at=("duties", "obligation"),
    duty_claim_target_stage=2,
)

AI = SpecContract(
    name="ai",
    watcher=settings.AI_AGENT,
    artifact_prefix="ai-spec",
    required_sections=tuple(ddd.AI_SPEC_KEYS),
    closed_token_skill_path=f"{_SKILL_REL}/architect-practices/ai-strategy/SKILL.md",
    closed_tokens=lambda: frozenset(ddd.AI_CAPABILITY_TOKENS),
    tokens_at=("capabilities", "capability"),
    # the AI gate bans two classes: the shared realization scan and, on top,
    # TRANSPORT names - the delivery SHAPE belongs to the spec, the protocol
    # belongs to the architect's mapping table (2026-11-19 operator review)
    forbidden_realization_terms=("SSE",),
    leak_probe_at=("capabilities", "requirement"),
    leak_probe_expect="TRANSPORT",
    duty_claim_target_stage=2,
    trigger=lambda slug: bool((ddd.ai_directive(slug) or {}).get("required")),
)

SPEC_CONTRACTS = {c.name: c for c in (SECURITY, PERFORMANCE, AI)}


def iter_contracts():
    """Stable iteration order for the parameterized suite."""
    return [SPEC_CONTRACTS[n] for n in sorted(SPEC_CONTRACTS)]


def contract_for_role(role):
    """The contract an owning watcher role registered (None when the role is not
    a spec producer)."""
    return next((c for c in SPEC_CONTRACTS.values() if c.watcher == role), None)


# ---------------------------------------------------------------- gap routing
# An open question in a lawful spec is that spec author's structural statement that the
# fact is NOT in its inputs: its own law says file a question, never invent a number.
# So the answer belongs to the phase that produced those inputs - phase 1 - and the board
# must carry the route, because the spec role is not permitted to edit phase 1's artifact.
# Without this the gap had no awake owner: the spec role refused, parked, and the strategy
# role reported DONE (2026-12-03 live run: "retention period ... needs the strategy input
# that states it", and the description states no retention rule at all).

GAP_ID_PREFIX = "GAP:"
GAP_KEYS = ("id", "spec", "was", "decision")


def open_gaps(slug):
    """[(spec name, question)] for every registered spec that is LAWFUL and still asks.

    Iterated from the registry, so a spec role added later is routed automatically: no
    engine edit. A spec that does not validate yet is NOT a gap - that is its own author's
    unfinished work, not a missing input."""
    out = []
    for c in iter_contracts():
        if c.trigger and not c.trigger(slug):
            continue
        waiver = getattr(ddd, f"{c.name}_waived", None)
        if c.waivable and waiver and waiver(slug):
            continue
        if c.validate(slug) is not None:
            continue
        for q in (c.open_questions(slug) or []):
            out.append((c.name, str(q)))
    return out


def recorded_gaps(slug):
    """The spec names phase 1 has already routed, read from its OWN artifact.

    The strategy schema is closed (a new key is schema-fatal and re-plans the domain), so
    the escalation rides `assumptions_resolved`, the field phase 1 already uses to record
    how a planning-blocking ambiguity was decided."""
    try:
        rows = json.loads(ddd.strategy_path(slug).read_text(encoding="utf-8"))
    except (OSError, ValueError, AttributeError):
        return set()
    done = set()
    for row in (rows.get("assumptions_resolved") or []) if isinstance(rows, dict) else []:
        if not isinstance(row, dict):
            continue
        spec = str(row.get("spec", "")).strip()
        if spec:
            done.add(spec)
        elif str(row.get("id", "")).startswith(GAP_ID_PREFIX):
            done.add(str(row["id"])[len(GAP_ID_PREFIX):].split(":")[0])
    return done


def unrouted_gaps(slug):
    """Gaps a lawful spec filed that phase 1 has not routed yet - the wake condition for
    the strategy role, and self-limiting: once the entry exists, nobody re-bills."""
    done = recorded_gaps(slug)
    return [(name, q) for name, q in open_gaps(slug) if name not in done]


def gap_entry(spec_name, question, decision):
    """The strategy-side record of one routed gap, in the shape `assumptions_resolved`
    already carries (id / was / decision) plus the `spec` key the route matches on."""
    return {"id": f"{GAP_ID_PREFIX}{spec_name}", "spec": spec_name,
            "was": str(question)[:400], "decision": str(decision)[:600]}


# ------------------------------------------------- blocker routing (consumer -> producer)
# A refusal that says only "wrote no draft file" reports a SYMPTOM. The board cannot join
# on prose, so the party who owns the fix vanishes from the record: live 2026-12-03 the
# planner stopped 4 times for one reason (phase 1 named no stack), the ledger read
# "the planning session wrote no draft file", ZERO gaps were recorded, and phase 1's owner
# woke only by its own cadence - never because of the refusal it should have received.
#
# The route below is DERIVED, never tabulated: the artifact comes from the refusal text, the
# producer from each profile's own write grants plus the output declaration in its body
# (`agent_profiles`). A new artifact type therefore routes itself the day its profile is
# written, which is the same registry property this module exists to provide.
ARTIFACT_NOTE_RE = re.compile(r"[A-Za-z0-9_.\-]*[A-Za-z0-9_\-]\.(?:json|md)\b")
BLOCKER_KEYS = ("artifact", "producer", "verdict")


def blockers_in(note):
    """[{artifact, producer, verdict}] for every board artifact a refusal names.

    Artifacts with NO derivable producer are dropped rather than guessed: a draft file in
    the scratch channel and a queue record belong to the engine, not to a role, and naming a
    wrong owner is worse than naming none - it sends a human to the wrong watcher."""
    import agent_profiles
    out, seen = [], set()
    for name in ARTIFACT_NOTE_RE.findall(str(note or "")):
        base = name.rsplit("/", 1)[-1]
        if not base or base in seen:
            continue
        seen.add(base)
        producers = agent_profiles.producer_for(base)
        if not producers:
            continue
        out.append({"artifact": base, "producer": "/".join(producers),
                    "verdict": str(note)[:240]})
    return out


def waiting_on(note):
    """`watchers/<producer>.py` for each blocker, '' when the owner is unknowable.

    The tail is a POINTER to a runnable watcher, matching the project's refusal law (every
    stop names the watcher to run, never a scheduler), and it is deliberately free text: the
    wake itself is not driven here. The producer's watcher consults the same gate that
    produced the verdict, so it wakes on the defect directly - routing makes the wait
    legible, it does not add a second owner to notify."""
    return ", ".join(f"waiting on watchers/{b['producer'].split('/')[0]}.py"
                     for b in blockers_in(note))
