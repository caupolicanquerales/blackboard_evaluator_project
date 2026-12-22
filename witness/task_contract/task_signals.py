"""task_signals - prose-vs-table signals: what a unit's INTENT TEXT
advertises (artifacts, config triggers, nulls, meters, mechanisms, streams)
versus what its TABLES claim. Feeds plan_laws' z3-style joins; a signal
refuses nothing by itself, it only names the mismatch."""

import json
import re
import settings
from task_identity import _returns_signal


CONFIG_TRIGGER_RE = re.compile(
    # the CONTRACT-ENGLISH core only; each stack's own configuration spellings come from
    # the profile (config_trigger_pattern) so the trigger speaks no vendor from Python
    r"externalized[- ]config", re.I)
NULL_REJECT_RE = re.compile(
    r"rejects?[^.;]*\bnull\b|null[- ]?(?:reject|intoler)|\bnon-null\b", re.I)
# INTENT ECONOMY: prose volume is paid on every turn, so a document-sized intent is
# refused (planning only; resumed boards stay readable). Drop narration `ast_hints`
# already pins; keep what the gates demand (spec_ref, capability, mechanism, config
# literals, both signal branches).
INTENT_WORD_TARGET = 80
INTENT_WORD_CEILING = 180

# invariant claims like "window (> 0)" or "capacity (<= 1000)"
CONSTRUCTOR_CLAIM_RE = re.compile(r"\b(\w+)\s*\(\s*(?:>=|<=|>|<)\s*\d")
# FAILURE-OUTCOME VOCABULARY, two sides of one join: the TRIGGER is the strict list a
# tabled `semantics` uses for a lost outcome; the ANSWER is wider, so a meter like
# <service>.<metric>.denied or a step 'stopped by limit' covers it. One shared list
# would make answer words (e.g. 'refused') trigger on their own.
FAIL_OUTCOME_RE = re.compile(r"\b(?:drop\w*|fail\w*|reject\w*|swallow\w*|overflow\w*)\b", re.I)
FAIL_ANSWER_WORDS = (r"drop\w*|fail\w*|reject\w*|swallow\w*|overflow\w*|error\w*"
                     r"|deni\w*|refus\w*|unauthoriz\w*|stopp\w*|expir\w*|timeout\w*")
FAIL_ANSWER_RE = re.compile(rf"\b(?:{FAIL_ANSWER_WORDS})\b", re.I)
METER_CLAIM_RE = re.compile(rf"(?:counter|meter|gauge|timer)[^.;\n]{{0,80}}"
                            rf"(?:{FAIL_ANSWER_WORDS})|(?:{FAIL_ANSWER_WORDS})"
                            rf"[^.;\n]{{0,80}}(?:counter|meter|gauge|timer)", re.I)
STEP_STOP_TOKENS = {"the", "and", "for", "with", "into", "from", "that", "this", "are",
                    "per", "each", "once", "after", "before", "when", "than", "then",
                    "over", "under", "not", "new", "raw", "all", "same", "every",
                    "their", "there", "which", "being", "was", "were", "been"}
def _step_tokens(text):
    return {w for w in re.findall(r"[a-z]{4,}", str(text or "").lower())
            if w not in STEP_STOP_TOKENS}


def _surface_norm(text):
    return " ".join(str(text or "").strip().lower().rstrip(".").split())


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


def _mechanism_claimed(token, texts):
    """The strategy's mechanism phrase must appear as an INSTALL duty, adjacent and
    unnegated: 'no context-propagation library is used' is a divergence, not a duty -
    a negated mention would quietly un-promise the strategy."""
    norm = _surface_norm(token).replace("_", "-")
    if not norm:
        return True
    words = [w for w in re.split(r"[-\s]+", norm) if w]
    joined = r"[-\s]+".join(map(re.escape, words))
    alt = r"[-\s]+".join(map(re.escape, reversed(words))) if len(words) > 1 else joined
    finder = re.compile(f"(?:{joined}|{alt})", re.I)
    negated = re.compile(r"\b(?:no|not|without|never|avoid\w*|skip\w*|exclude\w*|"
                         r"drop\w*|remov\w*|abandon\w*)\b[^,.;]{0,24}$", re.I)
    for text in texts:
        for match in finder.finditer(text):
            if negated.search(text[:match.start()][-28:]):
                continue
            return True
    return False

# Prose-vs-table shape: refused at emit because no payload satisfies both sides:
#   (1) intent asserts an unconstructible shape while its table binds instance members;
#   (2) intent calls a producer member statically while the producer binds it as an
#       instance member.


def _path_is_config_artifact(path):
    # the tails live in the stack profiles (data, one home per skill); a configuration
    # document is a filesystem fact whatever the planned stack, so this joins the UNION
    p = str(path or "").replace("\\", "/").lower()
    name = p.rsplit("/", 1)[-1]
    import stack_profile
    for tail in (str(t).lower() for t in stack_profile.all_words("config_file_tails")):
        stem, dot, extension = tail.rpartition(".")
        if p.endswith(tail) or (
                # environment variants of a data document: application-prod.yml
                stem and dot and extension in ("yml", "yaml", "properties", "toml", "json")
                and name.startswith(stem + "-") and name.endswith("." + extension)):
            return True
    return False


def _signature_parameters(hints):
    """The parameter text of every pinned signature - request bindings live there."""
    for method in (hints or {}).get("methods", []) or []:
        signature = str(method.get("signature", "")) if isinstance(method, dict) else str(method)
        if "(" in signature:
            yield signature[signature.index("("):]


def per_record_signal_problems(records):
    """(m)/(d) signal semantics - a PER-RECORD join: a tabled boolean/status return that
    spells no encoding is a defect the record itself already admits. Runs at LINT and in
    plan_consistency (one body, two tiers)."""
    errors = []
    for task in records:
        if not isinstance(task, dict) or task.get("stage") not in (1, 2):
            continue
        for member in (task.get("ast_hints") or {}).get("methods") or []:
            if (isinstance(member, dict)
                    and _returns_signal(member.get("returns"), str(task.get("project", "")))
                    and not str(member.get("semantics") or "").strip()):
                errors.append(
                    f"{task['id']}: tabled method '{member.get('signature')}' returns a "
                    "SIGNAL but carries no `semantics` - spell what TRUE and what FALSE "
                    "mean to the caller (accepted/rejected, inserted/duplicate, "
                    "written/dropped): a false the plan never describes is a false the "
                    "coder discards, and the caller answers success anyway")
    return errors
