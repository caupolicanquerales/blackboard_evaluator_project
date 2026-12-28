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
import plan_obligations  # noqa: E402  (the ONE wake/gate predicate)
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
    refusals = []
    for slug in slugs:
        # ONE lawful-strategy predicate, the gate's own: `strategy_ready` = file present AND
        # `validate_strategy` clean AND the observability floor clean. The brief used to re-derive
        # "lawful" from `validate_strategy(slug) is not None` alone, which SILENTLY dropped the
        # floor leg - a schema-valid strategy whose step log is neither metered nor declared
        # uncounted was briefed as "STRATEGY ALREADY LAWFUL", the session then wrote nothing, and
        # the gate refused it identically, parking the whole plan tier on a defect the brief hid.
        if not plan_obligations.strategy_ready(slug):
            author.append(slug)          # this strategy needs this role's work now
            # carry WHY, so the session has an actionable line, not a silence. A missing file has
            # no verdict (validate vacuously passes); a present-but-refused one names the leg.
            for verdict in (ddd.validate_strategy(slug), plan_obligations.strategy_floor(slug)):
                if verdict:
                    refusals.append(f"  - {slug}: {str(verdict)[:600]}")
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
            "QUEUE: python3 {cli} --emit {dd}/T0-<slug>.json\n").format(
        slugs=", ".join(slugs) or "none",
        author=", ".join(author) or "none",
        authored=", ".join(authored) or "none",
        unbootable=", ".join(unbootable) or "none",
        remaining=remaining,
        dd=str(settings.display_path(task_queue.draft_dir())),
        sdir=str(settings.display_path(settings.COMPLETE_DIR)),
        pr=str(project_root), agent=settings.STAGE_AGENTS[0],
        cli=runner or settings.BOARD_CLI,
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
    # appended AFTER formatting: a refusal line is arbitrary text and must never be run
    # through .format(). This is the same verdict the gate returns, handed verbatim to the
    # session so a repair pass fixes the named defect instead of reporting "already lawful".
    if refusals:
        head += ("GATE REFUSALS ON THE STRATEGIES ABOVE (write the fix into the strategy "
                 "file itself; the gate re-validates after your session):\n"
                 + "\n".join(refusals) + "\n")
    return head


class Strategy(_lib.Agent):
    role = 'agent-strategy-architect'
    target_agent = settings.ARCHITECT_STRATEGY_AGENT
    timeout = 900
    RUNNER = settings.BOARD_CLI

    backend = "github"           # INDICATION: this watcher starts
                                 # .github/agents/<agent-id>.agent.md
                                 # (SWARM_BACKEND=opencode or --backend switches
                                 # the tree; the file is preflighted before billing)
    def _slice_slugs(self):
        return plan_obligations.slugs()

    def keys(self):
        return plan_obligations.keys(self.role)

    def obligation(self, key):
        return plan_obligations.obligation(self.role, key)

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
        # Adoption BEFORE billing: a root a previous run left (stamped for another seed,
        # or carrying domain trees this board has no slice for) must stop the phase with
        # an operator-verdict park, not silently host this run beside the orphan. The
        # base loop turns this raise into a park carrying the text - zero sessions.
        conflict = workspace.root_adoption_conflict(root, self._slice_slugs())
        if conflict:
            raise RuntimeError(conflict)
        workspace.record_project_root(root)   # a board fact only; stage 0 creates the folder
        return build_brief(root, self.RUNNER)

    def blockers(self, key):
        """This role's own gate verdicts, verbatim.

        Recorded in the park so a rewrite that leaves the strategy just as unlawful cannot
        buy another session (2026-12-03: two strategy rewrites, each one moving the fact
        hash, each one re-billing against the same missing `tech_stack`). The verdict TEXT is
        the identity: the gate names the file and the field, so the same defect prints the
        same string whatever else changed. The floor leg is part of the identity too — the
        gate refuses on it, so a park opened while the floor still refuses would spin."""
        out = []
        for slug in self._slice_slugs():
            for verdict in (ddd.validate_strategy(slug),
                            plan_obligations.strategy_floor(slug)):
                if verdict:
                    out.append(str(verdict))
        return out

    def route(self, reason):
        """Who owns an artifact a refusal names (derived from the profiles, never a table)."""
        return spec_contracts.waiting_on(reason)


if __name__ == "__main__":
    sys.exit(Strategy().main())
