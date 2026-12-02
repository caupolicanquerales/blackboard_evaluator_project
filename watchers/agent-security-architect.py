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
            "WRITE: {r}/security-spec-{s}.json\n").format(s=slug, r=r, d=d, m=m)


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
                # upstream NOT ready: an absent strategy must not be treated as
                # lawful (validate_strategy vacuously passes a missing file, so the
                # existence test is explicit - the old pipeline got this for free
                # because its slug list was derived from strategy files on disk).
                continue
            if ddd.security_waived(slug):
                continue        # waived by the description's own sentence
            reason = ddd.validate_security_spec(slug)
            if reason is None and ddd.security_open_questions(slug):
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
        paths = [ddd.strategy_path(key)]
        return {str(p): _lib.sha256(p) for p in paths}

    def brief(self, key):
        return build_brief(key)

    def gate(self, key):
        _lib._law_paths()
        import ddd
        if ddd.security_waived(key):
            return None
        return ddd.validate_security_spec(key)


if __name__ == "__main__":
    sys.exit(Security().main())
