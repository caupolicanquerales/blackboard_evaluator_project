# --- W: wake predicates on the lawful board -----------------------------------
sweep_parks()
# W1 judges the PLAN producers. The container and the planner are the two phases whose
# input is the GENERATED tree, which this fixture board deliberately does not have - so
# their predicates are W0 below, each stated with its own premise instead of being
# folded into an assertion that would then be about something else.
_plan_roles = [n for n in agents if n not in ("container", "planner")]
wakes = {n: agents[n].wake() for n in _plan_roles}
