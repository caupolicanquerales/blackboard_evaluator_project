#!/usr/bin/env python3
"""agent-security-architect - obligation: every strategy'd domain has a lawful security spec,
unless the BUSINESS DESCRIPTION waived it (the engine-verified verbatim waiver -
this agent checks that itself; the skip is its obligation, not a scheduler
branch). Open questions STOP the phase: the wake condition treats a spec with
unanswered questions as unfinished work, exactly like the old fatal did - but
now it retries within the attempt ceiling and parks loudly instead of killing
the world.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib  # noqa: E402
import settings  # noqa: E402
import ddd  # noqa: E402  (the law tree is on sys.path from _lib's import)
import plan_obligations  # noqa: E402  (the ONE wake/gate predicate)
import spec_contracts  # noqa: E402
import prompts  # noqa: E402  (the state of the artifact this session owns)





# ---------- the run header: DATA ONLY ----------
# The markdown profile IS the system prompt (identity, law, scope, budget,
# witness); the session store records the agent display name, so attribution
# comes from the store, not from prose. This header is the machine-filled
# working set the profile cannot know - facts, no sentences about law.
def build_brief(slug):
    r = settings.display_path(settings.COMPLETE_DIR)
    d = settings.display_path(settings.DOMAIN_DIR)
    m = settings.display_path(settings.CONTEXT_MAP_DIR)
    head = ("DOMAIN: {s}\n"
            "STRATEGY: {r}/execution-strategy-{s}.json\n"
            "SLICE: {d}/domain-boundary-{s}.json\n"
            "MAP: {m}/context-map-{s}.json\n"
            "WRITE: {r}/security-spec-{s}.json\n").format(s=slug, r=r, d=d, m=m)
    return (head + prompts.spec_state_lines(slug, "security")
            + "SKILL TIERS (engine-resolved - read these paths, never glob or list "
              "a skills folder):\n" + prompts.skill_tier_map() + "\n")


class Security(_lib.Agent):
    role = 'agent-security-architect'
    target_agent = settings.SECURITY_AGENT
    timeout = 900

    backend = "github"           # INDICATION: this watcher starts
                                 # .github/agents/<agent-id>.agent.md
                                 # (SWARM_BACKEND=opencode or --backend switches
                                 # the tree; the file is preflighted before billing)
    def keys(self):
        return plan_obligations.keys(self.role)

    def obligation(self, key):
        return plan_obligations.obligation(self.role, key)

    def facts(self, key):
        # the obligation reads all three inputs: the waiver quote lives IN the
        # slice and the spec joins the strategy against the map, so a fix that
        # touches only the slice or the map must move the park's facts too
        return _lib.facts_of((ddd.strategy_path(key), ddd.domain_path(key),
                              ddd.context_map_path(key)))

    def brief(self, key):
        return build_brief(key)

    def blockers(self, key):
        """Unanswered open questions are an operator decision: a rewrite cannot move the
        verdict, so the park is held ON the question text instead of burning sessions."""
        contract = spec_contracts.contract_for_role(self.role)
        return [str(q) for q in (contract.open_questions(key) if contract else ())]


if __name__ == "__main__":
    sys.exit(Security().main())
