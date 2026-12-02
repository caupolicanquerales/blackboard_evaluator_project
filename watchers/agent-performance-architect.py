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





# ---------- the run header: DATA ONLY ----------
# The markdown profile IS the system prompt (identity, law, scope, budget,
# witness); the session store records the agent display name, so attribution
# comes from the store, not from prose. This header is the machine-filled
# working set the profile cannot know - facts, no sentences about law.
def build_brief(slug):
    r = settings.COMPLETE_DIR.relative_to(settings.ROOT)
    d = settings.DOMAIN_DIR.relative_to(settings.ROOT)
    m = settings.CONTEXT_MAP_DIR.relative_to(settings.ROOT)
    return ("DOMAIN: {s}\n"
            "STRATEGY: {r}/execution-strategy-{s}.json\n"
            "SLICE: {d}/domain-boundary-{s}.json\n"
            "MAP: {m}/context-map-{s}.json\n"
            "WRITE: {r}/performance-spec-{s}.json\n").format(s=slug, r=r, d=d, m=m)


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
        import settings
        return sorted(f.stem.removeprefix("domain-boundary-")
                      for f in Path(settings.DOMAIN_DIR).glob("domain-boundary-*.json"))

    def _needs(self):
        _lib._law_paths()
        import ddd
        need = []
        for slug in self._slugs():
            if not ddd.strategy_path(slug).is_file() \
                    or ddd.validate_strategy(slug) is not None:
                # upstream NOT ready: an absent strategy is silence, never a
                # duty to bill (validate_strategy vacuously passes missing files;
                # the old pipeline was saved by slug derivation - the watcher
                # must state readiness itself)
                continue
            reason = ddd.validate_performance_spec(slug)
            if reason is None and ddd.performance_open_questions(slug):
                reason = "open questions unanswered"
            if reason is not None:
                need.append(slug)
        return need

    def wake(self):
        import settings
        _lib._law_paths()
        return self._needs()

    def facts(self, key):
        _lib._law_paths()
        import ddd
        return {str(ddd.strategy_path(key)): _lib.sha256(ddd.strategy_path(key))}

    def brief(self, key):
        return build_brief(key)

    def gate(self, key):
        _lib._law_paths()
        import ddd
        return ddd.validate_performance_spec(key)


if __name__ == "__main__":
    sys.exit(Performance().main())
