"""task_rules - strategy readers shared by the phase-1 gates and the prompts: stack
terms, declared layers, the observability floor and the correlation carrier.
Nothing here judges a task record."""

import json
import re
import settings
from task_identity import step_log_entries


INBOUND_RE = re.compile(r"@(?:Post|Get|Put|Request)Mapping|/api/|\broutes?\b.*(?:POST|GET)|"
                        r"POST\b[^\n]*(?:body|endpoint|payload)|inbound (?:http|request)", re.I)

STACK_KEYS = ("tech_stack", "tech stack", "stack")

_STEP_STOP_TOKENS = {"the", "and", "for", "with", "into", "from", "that", "this", "are",
                     "per", "each", "once", "after", "before", "when", "than", "then",
                     "over", "under", "not", "new", "raw", "all", "same", "every",
                     "their", "there", "which", "being", "was", "were", "been"}


def stack_table(strategy):
    """The strategy's stack table, under any spelling the plan used to write it.

    One reader for one fact, tolerant of SPELLING, not of ABSENCE: {} means the plan
    named no stack, and language-keyed rules skip."""
    if not isinstance(strategy, dict):
        return {}
    for key in STACK_KEYS:
        value = strategy.get(key)
        if isinstance(value, dict) and value:
            return value
    return {}


def stack_terms(strategy):
    """(language, framework) exactly as the readers resolve them - so the GATE can never be
    stricter or looser than the code it protects.

    `tech_stack` is the current spelling; a top-level `language` is still accepted by every
    reader. A gate demanding the table alone would refuse a legal plan."""
    table = stack_table(strategy)
    if not isinstance(strategy, dict):
        return "", ""
    language = (str(table.get("language") or "").strip()
                or str(strategy.get("language") or "").strip())
    framework = (str(table.get("framework") or "").strip()
                 or str(strategy.get("framework") or "").strip())
    return language, framework


def _strategy_doc(slug):
    file = settings.COMPLETE_DIR / f"execution-strategy-{slug}.json"
    try:
        doc = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return doc if isinstance(doc, dict) else {}


def strategy_language(slug):
    """The planned language, canonicalized through stack_profile.resolve (a runtime or
    versioned spelling maps to its profile name); a language no profile names keeps the
    lowercase first token ("" with no strategy file or unknown shape - language-keyed
    rules then skip, legacy-safe)."""
    language, _fw = stack_terms(_strategy_doc(slug))
    import stack_profile
    canonical = stack_profile.resolve(language)[1]
    return canonical or (language.lower().split() or [""])[0]


def strategy_layers(slug):
    """The layer names the PLAN declares (strategy `layers`); empty set = the strategy
    declares no vocabulary."""
    declared = set()
    for entry in (_strategy_doc(slug).get("layers") or []):
        if isinstance(entry, str) and entry.strip():
            name = entry.strip()
            # a single-token head before ':' IS the name; anything else stays whole
            head, sep, _rest = name.partition(":")
            head = head.strip()
            declared.add(head if sep and head and " " not in head else name)
        elif isinstance(entry, dict):
            for key in ("name", "layer"):
                if str(entry.get(key, "")).strip():
                    declared.add(str(entry[key]).strip())
    return declared


def _surface_norm(text):
    return " ".join(str(text or "").strip().lower().rstrip(".").split())


def _step_tokens(text):
    return {w for w in re.findall(r"[a-z]{4,}", str(text or "").lower())
            if w not in _STEP_STOP_TOKENS}


def _meter_pairs(step, metrics):
    st = _step_tokens(step)
    if not st:
        return True
    for entry in metrics:
        if isinstance(entry, str):
            entry = {"name": entry}
        if not isinstance(entry, dict):
            continue
        blob = " ".join([str(entry.get("name", "")), " ".join(map(str, entry.get("tags") or [])),
                         str(entry.get("counts", ""))])
        mt = _step_tokens(blob)
        if any(a == b or a.startswith(b[:5]) or b.startswith(a[:5]) for a in st for b in mt):
            return True
    return False


def floor_presence_problems(obs, name):
    """THE OBSERVABILITY FLOOR IS FIVE NAMED SURFACES, spelled exactly. Presence of the
    floor is a PHASE-1 fact and is judged where the key is authored."""
    obs = obs if isinstance(obs, dict) else {}
    missing = [surface for surface in settings.OBSERVABILITY_SURFACES if not obs.get(surface)]
    if not missing:
        return []
    return [f"{name}: the strategy's observability object is missing the mandatory floor "
            f"surfaces {missing} - all five ({', '.join(settings.OBSERVABILITY_SURFACES)}) are "
            "required under those exact spellings: an incomplete promise becomes incomplete "
            "code, and a surface written under another name is a surface no later gate finds"]


def floor_step_meter_problems(obs, name):
    """EVERY STEP LOG THE FLOOR PROMISES IS COUNTED OR DECLARED UNCOUNTED. The pairing reads one
    strategy document against itself and needs no task record."""
    obs = obs if isinstance(obs, dict) else {}
    steps = step_log_entries(obs.get("step_logs"))
    metrics = obs.get("metrics")
    if not steps or not isinstance(metrics, list) or not metrics:
        return []
    exempt = set()
    for entry in (obs.get("uncounted_steps") or []):
        exempt.add(_surface_norm(entry if isinstance(entry, str)
                                 else (entry or {}).get("step")))
    out = []
    for step in steps:
        if (isinstance(step, str) and step.strip()
                and _surface_norm(step) not in exempt
                and not _meter_pairs(step, metrics)):
            out.append(
                f"{name}: strategy step log '{step}' marks a boundary nobody counts - no metric "
                "name or tag pairs with it. Add a meter for that step (or group it under one "
                "that counts it) or record an explicit `uncounted_steps` entry with its reason: "
                "an uncounted outcome is visible only to whoever queries the store by hand")
    return out


def strategy_floor_problems(strategy, name):
    """Both floor legs in one call, for the phases that gate a strategy before anything bills."""
    obs = (strategy or {}).get("observability") if isinstance(strategy, dict) else None
    if not isinstance(obs, dict) or not obs:
        return [f"{name}: the execution strategy carries no `observability` object - the audit "
                "+ step-log floor is UNCONDITIONAL for every executable context"]
    return floor_presence_problems(obs, name) + floor_step_meter_problems(obs, name)


def correlation_declaration(obs):
    """`(correlation_key_name, carrier_object)` of a strategy observability floor, read from
    EITHER lawful spelling: the sibling `observability.correlation{mechanism|posture}`, or
    nested inside an object-valued `correlation_key`. Returns ("", None) for
    absent/non-object input."""
    if not isinstance(obs, dict):
        return "", None
    raw_key = obs.get("correlation_key")
    carrier = obs.get("correlation") if isinstance(obs.get("correlation"), dict) else None
    if isinstance(raw_key, dict):
        key_name = str(raw_key.get("name") or "").strip()
        if carrier is None:
            nested = raw_key.get("correlation")
            if isinstance(nested, dict):
                carrier = nested
            elif "mechanism" in raw_key or "posture" in raw_key:
                carrier = {k: raw_key[k] for k in ("mechanism", "posture") if k in raw_key}
        return key_name, carrier
    return str(raw_key or "").strip(), carrier
