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
import prompts  # noqa: E402  (the state of the artifact this session owns)





# ---------- the run header: DATA ONLY ----------
# The markdown profile IS the system prompt (identity, law, scope, budget,
# witness); the session store records the agent display name, so attribution
# comes from the store, not from prose. This header is the machine-filled
# working set the profile cannot know - facts, no sentences about law.
def build_brief(slug):
    r = settings.COMPLETE_DIR.relative_to(settings.ROOT)
    d = settings.DOMAIN_DIR.relative_to(settings.ROOT)
    m = settings.CONTEXT_MAP_DIR.relative_to(settings.ROOT)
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
    max_calls = 8
    timeout = 900

    backend = "github"           # INDICATION: this watcher starts
                                 # .github/agents/<agent-id>.agent.md
                                 # (SWARM_BACKEND=opencode or --backend switches
                                 # the tree; the file is preflighted before billing)
    def _slugs(self):
        return sorted(f.stem.removeprefix("domain-boundary-")
                      for f in Path(settings.DOMAIN_DIR).glob("domain-boundary-*.json"))

    def _needs(self):
        need = []
        for slug in self._slugs():
            if not ddd.strategy_path(slug).is_file() \
                    or ddd.validate_strategy(slug) is not None:
                # upstream NOT ready: an absent strategy must not be treated as
                # lawful (validate_strategy vacuously passes a missing file, so the
                # existence test is explicit - the old pipeline got this for free
                # because its slug list was derived from strategy files on disk).
                continue
            if self.gate(slug) is not None:
                need.append(slug)
        return need

    def wake(self):
        return self._needs()

    def facts(self, key):
        # the obligation reads all three inputs: the waiver quote lives IN the
        # slice and the spec joins the strategy against the map, so a fix that
        # touches only the slice or the map must move the park's facts too
        return _lib.facts_of((ddd.strategy_path(key), ddd.domain_path(key),
                              ddd.context_map_path(key)))

    def brief(self, key):
        return build_brief(key)

    def gate(self, key):
        if ddd.security_waived(key):
            return None       # waived by the description's own sentence
        # the open-question stop is PART of the law, not only of the wake: a
        # schema-valid spec that still asks questions is unfinished work - if the
        # gate passed it, the run would reset its attempts and the wake would fire
        # again on the next tick forever, bypassing the park ceiling
        reason = ddd.validate_security_spec(key)
        if reason is None and ddd.security_open_questions(key):
            reason = "open questions unanswered"
        return reason


if __name__ == "__main__":
    sys.exit(Security().main())
