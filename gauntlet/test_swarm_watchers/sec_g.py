# --- G: design guards (the coupling this redesign exists to kill) --------------
# Every guard below judges the IMPORTED modules and their RUNTIME state, never
# their source text: a refactor that preserves the graph stays green, and a
# regression in the graph fails even if the strings it used to grep survive.
# (W and M above already EXECUTED every watcher's wake/gate/facts once - lazy
# function-level imports would have bound their module objects by now.)
_watcher_mods = {name: importlib.import_module(name) for name in MODULES}
cross = []
for _name, _m in _watcher_mods.items():
    for _v in vars(_m).values():
        _vn = getattr(_v, "__name__", "")
        if isinstance(_v, type(sys)) and _vn in MODULES and _vn != _name:
            cross.append(f"{_name} imported {_vn}")
check("G1 no agent imports another agent: the coupling is absent from every "
      "watcher's RUNTIME namespace after all predicates have executed - order "
      "lives in the board, not in an import graph",
      not cross, str(cross))
check("G1b every agent leans on the shared mechanics: _lib is the same module "
      "object in all seven namespaces (one seam, no forks)",
      all(getattr(m, "_lib", None) is _lib for m in _watcher_mods.values()))
check("G2 _lib is pure mechanics: it imports no settings (so it can hold no role "
      "constant), and the M block just ran the base loop over an ARBITRARY role "
      "('twin') through claim/session/gate/park - role-agnosticism proven, not "
      "greped",
      not hasattr(_lib, "settings")
      and not any(hasattr(_lib, token) for token in
                  ("DISCOVERY_AGENT", "MAPPING_AGENT", "ARCHITECT_STRATEGY_AGENT",
                   "DATABASE_AGENT", "SECURITY_AGENT", "PERFORMANCE_AGENT", "AI_AGENT")),
      "role knowledge leaked into _lib's namespace")
