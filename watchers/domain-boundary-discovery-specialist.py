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
import workspace  # noqa: E402
import ddd  # noqa: E402  (the law tree is on sys.path from _lib's import)
import prompts  # noqa: E402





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
            "WRITE SHAPE (skeleton with example values):\n{shape}"
            "===== BEGIN BUSINESS DESCRIPTION =====\n{c}\n"
            "===== END BUSINESS DESCRIPTION =====\n").format(
        p=path, dd=str(settings.display_path(settings.DOMAIN_DIR)), c=content,
        shape=prompts.writer_contract("domain-slice"))


class Discovery(_lib.Agent):
    role = 'domain-boundary-discovery-specialist'
    target_agent = settings.DISCOVERY_AGENT
    timeout = 900

    backend = "github"           # INDICATION: this watcher starts
                                 # .github/agents/<agent-id>.agent.md
                                 # (SWARM_BACKEND=opencode or --backend switches
                                 # the tree; the file is preflighted before billing)
    def _seeds(self):
        # the ONE resolver: --seed, then SWARM_SEED, then the first description on disk
        p = workspace.resolve_seed(self.seed)
        return [p] if p is not None and p.is_file() else []

    def wake(self):
        seeds = self._seeds()
        if not seeds:
            return []
        return [] if ddd.validate_domain_files() is None else ["boot"]

    def facts(self, key):
        return {str(p): _lib.sha256(p) for p in self._seeds()}

    def brief(self, key):
        seed = self._seeds()[0]
        workspace.record_run_seed(seed)
        return build_brief(seed)

    def gate(self, key):
        return ddd.validate_domain_files()


if __name__ == "__main__":
    sys.exit(Discovery().main())
