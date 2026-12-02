#!/usr/bin/env python3
"""domain-boundary-discovery-specialist - the first watcher: its obligation is the EMPTY board.

Wake: a seed description exists and blackboard/domain/ holds no lawful slices.
It does not wait for a dispatcher's permission; an empty board IS the trigger,
and a full lawful board is silence. Its artifact (domain-boundary-<slug>.json
files) is what wakes `mapping` - the only handoff is the file itself.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib  # noqa: E402
import settings  # noqa: E402
from pathlib import Path  # noqa: E402





# ---------- the run header: DATA ONLY ----------
# The markdown profile IS the system prompt (identity, law, scope, budget,
# witness); the session store records the agent display name, so attribution
# comes from the store, not from prose. This header is the machine-filled
# working set the profile cannot know - facts, no sentences about law.
def build_brief(description_path=None, seed=None):
    if seed:
        sp = Path(seed)
        path = description_path or (sp if sp.is_absolute() else _lib.ROOT / sp)
    else:
        path = description_path or sorted(Path(settings.SEED_DIR).glob("*_description.md"))[0]
    try:
        content = Path(path).read_text(encoding="utf-8")
    except OSError:
        content = ""
    return ("SEED: {p}\n"
            "WRITE FOLDER: {dd}/\n"
            "===== BEGIN BUSINESS DESCRIPTION =====\n{c}\n"
            "===== END BUSINESS DESCRIPTION =====\n").format(
        p=path, dd=str(settings.DOMAIN_DIR.relative_to(settings.ROOT)), c=content)


class Discovery(_lib.Agent):
    role = 'domain-boundary-discovery-specialist'
    target_agent = settings.DISCOVERY_AGENT
    max_calls = 10
    timeout = 900

    backend = "github"           # INDICATION: this watcher starts
                                 # .github/agents/<agent-id>.agent.md
                                 # (SWARM_BACKEND=opencode or --backend switches
                                 # the tree; the file is preflighted before billing)
    def _seeds(self):
        if self.seed:                      # --seed FILE: the run chose the description
            p = Path(self.seed)
            p = p if p.is_absolute() else _lib.ROOT / p
            return [p] if p.is_file() else []
        import settings
        return sorted(Path(settings.SEED_DIR).glob("*_description.md"))

    def wake(self):
        import settings
        _lib._law_paths()
        import ddd
        seeds = self._seeds()
        if not seeds:
            return []
        return [] if ddd.validate_domain_files() is None else ["boot"]

    def facts(self, key):
        return {str(p): _lib.sha256(p) for p in self._seeds()}

    def brief(self, key):
        return build_brief(self._seeds()[0])

    def gate(self, key):
        _lib._law_paths()
        import ddd
        return ddd.validate_domain_files()


if __name__ == "__main__":
    sys.exit(Discovery().main())
