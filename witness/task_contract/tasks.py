"""tasks - the task-record contract, top layer: validate() plus the stable
re-export surface.

The planner gate is deliberately minimal: record schema, ids, and a resolvable
acyclic dependency graph. What a plan MEANS (naming, layering, coverage, wiring)
is judged by the execution gates that compile and run it, never here."""

from pathlib import PurePosixPath
import workspace
import settings

# stable public API
from task_identity import depends_transitively, exported_product, is_database_task, is_type_shape, is_type_token, step_log_entries, task_file_name, task_sort_key, validate_ast_hints
from task_signals import _path_is_config_artifact
from task_rules import INBOUND_RE, correlation_declaration, floor_presence_problems, floor_step_meter_problems, strategy_floor_problems, strategy_language, strategy_layers


def _escapes_project(path):
    normal = PurePosixPath(path.replace("\\", "/"))
    return normal.is_absolute() or ".." in normal.parts


def validate(task, index, planning=False):
    """Validate one blackboard task against the evaluator pipeline schema.

    planning=True (task emission) additionally demands the API contract table
    (`ast_hints`) for stages 1-2: it is the checked contract the tester and coder
    build from. `intent` is free text and is never judged.

    EVERY problem of the record rides ONE message. Unknown extra keys are tolerated.

    Returns a reason string, or None when the task is valid.
    """
    missing = sorted(set(settings.REQUIRED_KEYS) - set(task))
    if missing:
        return f"schema mismatch, missing={missing}"
    problems = []
    stage = task["stage"]
    if not isinstance(stage, int) or stage not in settings.STAGE_AGENTS:
        return f"stage must be one of {sorted(settings.STAGE_AGENTS)}"
    match = settings.ID_PATTERN.match(str(task["id"]))
    if not match:
        problems.append(f"id must match {settings.ID_PATTERN.pattern}")
    elif int(match.group(1)) != stage:
        problems.append("id stage suffix differs from stage")
    if task["targetAgent"] != settings.STAGE_AGENTS[stage]:
        problems.append(f"targetAgent must be {settings.STAGE_AGENTS[stage]!r} for stage {stage}")
    if task["kind"] not in settings.STAGE_KINDS[stage]:
        problems.append(f"kind must be one of {list(settings.STAGE_KINDS[stage])} for stage {stage}")
    for key in ("path", "export", "intent", "layer"):
        if not isinstance(task[key], str) or not task[key].strip():
            problems.append(f"{key} must be a non-empty string")
    if isinstance(task["path"], str) and _escapes_project(task["path"]):
        problems.append("path must stay inside the project (relative, no '..')")
    if (not isinstance(task["project"], str) or not task["project"].strip()
            or task["project"] != workspace.slugify(task["project"])):
        problems.append("project must be a domain slug")

    if not isinstance(task["dependsOn"], list):
        problems.append("dependsOn must be a list")
    else:
        for dep in task["dependsOn"]:
            if not isinstance(dep, str) or not settings.ID_PATTERN.match(dep):
                problems.append(f"dependsOn id invalid: {dep!r}")
                continue
            dep_task = index.get(dep)
            if (dep_task is None or not isinstance(dep_task.get("stage"), int)
                    or not isinstance(dep_task.get("path"), str)):
                problems.append(f"dependsOn {dep} not resolvable in queue or complete")
                continue
            if dep == task["id"] or depends_transitively(dep, task["id"], index):
                problems.append(f"dependsOn {dep} creates a dependency cycle")
    if "ast_hints" in task:
        reason = validate_ast_hints(task["ast_hints"])
        if reason:
            problems.append(reason)
    elif planning and stage in (1, 2):
        problems.append("stage 1-2 tasks carry ast_hints: the API contract table "
                        "(package, implements, dependencies, methods) the tester and coder "
                        "must not improvise")
    if "observability" in task:
        obs = task["observability"]
        if (not isinstance(obs, dict) or not isinstance(obs.get("step_logs"), list)
                or not all(isinstance(s, str) and s.strip() for s in obs["step_logs"])):
            problems.append('observability must be {"step_logs": [non-empty strings]}')
    return "\n".join(problems) or None
