#!/usr/bin/env python3
"""agent-performance-architect - obligation: every strategy'd domain has a lawful performance
spec (the unconditional floor: the phase never waives, matching the skill's own
law that a domain without a performance plan is sized by framework defaults).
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
            "WRITE: {r}/performance-spec-{s}.json\n").format(s=slug, r=r, d=d, m=m)
    return (head + prompts.spec_state_lines(slug, "performance")
            + "SKILL TIERS (engine-resolved - read these paths, never glob or list "
              "a skills folder):\n" + prompts.skill_tier_map() + "\n")


class Performance(_lib.Agent):
    role = 'agent-performance-architect'
    target_agent = settings.PERFORMANCE_AGENT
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
                # upstream NOT ready: an absent strategy is silence, never a
                # duty to bill (validate_strategy vacuously passes missing files;
                # the old pipeline was saved by slug derivation - the watcher
                # must state readiness itself)
                continue
            if self.gate(slug) is not None:
                need.append(slug)
        return need

    def wake(self):
        return self._needs()

    def facts(self, key):
        # the obligation reads all three inputs: the surface table joins the
        # strategy against the slice and the map, so a fix that touches only
        # the slice or the map must move the park's facts too
        return _lib.facts_of((ddd.strategy_path(key), ddd.domain_path(key),
                              ddd.context_map_path(key)))

    def brief(self, key):
        return build_brief(key)

    def gate(self, key):
        # the open-question stop is PART of the law, not only of the wake: a
        # schema-valid spec that still asks questions is unfinished work - if the
        # gate passed it, the run would reset its attempts and the wake would fire
        # again on the next tick forever, bypassing the park ceiling
        reason = ddd.validate_performance_spec(key)
        if reason is None and ddd.performance_open_questions(key):
            reason = "open questions unanswered"
        return reason


if __name__ == "__main__":
    sys.exit(Performance().main())
