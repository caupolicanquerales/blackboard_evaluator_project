"""plan_migrate - `watchers/board.py migrate-typed <slug> --dry-run|--apply`.

Upgrades the kept gen-1 (prose) drafts of one domain to gen-2 typed fields at ZERO billing:
every typed field is derived deterministically from the prose the gates already read, so a
migrated draft earns the SAME verdict the prose gave it (the dual-read law). Nothing is
inferred that the prose does not state, and a record that already carries a typed field is
never overwritten.

  pairs        stage 2/3 -> the same-suffix stage-1 record (typed twin pointer)
  files        the file artifacts a unit's intent names
  test_rows    a stage-1 intent's cross-owner case, per security row it carries
  security     the duty refs (+ the capability the spec binds to them) a unit's intent claims
  installs     the strategy's promised mechanism, when the unit's intent claims its install
  kind         a stage-1 test that names the end-to-end / real-substrate slice -> integration

--apply archives the pre-image of every draft it rewrites under
`<board>/archive/migrate-typed/<slug>/<stamp>/` and bumps the sidecar's `schema_gen` to 2.
"""
import json
import re
import shutil
import time

import settings
import ddd
import plan_drafts
import typed_fields
from plan_laws import SECURITY_REF_RE
from task_rules import (INTEGRATION_MARK_RE, REAL_SUBSTRATE_RE, _strategy_doc, correlation_mechanism)
from task_signals import _mechanism_claimed

# The GEN-1 prose readers live HERE and nowhere else: they
# are how a prose-only draft is upgraded to typed fields, never how a gate judges one.
_GEN1_CROSS_OWNER = re.compile(
    r"cross[- ]owner|other tenant|another tenant|foreign (?:tenant|owner)"
    r"|owned by (?:a |another |someone else)|someone else", re.I)
_GEN1_FILE = re.compile(
    r"\b[\w./-]*\w\.(?:ya?ml|properties|sql|json|xml|conf|ini|toml|env)\b", re.I)
_GEN1_PROMISE = re.compile(r"\bvia\b[^.;\n]{0,80}\bpropagat\w*"
                           r"|\bpropagat\w*[^.;\n]{0,80}\bvia\b", re.I)
_GEN1_VIA = re.compile(r"\bvia\s+(?:the\s+)?([A-Za-z][\w]*(?:[-\s][A-Za-z][\w]*){0,2})", re.I)
_GEN1_CONNECTIVES = {"and", "or", "plus", "a", "an", "the", "to", "of", "in", "on", "at", "by",
                     "as", "using", "its", "it", "is", "no", "not", "via", "into", "that",
                     "which", "for", "with", "from", "this", "are"}


def __via_token(seg):
    m = _GEN1_VIA.search(str(seg or ""))
    words = m.group(1).split() if m else []
    while words and words[0].lower() in _GEN1_CONNECTIVES:
        words.pop(0)
    while words and words[-1].lower() in _GEN1_CONNECTIVES:
        words.pop()
    return " ".join(words)


def _spec_capabilities(slug):
    try:
        spec = json.loads(ddd.security_spec_path(slug).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    caps = {}
    for duty in (spec.get("duties") or []) if isinstance(spec, dict) else []:
        if isinstance(duty, dict) and duty.get("spec_ref") and duty.get("capability"):
            caps[str(duty["spec_ref"]).strip()] = str(duty["capability"]).strip()
    return caps


def _mechanisms(slug):
    doc = _strategy_doc(slug)
    typed = correlation_mechanism(doc)   # canonical: sibling OR nested-in-key carrier
    if typed:
        return [typed]
    out = []
    for seg in re.split(r"[.;\n]", json.dumps(doc)):
        if _GEN1_PROMISE.search(seg):
            token = _via_token(seg)
            if token and token not in out:
                out.append(token)
    return out


def _upgrade(task, by_suffix_t1, caps, mechanisms, fields=None):
    """Typed fields this record can lawfully gain, as {field: value} (never overwrites).
    `fields` narrows the binding to named fields (dotted and bare spellings both match an
    `ast_hints.` key): the same derivation, a chosen scope - the wave binds what its own
    emit can answer for, the CLI verb upgrades a whole board."""
    def _wanted(name):
        return fields is None or name in fields or f"ast_hints.{name}" in fields
    added = {}
    intent = str(task.get("intent", ""))
    stage = int(task.get("stage") or 0)
    hints = task.get("ast_hints") if isinstance(task.get("ast_hints"), dict) else None
    if stage in (2, 3) and not task.get("pairs") and _wanted("pairs"):
        twin = by_suffix_t1.get(str(task.get("id", "")).rsplit("-", 1)[-1])
        if twin:
            added["pairs"] = twin
    if _wanted("kind") and stage == 1 and task.get("kind") == "test" and (
            INTEGRATION_MARK_RE.search(intent) or REAL_SUBSTRATE_RE.search(intent)):
        added["kind"] = "integration"
    if hints is None:
        return added
    if _wanted("files") and "files" not in hints:
        files = []
        for match in _GEN1_FILE.finditer(intent):
            if match.group(0) not in files:
                files.append(match.group(0))
        if files:
            added["ast_hints.files"] = files
    refs = sorted(set(SECURITY_REF_RE.findall(intent)))
    if _wanted("test_rows") and stage == 1 and "test_rows" not in hints and refs \
            and _GEN1_CROSS_OWNER.search(intent):
        added["ast_hints.test_rows"] = [{"ref": r, "case": "cross-owner"} for r in refs]
    if _wanted("security") and stage == 2 and "security" not in hints and refs:
        claims = [{"ref": r, "capability": caps[r]} for r in refs
                  if caps.get(r) and caps[r].lower() in intent.lower()]
        if claims:
            added["ast_hints.security"] = claims
    if _wanted("installs") and stage == 2 and "installs" not in hints:
        installs = [m for m in mechanisms if _mechanism_claimed(m, [intent])]
        if installs:
            added["ast_hints.installs"] = installs
    return added


def migrate_typed(slug, apply=False, fields=None):
    """{path: {task id: {field: value}}} of what was (or would be) added.

    `fields` (a tuple of field names, dotted or bare) binds a SUBSET: the same derivation
    from the same prose, scoped to what the caller can answer for. The planning wave uses
    it to land the fields its own emit law reads; the whole-board upgrade stays the
    CLI verb."""
    contexts = [ddd.ROOT_CONTEXT] + ddd.context_draft_order(slug)
    drafts = {}
    for context in contexts:
        path = plan_drafts.draft_path(slug, context)
        try:
            batch = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(batch, list):
            drafts[context] = (path, batch)
    import task_queue
    world = [t for _p, b in drafts.values() for t in b if isinstance(t, dict)]
    world += [t for t in task_queue.load_index(include_error=True).values()
              if str(t.get("project", "")) == slug]
    by_suffix_t1 = {str(t.get("id")).rsplit("-", 1)[-1]: str(t.get("id"))
                    for t in world if int(t.get("stage") or 0) == 1 and t.get("id")}
    caps, mechanisms = _spec_capabilities(slug), _mechanisms(slug)
    report = {}
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for context, (path, batch) in drafts.items():
        changes = {}
        for task in batch:
            if not isinstance(task, dict):
                continue
            added = _upgrade(task, by_suffix_t1, caps, mechanisms, fields)
            if added:
                changes[str(task.get("id"))] = added
                if apply:
                    for key, value in added.items():
                        if key.startswith("ast_hints."):
                            task["ast_hints"][key.split(".", 1)[1]] = value
                        else:
                            task[key] = value
        if not changes:
            continue
        report[path.name] = changes
        if apply:
            archive = settings.ARCHIVE_DIR / "migrate-typed" / slug / stamp
            archive.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, archive / path.name)          # the pre-image
            path.write_text(json.dumps(batch, indent=1), encoding="utf-8")
            meta = plan_drafts.draft_meta_path(slug, context)
            try:
                sidecar = json.loads(meta.read_text(encoding="utf-8"))
                sidecar["schema_gen"] = typed_fields.schema_gen(batch)
                meta.write_text(json.dumps(sidecar, indent=1), encoding="utf-8")
            except (OSError, ValueError):
                pass
    return report
