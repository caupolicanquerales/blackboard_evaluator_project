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
import ddd  # noqa: E402  (the law tree is on sys.path from _lib's import)
import task_queue  # noqa: E402
import prompts  # noqa: E402  (the engine-resolved skill tier map)
import spec_contracts  # noqa: E402  (the gap route lives with the registry, not here)
import workspace  # noqa: E402





# ---------- the run header: DATA ONLY ----------
# The markdown profile IS the system prompt (identity, law, scope, budget,
# witness); the session store records the agent display name, so attribution
# comes from the store, not from prose. This header is the machine-filled
# working set the profile cannot know - facts, no sentences about law.
def build_brief(project_root, runner=None):
    slugs = sorted(f.stem.removeprefix("domain-boundary-")
                   for f in Path(settings.DOMAIN_DIR).glob("domain-boundary-*.json"))
    index = task_queue.load_index()
    author, authored, unbootable = [], [], []
    for slug in slugs:
        if not ddd.strategy_path(slug).is_file() \
                or ddd.validate_strategy(slug) is not None:
            author.append(slug)          # nothing lawful exists: this one is written now
        else:
            authored.append(slug)
            if not any(str(t.get("project", "")) == slug
                       and str(t.get("export", "")) == settings.SCAFFOLD_EXPORT
                       for t in index.values()):
                unbootable.append(slug)  # lawful strategy, no scaffold task on the board
    remaining = ("the strategies above are lawful; the board only lacks the stage-0 "
                 f"scaffold records for: {', '.join(unbootable)}"
                 if not author and unbootable else "author the strategies listed above")
    head = ("DOMAINS: {slugs}\n"
            "AUTHOR THE STRATEGY FOR: {author}\n"
            "STRATEGY ALREADY LAWFUL ON THIS BOARD: {authored}\n"
            "SCAFFOLD TASK ABSENT FOR: {unbootable}\n"
            "STATE OF THIS RUN: {remaining}\n"
            "WRITE PER DOMAIN <slug>: {sdir}/execution-strategy-<slug>.json\n"
            "PROJECT ROOT PER DOMAIN: {pr}/{sub}/<slug>/\n"
            "SCAFFOLD DRAFT: {dd}/T0-<slug>.json\n"
            "SCAFFOLD AGENT ID: {agent}\n"
            "QUEUE: python3 watchers/board.py --emit {dd}/T0-<slug>.json\n").format(
        slugs=", ".join(slugs) or "none",
        author=", ".join(author) or "none",
        authored=", ".join(authored) or "none",
        unbootable=", ".join(unbootable) or "none",
        remaining=remaining,
        dd=str(Path(ddd.tmp_base()) / "tasks"),
        sdir=str(settings.COMPLETE_DIR.relative_to(settings.ROOT)),
        pr=str(project_root), agent=settings.STAGE_AGENTS[0],
        sub=settings.PROJECTS_SUBDIR)
    # appended AFTER formatting: tree data must never be run through .format(), and the
    # strategy role is the ONE role that decides the stack - so nothing upstream can resolve
    # these paths for it. Without the map it discovers the tiers by trial (15 skill + 5 glob
    # + 14 bash calls, killed before writing): `java-springboot` is the assembly tier while
    # `java-springboot3` carries the pins, and two names exist under both tiers.
    head += ("SKILL TIERS (engine-resolved from the tree - read these paths, never glob or "
             "list a skills folder):\n" + prompts.skill_tier_map() + "\n")
    # appended AFTER formatting: a question's text is arbitrary and must never be run
    # through .format() (a brace in it would raise or silently eat the brief)
    gaps = [f"  - {slug} <- the {name} spec asks: {q[:220].replace('{', '<').replace('}', '>')}"
            for slug in slugs for name, q in spec_contracts.unrouted_gaps(slug)]
    if gaps:
        head += ("GAPS ROUTED BACK TO PHASE 1 (a lawful spec asked something its inputs "
                 "never state; the spec author cannot edit your file):\n"
                 + "\n".join(gaps) + "\n")
    return head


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
        out = []
        for f in sorted(Path(settings.DOMAIN_DIR).glob("domain-boundary-*.json")):
            out.append(f.stem.removeprefix("domain-boundary-"))
        return out

    def _maps_ready(self):
        return bool(self._slice_slugs()) and ddd.validate_context_maps() is None

    def _missing(self):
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
            elif spec_contracts.unrouted_gaps(slug):
                # A lawful spec asked a question its own inputs never stated. The spec author
                # may not edit the strategy (its grants name only its own artifact), so the
                # gap is phase 1's to route: answer it from the description, or record that
                # the description does not state it. Silent here would mean the board stalls
                # forever behind a `done` phase and a parked spec.
                need.append(slug)
        return need

    def wake(self):
        if not self._maps_ready():
            return []
        return ["strategies"] if self._missing() else []

    def facts(self, key):
        # the obligation joins slices to maps AND mints tasks from them: a park
        # caused by a bad context map must open when a human repairs the MAP -
        # hashing only the slices left that park shut forever.
        # The specs are hashed too, because a routed gap is now part of the obligation:
        # a spec that closes (or files) a question must re-open this role's park, and a
        # strategy that records the routing changes its own bytes - so neither can spin.
        return _lib.facts_of(sorted(Path(settings.DOMAIN_DIR).glob("domain-boundary-*.json"))
                             + sorted(Path(settings.CONTEXT_MAP_DIR).glob("context-map-*.json"))
                             + sorted(Path(settings.COMPLETE_DIR).glob("*-spec-*.json")))

    def brief(self, key):
        description = workspace.resolve_seed(None)
        root = workspace.set_project_root(
            workspace.resolve_output_path(None, description))
        return build_brief(root, self.RUNNER)

    def blockers(self, key):
        """This role's own gate verdicts, verbatim.

        Recorded in the park so a rewrite that leaves the strategy just as unlawful cannot
        buy another session (2026-12-03: two strategy rewrites, each one moving the fact
        hash, each one re-billing against the same missing `tech_stack`). The verdict TEXT is
        the identity: the gate names the file and the field, so the same defect prints the
        same string whatever else changed."""
        out = []
        for slug in self._slice_slugs():
            verdict = ddd.validate_strategy(slug)
            if verdict:
                out.append(str(verdict))
        return out

    def route(self, reason):
        """Who owns an artifact a refusal names (derived from the profiles, never a table)."""
        return spec_contracts.waiting_on(reason)

    def gate(self, key):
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
