#!/usr/bin/env python3
"""agent-ai-architect - obligation: exactly the domains the business description DIRECTED.

The directive is the slice's recorded quote, engine-verified verbatim - if no
slice demands AI, this watcher has nothing to wake for, ever (the phase is
skipped by OBSESSION of its own predicate, not by a scheduler if-branch). The
spec gate and the open-question stop belong to the spec, unchanged.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib  # noqa: E402
import settings  # noqa: E402
import ddd  # noqa: E402





# ---------- the run header: DATA ONLY ----------
# The markdown profile IS the system prompt (identity, law, scope, budget,
# witness); the session store records the agent display name, so attribution
# comes from the store, not from prose. This header is the machine-filled
# working set the profile cannot know - facts, no sentences about law.
def build_brief(slug):
    r = settings.COMPLETE_DIR.relative_to(settings.ROOT)
    d = settings.DOMAIN_DIR.relative_to(settings.ROOT)
    m = settings.CONTEXT_MAP_DIR.relative_to(settings.ROOT)
    verified, note = ddd.ai_required(slug)
    return ("DOMAIN: {s}\n"
            "STRATEGY: {r}/execution-strategy-{s}.json\n"
            "SLICE: {d}/domain-boundary-{s}.json\n"
            "MAP: {m}/context-map-{s}.json\n"
            "WRITE: {r}/ai-spec-{s}.json\n"
            "DIRECTIVE (engine-verified verbatim): {n}\n").format(
        s=slug, r=r, d=d, m=m, n=note if verified else "(engine could not verify)")


class Ai(_lib.Agent):
    role = 'agent-ai-architect'
    target_agent = settings.AI_AGENT
    max_calls = 8
    timeout = 900

    backend = "github"           # INDICATION: this watcher starts
                                 # .github/agents/<agent-id>.agent.md
                                 # (SWARM_BACKEND=opencode or --backend switches
                                 # the tree; the file is preflighted before billing)
    def _directed_slugs(self):
        import settings
        _lib._law_paths()
        import ddd
        out = []
        for f in sorted(Path(settings.DOMAIN_DIR).glob("domain-boundary-*.json")):
            slug = f.stem.removeprefix("domain-boundary-")
            directive = ddd.ai_directive(slug)
            if directive and directive.get("required"):
                out.append(slug)
        return out

    def wake(self):
        import settings
        _lib._law_paths()
        import ddd
        need = []
        for slug in self._directed_slugs():
            if not ddd.strategy_path(slug).is_file() \
                    or ddd.validate_strategy(slug) is not None:
                # upstream NOT ready: an absent strategy is silence, never a
                # duty to bill (validate_strategy vacuously passes missing files;
                # the old pipeline was saved by slug derivation - the watcher
                # must state readiness itself)
                continue
            if ddd.validate_ai_spec(slug) is not None:
                need.append(slug)
        return need

    def facts(self, key):
        _lib._law_paths()
        import ddd
        return {str(p): _lib.sha256(p) for p in (ddd.strategy_path(key),)}

    def brief(self, key):
        return build_brief(key)

    def gate(self, key):
        _lib._law_paths()
        import ddd
        return ddd.validate_ai_spec(key)


if __name__ == "__main__":
    sys.exit(Ai().main())
