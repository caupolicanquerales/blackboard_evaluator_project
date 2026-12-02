#!/usr/bin/env python3
"""agent-strategy-architect - obligation: every mapped domain has a lawful execution strategy
AND its scaffold task is on the board (the §1.6 lesson: a plan without a
scaffold is unbootable - the wake condition refuses to call the phase done
while the export marker is missing).

Wake: maps are complete (mapping's artifact = my trigger), and some domain
either has no valid strategy yet or no queued scaffold task.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _lib  # noqa: E402
import settings  # noqa: E402
import workspace  # noqa: E402





# ---------- the run header: DATA ONLY ----------
# The markdown profile IS the system prompt (identity, law, scope, budget,
# witness); the session store records the agent display name, so attribution
# comes from the store, not from prose. This header is the machine-filled
# working set the profile cannot know - facts, no sentences about law.
def build_brief(project_root, runner=None):
    import ddd as _ddd
    slugs = sorted(f.stem.removeprefix("domain-boundary-")
                   for f in Path(_ddd.settings.DOMAIN_DIR).glob("domain-boundary-*.json"))
    return ("DOMAINS: {slugs}\n"
            "WRITE PER DOMAIN <slug>: {sdir}/execution-strategy-<slug>.json\n"
            "PROJECT ROOT PER DOMAIN: {pr}/services/<slug>/\n"
            "SCAFFOLD DRAFT: /tmp/tasks/T0-<slug>.json\n"
            "SCAFFOLD AGENT ID: {agent}\n"
            "QUEUE: python3 watchers/board.py --emit /tmp/tasks/T0-<slug>.json\n").format(
        slugs=", ".join(slugs),
        sdir=str(settings.COMPLETE_DIR.relative_to(settings.ROOT)),
        pr=str(project_root), agent=settings.STAGE_AGENTS[0])


class Strategy(_lib.Agent):
    role = 'agent-strategy-architect'
    target_agent = settings.ARCHITECT_STRATEGY_AGENT
    max_calls = 14
    timeout = 900
    RUNNER = f"python3 {Path(__file__).resolve().parent / 'board.py'}"

    backend = "github"           # INDICATION: this watcher starts
                                 # .github/agents/<agent-id>.agent.md
                                 # (SWARM_BACKEND=opencode or --backend switches
                                 # the tree; the file is preflighted before billing)
    def _slice_slugs(self):
        import settings
        out = []
        for f in sorted(Path(settings.DOMAIN_DIR).glob("domain-boundary-*.json")):
            out.append(f.stem.removeprefix("domain-boundary-"))
        return out

    def _maps_ready(self):
        _lib._law_paths()
        import ddd
        return bool(self._slice_slugs()) and ddd.validate_context_maps() is None

    def _missing(self):
        _lib._law_paths()
        import ddd, task_queue, settings
        need = []
        index = task_queue.load_index()
        for slug in self._slice_slugs():
            if not ddd.strategy_path(slug).is_file() \
                    or ddd.validate_strategy(slug) is not None:
                # EXISTENCE first: validate_strategy vacuously passes a missing file
                # (the old pipeline only avoided the trap by deriving slugs from the
                # strategy files themselves) - the watcher must not.
                need.append(slug)
                continue
            scaffold = any(str(t.get("project", "")) == slug
                           and str(t.get("export", "")) == settings.SCAFFOLD_EXPORT
                           for t in index.values())
            if not scaffold:
                need.append(slug)  # lawful strategy, unbootable board
        return need

    def wake(self):
        import settings
        _lib._law_paths()
        if not self._maps_ready():
            return []
        return ["strategies"] if self._missing() else []

    def facts(self, key):
        import settings
        return {str(p): _lib.sha256(p) for p in
                sorted(Path(settings.DOMAIN_DIR).glob("domain-boundary-*.json"))}

    def brief(self, key):
        description = workspace.resolve_seed(None)
        root = workspace.set_project_root(
            workspace.resolve_output_path(None, description))
        return build_brief(root, self.RUNNER)

    def gate(self, key):
        _lib._law_paths()
        import ddd, task_queue, settings
        reason = ddd.validate_strategy_coverage()
        if reason:
            return reason
        index = task_queue.load_index()
        for slug in self._slice_slugs():
            reason = ddd.validate_strategy(slug)
            if reason:
                return reason
            if not any(str(t.get("project", "")) == slug
                       and str(t.get("export", "")) == settings.SCAFFOLD_EXPORT
                       for t in index.values()):
                return f"no queued scaffold task for {slug} (the strategy must mint it)"
        return None


if __name__ == "__main__":
    sys.exit(Strategy().main())
