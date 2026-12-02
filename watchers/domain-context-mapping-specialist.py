#!/usr/bin/env python3
"""domain-context-mapping-specialist - obligation: every slice has a lawful context map.

Wake: at least one domain slice exists AND the map join is incomplete (the real
gate ddd.validate_context_maps decides, not a folder sniff). The artifact it
publishes is what wakes `strategy`.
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
def build_brief():
    return ("READ FOLDER: {dd}/\n"
            "WRITE FOLDER: {mm}/\n").format(
        dd=str(settings.DOMAIN_DIR.relative_to(settings.ROOT)),
        mm=str(settings.CONTEXT_MAP_DIR.relative_to(settings.ROOT)))


class Mapping(_lib.Agent):
    role = 'domain-context-mapping-specialist'
    target_agent = settings.MAPPING_AGENT
    max_calls = 10
    timeout = 900

    backend = "github"           # INDICATION: this watcher starts
                                 # .github/agents/<agent-id>.agent.md
                                 # (SWARM_BACKEND=opencode or --backend switches
                                 # the tree; the file is preflighted before billing)
    def _slices(self):
        import settings
        return sorted(Path(settings.DOMAIN_DIR).glob("domain-boundary-*.json"))

    def wake(self):
        import settings
        _lib._law_paths()
        import ddd
        if not self._slices():
            return []
        return [] if ddd.validate_context_maps() is None else ["maps"]

    def facts(self, key):
        return {str(p): _lib.sha256(p) for p in self._slices()}

    def brief(self, key):
        return build_brief()

    def gate(self, key):
        _lib._law_paths()
        import ddd
        return ddd.validate_context_maps()


if __name__ == "__main__":
    sys.exit(Mapping().main())
