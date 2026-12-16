"""test_plan_gates/test_pg_typed.py: TY1-TY13 + QR1 - the typed fields as LAW.

Every typed field (`ast_hints.files|test_rows|security|installs`, task `pairs` / `kind:
integration`, strategy v2 `ingress` / `observability.correlation.mechanism`) replaced the prose
it used to be read from. M4 ran them dual-read; M5 flipped `settings.STRICT_TYPED_FIELDS` and
DELETED the prose scrapers, so the matrix per rule is now: typed ACCEPTED silently, prose-only
no longer answers (refused where the gate needs the claim), neither refused with the exact ERR
pointer. Judged on the public boundaries (plan_consistency, emit, claim_draft, board.py
migrate-typed): no source is read."""
import contextlib
import io
import json
import re
import subprocess
import sys

from ._shared import (Z_ENTRY_PINNED, Z_SLUG, _REPO, ddd, emit, gtask, settings, task_queue,
                      tasks_mod, z_board, z_reset, z_spec, z_strategy)

LEGACY = "[legacy-prose]"
HINTS = {"package": "com.ty", "implements": [], "dependencies": [],
         "methods": [{"signature": "go()", "returns": "void"}]}


def _hints(**extra):
    out = json.loads(json.dumps(HINTS))
    out.update(extra)
    return out


def _unit(slug, tid, stage, intent, path=None, layer="domain", **fields):
    hints = fields.pop("hints", None)
    rec = gtask(tid, f"E{tid.replace('-', '')}", stage, deps=(), intent=intent, project=slug,
                path=path or f"src/main/java/ty/{tid}.java", hints=hints or _hints())
    rec["layer"] = layer
    rec.update(fields)
    return rec


def _consistency(units):
    """(refusal lines, captured stdout) of plan_consistency over these units as one batch."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        errors = tasks_mod.plan_consistency(units, {u["id"]: u for u in units})
    return [str(e) for e in errors], buf.getvalue()


def _strategy(slug, **fields):
    doc = {"slug": slug, "language": "Java 21", "bounded_contexts": ["Core"]}
    doc.update(fields)
    (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").write_text(json.dumps(doc))


def _drop_strategy(slug):
    (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").unlink(missing_ok=True)


# ---------------------------------------------------------------- files (V4 file artifacts)

def test_ty1_files_typed_only_is_accepted_silently(engine_world):
    owner = _unit("tyf", "T2-910", 2, "writes the runtime document",
                  path="src/main/resources/application.yml")
    claimant = _unit("tyf", "T2-911", 2, "binds the properties",
                     hints=_hints(files=["application.yml"]))
    errors, out = _consistency([owner, claimant])
    assert not [e for e in errors if "file artifact" in e], errors
    assert LEGACY not in out, out


def test_ty2_files_named_only_in_prose_are_no_longer_scraped(engine_world):
    owner = _unit("tyf", "T2-912", 2, "writes the runtime document",
                  path="src/main/resources/application.yml")
    claimant = _unit("tyf", "T2-913", 2, "binds the properties from phantom.yml")
    errors, out = _consistency([owner, claimant])
    assert not [e for e in errors if "file artifact" in e], errors   # the scraper is deleted
    assert LEGACY not in out, out
    assert settings.STRICT_TYPED_FIELDS is True


def test_ty3_files_neither_owned_is_refused_with_the_exact_pointer(engine_world):
    typed = _unit("tyf", "T2-914", 2, "binds the properties", hints=_hints(files=["ghost.yml"]))
    errors, _ = _consistency([typed])
    assert any(e.startswith("T2-914.ast_hints.files:") and "ghost.yml" in e for e in errors), errors
    structured = [e for e in tasks_mod.plan_consistency([typed], {typed["id"]: typed})
                  if hasattr(e, "as_tuple")]
    assert structured and structured[0].as_tuple()[0] == "T2-914.ast_hints.files"
    # shapes: a malformed typed field is refused by the record contract itself
    for bad in ({"files": []}, {"files": [3]}, {"test_rows": [{"ref": "AZ-01", "case": "x"}]},
                {"security": [{"ref": "AZ-01"}]}, {"installs": "tracing"}):
        assert tasks_mod.validate_ast_hints(_hints(**bad)), bad
    assert tasks_mod.validate_ast_hints(_hints(
        files=["a.yml"], test_rows=[{"ref": "AZ-01", "case": "cross-owner"}],
        security=[{"ref": "AZ-01", "capability": "deny-by-default"}], installs=["tracing"])) is None


# ------------------------------------------------------------------- test_rows (AZ cross-owner)

def _z_world():
    settings.DOMAIN_DIR.mkdir(parents=True, exist_ok=True)
    (settings.DOMAIN_DIR / f"domain-boundary-{Z_SLUG}.json").write_text(json.dumps(
        {"bounded_contexts": [{"name": "Intake", "actors": ["IoT edge device"],
                               "consumes": ["Device transmissions (external)"]}]}))
    z_spec(invariants=())
    z_spec(principals=None)
    z_spec(questions=[])
    z_strategy()
    z_reset()


def _emit_logged(batch):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        reason = emit(batch)
    return reason, buf.getvalue()


def test_ty4_test_rows_typed_only_is_accepted_silently(engine_world):
    _z_world()
    batch = z_board(entry_hints=Z_ENTRY_PINNED)         # pair intent carries NO cross-owner words
    for record in batch:
        if record["id"] == "T1-672":
            record["ast_hints"] = dict(record["ast_hints"],
                                       test_rows=[{"ref": "AZ-01", "case": "cross-owner"}])
    reason, out = _emit_logged(batch)
    assert reason is None, str(reason)[:300]
    assert "test-row" not in out, out
    z_reset()


def test_ty5_test_rows_prose_only_and_neither_are_both_refused(engine_world):
    _z_world()
    for batch in (z_board(entry_hints=Z_ENTRY_PINNED),
                  [dict(r, intent=r["intent"] + " AZ-01 permitted, denied, cross-owner refused")
                   if r["id"] == "T1-672" else r
                   for r in z_board(entry_hints=Z_ENTRY_PINNED)]):
        reason, _ = _emit_logged(batch)
        assert reason and "CROSS-OWNER" in str(reason) and "test_rows" in str(reason) \
            and "AZ-01" in str(reason), str(reason)[:300]
        z_reset()


# ---------------------------------------------------------------- pairs and kind: integration

def test_ty6_pairs_typed_pairing_beats_the_id_suffix(engine_world):
    dml = "persists via INSERT INTO orders directly"
    t2 = _unit("typ", "T2-920", 2, dml, path="src/main/java/ty/Orders.java", pairs="T1-925")
    mocked = _unit("typ", "T1-925", 2 - 1, "Mocks the database client and asserts the INSERT call shape")
    errors, _ = _consistency([t2, mocked])
    assert any("REAL-SUBSTRATE" in e and e.startswith("T2-920/T1-925") for e in errors), errors
    real = dict(mocked, kind="integration")
    errors, _ = _consistency([t2, real])
    assert not [e for e in errors if "REAL-SUBSTRATE" in e], errors
    assert not [e for e in errors if "T2-920/" in e and "SUBSTRATE" in e]
    # the id-suffix fallback still pairs a gen-1 record
    legacy_t2 = _unit("typ", "T2-926", 2, dml, path="src/main/java/ty/Orders2.java")
    legacy_t1 = _unit("typ", "T1-926", 1, "Mocks the database client and asserts the INSERT call shape")
    errors, _ = _consistency([legacy_t2, legacy_t1])
    assert any("REAL-SUBSTRATE" in e for e in errors), errors


def test_ty7_claim_draft_renumbering_updates_pairs(engine_world):
    slug = "tyrn"
    _strategy(slug)
    for tid in ("T1-001", "T2-001"):
        rec = _unit(slug, tid, int(tid[1]), "occupies the id")
        (settings.QUEUE_DIR / f"{tid}-{slug}.json").write_text(json.dumps(rec))
    task_queue.clear_drafts(slug)
    draft = task_queue.draft_path(slug, ddd.ROOT_CONTEXT)
    draft.parent.mkdir(parents=True, exist_ok=True)
    t1 = _unit(slug, "T1-001", 1, "tests the box")
    t2 = _unit(slug, "T2-001", 2, "the box", pairs="T1-001")
    draft.write_text(json.dumps([t1, t2]))
    _problems, renames = task_queue.claim_draft(slug, ddd.ROOT_CONTEXT)
    written = {t["id"]: t for t in json.loads(draft.read_text())}
    assert renames.get("T1-001") and renames.get("T2-001"), renames
    assert written[renames["T2-001"]].get("pairs") == renames["T1-001"], (renames, written)
    sidecar = json.loads(task_queue.draft_meta_path(slug, ddd.ROOT_CONTEXT).read_text())
    assert sidecar["schema_gen"] == settings.SCHEMA_GEN_TYPED, sidecar
    for stale in settings.QUEUE_DIR.glob(f"*-{slug}.json"):
        stale.unlink()
    task_queue.clear_drafts(slug)
    _drop_strategy(slug)


def test_ty8_kind_integration_marks_the_request_path_slice(engine_world):
    entry = _unit("tyk", "T2-930", 2, "POST /api/samples accepts the device packet",
                  layer="interface")
    plain = _unit("tyk", "T1-930", 1, "unit tests the handler")
    prose = _unit("tyk", "T1-931", 1, "an end-to-end request-path slice drives the handler")
    typed = _unit("tyk", "T1-932", 1, "drives the handler", kind="integration")
    missing, _ = _consistency([entry, plain])
    assert any("request-path slice" in e for e in missing), missing
    errors, out = _consistency([entry, plain, prose])
    assert not [e for e in errors if "request-path slice" in e]
    assert f"{LEGACY} request-path-slice" in out, out
    errors, out = _consistency([entry, plain, typed])
    assert not [e for e in errors if "request-path slice" in e]
    assert "request-path-slice" not in out, out


# ------------------------------------------------------------------ strategy v2: ingress / mechanism

def _chain(slug, extra_intent=""):
    return [_unit(slug, "T2-940", 2,
                  "POST /api/samples appends a revision of the reading " + extra_intent,
                  layer="interface")]


def test_ty9_ingress_typed_dedup_is_the_only_declaration(engine_world):
    slug = "tyi"
    _strategy(slug, ingress={"delivery": "at-least-once", "dedup_key": "deviceKey+tDevice"})
    errors, out = _consistency(_chain(slug))
    assert not [e for e in errors if "idempotency identity" in e], errors
    assert LEGACY not in out, out
    _strategy(slug, ingress={"delivery": "at-most-once"})
    errors, _ = _consistency(_chain(slug))
    assert not [e for e in errors if "idempotency identity" in e], errors
    # prose is no longer a declaration: the sentence below used to exempt the chain
    _strategy(slug, note="the ingress posture is at-most-once for the POST request path")
    errors, _ = _consistency(_chain(slug))
    assert any(e.startswith(f"{slug}:") and "ingress" in e and "dedup_key" in e for e in errors), errors
    _strategy(slug)
    errors, _ = _consistency(_chain(slug))
    assert any(e.startswith(f"{slug}:") and "declared idempotency identity" in e for e in errors), errors
    _drop_strategy(slug)


def test_ty10_ingress_correction_policy_decides_the_value_axis(engine_world):
    slug = "tyc"
    chain = _chain(slug, "and applies corrections")
    base = {"delivery": "at-least-once", "dedup_key": "deviceKey"}
    _strategy(slug, ingress=base)
    errors, _ = _consistency(chain)
    assert any("VALUE-AXIS" in e for e in errors), errors
    _strategy(slug, ingress=dict(base, correction_policy="revision"))
    errors, out = _consistency(chain)
    assert not [e for e in errors if "VALUE-AXIS" in e], errors
    assert "ingress-correction" not in out
    _strategy(slug, ingress=base)
    prose = _chain(slug, "and applies corrections; the payload value is excluded from the identity")
    errors, _ = _consistency(prose)       # the sentence no longer decides the axis
    assert any("VALUE-AXIS" in e for e in errors), errors
    _drop_strategy(slug)


def test_ty10b_at_most_once_closes_the_value_axis_itself(engine_world):
    """(s)'s trigger is the TYPED DEDUP IDENTITY - not any (q) exemption. at-most-once means
    a resent payload never arrives: the posture IS the value-axis decision, so a strategy
    exempting that way must not be charged a contract that re-answers it. Firing on the
    wrong exemption asks the plan for an answer only the strategy phase may type, and no
    lawful draft edit can ever silence the refusal."""
    slug = "tya"
    _strategy(slug, ingress={"delivery": "at-most-once"})
    errors, _ = _consistency(_chain(slug, "and applies corrections"))
    assert not [e for e in errors if "VALUE-AXIS" in e], errors
    # the judgment stands for the identity path: dedup_key + corrections + no policy still ERRs
    _strategy(slug, ingress={"delivery": "at-least-once", "dedup_key": "deviceKey"})
    errors, _ = _consistency(_chain(slug, "and applies corrections"))
    assert any("VALUE-AXIS" in e for e in errors), errors
    _drop_strategy(slug)


def test_ty10c_strategy_gate_demands_the_policy_the_plan_law_will_read(engine_world):
    """One vocabulary (settings.CORRECTION_VOCAB_RE), two gates: when a strategy types a
    dedup_key and its OWN text speaks of corrections/backfills/supersedes, the schema gate
    refuses the strategy before any planning session bills - the answer lives in the phase
    that owns it. Without the policy the shape is lawful."""
    slug = "tyg"
    strat = {"slug": slug, "language": "Java 21", "modules": [slug],
             "layers": ["domain", "interface"], "build_order": ["domain"],
             "bounded_contexts": ["Ingress"],
             "surfaces": [{"name": "sample intake", "kind": "http", "context": "Ingress",
                           "operations": ["POST"], "method": "POST", "path": "/x"}],
             "persistence": {"data_model": "sample_record (device_key, t_device, value)"},
             "observability": {"correlation_key": "cid", "step_logs": ["sample accepted"],
                               "audit_trail": {"port": "Audit.record(A)"},
                               "metrics": [{"name": "samples.done", "type": "counter",
                                            "tags": []}],
                               "export": {"logs": "file sink"}},
             "risks": []}
    (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").write_text(
        json.dumps(strat), encoding="utf-8")
    try:
        strat["ingress"] = {"delivery": "at-least-once", "dedup_key": "deviceKey+tDevice"}
        strat["persistence"] = {"data_model":
                                "sample_record (device_key, t_device, value); a resent "
                                "corrected sample supersedes the earlier reading"}
        (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").write_text(
            json.dumps(strat), encoding="utf-8")
        verdict = ddd.validate_strategy(slug) or ""
        assert "correction_policy" in verdict and "dedup_key" in verdict, verdict
        # no correction vocabulary + identity: lawful silence (the gate demands nothing)
        strat2 = json.loads(json.dumps(strat))
        strat2["persistence"] = {"data_model": "sample_record (device_key, t_device, value)"}
        (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").write_text(
            json.dumps(strat2), encoding="utf-8")
        verdict2 = ddd.validate_strategy(slug) or ""
        assert not ("correction_policy" in verdict2 and "dedup_key" in verdict2
                    and "while the strategy speaks" in verdict2), verdict2
        # the policy typed: the demand closes
        strat2["ingress"]["correction_policy"] = "revision"
        (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").write_text(
            json.dumps(strat2), encoding="utf-8")
        verdict3 = ddd.validate_strategy(slug) or ""
        assert "while the strategy speaks" not in verdict3, verdict3
    finally:
        (settings.COMPLETE_DIR / f"execution-strategy-{slug}.json").unlink(missing_ok=True)


def test_ty11_correlation_mechanism_needs_the_typed_install(engine_world):
    slug = "tym"
    mech = "context-propagation"
    plain = _unit(slug, "T2-950", 2, "logs every accepted packet")
    _strategy(slug, observability={"correlation": {"mechanism": mech}})
    errors, _ = _consistency([plain])
    assert any(e.startswith(f"{slug}.observability.correlation.mechanism:") for e in errors), errors
    installer = _unit(slug, "T2-951", 2, "wires the logging boot",
                      hints=_hints(installs=[mech]))
    errors, out = _consistency([plain, installer])
    assert not [e for e in errors if "mechanism" in e], errors
    assert LEGACY not in out, out
    # prose is not an install: an intent that merely SAYS it does not satisfy the typed promise
    claimed = _unit(slug, "T2-952", 2, "adds the context-propagation dependency and boot wiring")
    errors, _ = _consistency([plain, claimed])
    assert any("INSTALLS the mechanism" in e for e in errors), errors
    # and a strategy that only promises it in prose declares nothing the gate reads
    _strategy(slug, observability={"correlation_note": "ids propagated via context-propagation"})
    errors, _ = _consistency([plain])
    assert not [e for e in errors if "mechanism" in e], errors
    _drop_strategy(slug)


def test_ty12_migrate_typed_upgrades_gen1_drafts_at_zero_billing(engine_world):
    slug = "tymg"
    _strategy(slug, ingress={"delivery": "at-most-once"},
              observability={"correlation": {"mechanism": "context-propagation"}})
    task_queue.clear_drafts(slug)
    draft = task_queue.draft_path(slug, ddd.ROOT_CONTEXT)
    draft.parent.mkdir(parents=True, exist_ok=True)
    t1 = _unit(slug, "T1-960", 1, "an end-to-end request-path slice over application.yml")
    t2 = _unit(slug, "T2-960", 2, "binds application.yml and adds the context-propagation "
               "dependency and boot wiring", path="src/main/resources/application.yml")
    draft.write_text(json.dumps([t1, t2]))
    task_queue.stamp_draft_meta(slug, ddd.ROOT_CONTEXT)
    before = draft.read_bytes()
    gen1_errors, _ = _consistency([t1, t2])
    # gen-1 (prose) is refused by the strict gate: the mechanism is promised, nothing is typed
    assert any("INSTALLS the mechanism" in e for e in gen1_errors), gen1_errors

    def board(*args):
        return subprocess.run([sys.executable, str(_REPO / "watchers" / "board.py"), *args],
                              capture_output=True, text=True)
    import plan_migrate
    dry = plan_migrate.migrate_typed(slug, apply=False)
    assert dry and draft.read_bytes() == before, "dry-run must write nothing"
    applied = plan_migrate.migrate_typed(slug, apply=True)
    assert applied == dry
    batch = {t["id"]: t for t in json.loads(draft.read_text())}
    assert batch["T2-960"]["pairs"] == "T1-960" and batch["T1-960"]["kind"] == "integration"
    assert batch["T2-960"]["ast_hints"]["files"] == ["application.yml"]
    assert batch["T2-960"]["ast_hints"]["installs"] == ["context-propagation"]
    archived = list(settings.ARCHIVE_DIR.glob(f"migrate-typed/{slug}/*/{draft.name}"))
    assert archived and archived[0].read_bytes() == before, "the pre-image is archived"
    sidecar = json.loads(task_queue.draft_meta_path(slug, ddd.ROOT_CONTEXT).read_text())
    assert sidecar["schema_gen"] == settings.SCHEMA_GEN_TYPED
    gen2_errors, _ = _consistency(list(batch.values()))
    # the migration IS the upgrade path: the typed draft now satisfies the strict gate
    assert not [e for e in gen2_errors if "INSTALLS the mechanism" in e], gen2_errors
    assert plan_migrate.migrate_typed(slug, apply=True) == {}          # idempotent
    cli = board("migrate-typed", slug, "--dry-run")
    assert cli.returncode == 0 and "DRY-RUN: 0 record(s)" in cli.stdout, cli.stdout + cli.stderr
    task_queue.clear_drafts(slug)
    _drop_strategy(slug)


# ----------------------------------------------------------------------------- QR1 reachability

def test_qr1_every_ast_hint_key_is_documented_in_the_quickref(engine_world):
    quickref = (_REPO / ".opencode" / "skills" / "architect-practices" / "task-decomposition-dag"
                / "QUICKREF.md").read_text(encoding="utf-8")
    keys = list(settings.AST_HINT_KEYS) + list(settings.AST_HINT_OPTIONAL_KEYS)
    missing = [k for k in keys if not re.search(rf"\b{re.escape(k)}\b", quickref)]
    assert not missing, f"QUICKREF.md documents none of: {missing}"
    for field in ("pairs", "kind", "ingress", "mechanism"):
        assert re.search(rf"\b{field}\b", quickref), field
    assert set(settings.OPTIONAL_AST_HINT_KEYS) == set(settings.AST_HINT_OPTIONAL_KEYS)


# ------------------------------------------------------------------------------------- TY13

def test_ty13_strict_typed_fields_and_the_deleted_scrapers(engine_world):
    """TY13: the typed fields are law (STRICT_TYPED_FIELDS), and the legacy prose regexes are
    gone from every gate module - the only prose readers left are the migrator's own."""
    import task_rules
    import task_signals
    import plan_laws
    assert settings.STRICT_TYPED_FIELDS is True and settings.STRICT_STACK_RESOLUTION is True
    gone = {"task_rules": ("VALUE_AXIS_RE", "DEDUP_RE"),
            "task_signals": ("FILE_ARTIFACT_RE", "MECHANISM_PROMISE_RE", "VIA_TOKEN_RE"),
            "plan_laws": ("CROSS_OWNER_RE", "PROSE_METER_RE")}
    for module, names in gone.items():
        mod = {"task_rules": task_rules, "task_signals": task_signals, "plan_laws": plan_laws}[module]
        assert not [n for n in names if hasattr(mod, n)], (module, names)
    import task_identity
    assert not hasattr(task_identity, "PUBLISHER_FORMS") and not hasattr(task_identity, "SIGNAL_FORMS")
    # the replay of the ai-chat-agent fixture strategy is lawful under the strict flags
    shutil_target = settings.COMPLETE_DIR / "execution-strategy-ai-chat-agent.json"
    import shutil
    shutil.copy(_REPO / "gauntlet" / "fixtures" / "execution-strategy-ai-chat-agent.json", shutil_target)
    try:
        assert ddd.validate_strategy("ai-chat-agent") is None, ddd.validate_strategy("ai-chat-agent")
    finally:
        shutil_target.unlink(missing_ok=True)
