"""test_plan_gates/test_pg_typed.py: TY1-TY12 + QR1 - the M4 dual-read matrix.

Every typed field (`ast_hints.files|test_rows|security|installs`, task `pairs` / `kind:
integration`, strategy v2 `ingress` / `observability.correlation.mechanism`) sits beside the
prose it replaces. The matrix per rule: typed-only is ACCEPTED silently, prose-only is ACCEPTED
and prints `[legacy-prose]`, neither is REFUSED with the exact ERR pointer. Judged on the public
boundaries (plan_consistency, emit, claim_draft, board.py migrate-typed): no source is read."""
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


def test_ty2_files_prose_only_is_accepted_and_logged(engine_world):
    owner = _unit("tyf", "T2-912", 2, "writes the runtime document",
                  path="src/main/resources/application.yml")
    claimant = _unit("tyf", "T2-913", 2, "binds the properties from application.yml")
    errors, out = _consistency([owner, claimant])
    assert not [e for e in errors if "file artifact" in e], errors
    assert f"{LEGACY} file-artifact" in out and "T2-913" in out, out


def test_ty3_files_neither_owned_is_refused_with_the_exact_pointer(engine_world):
    typed = _unit("tyf", "T2-914", 2, "binds the properties", hints=_hints(files=["ghost.yml"]))
    prose = _unit("tyf", "T2-915", 2, "binds the properties from phantom.yml")
    errors, _ = _consistency([typed, prose])
    assert any(e.startswith("T2-914.ast_hints.files:") and "ghost.yml" in e for e in errors), errors
    assert any(e.startswith("T2-915:") and "phantom.yml" in e for e in errors), errors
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


def test_ty5_test_rows_prose_only_logged_and_neither_refused(engine_world):
    _z_world()
    reason, out = _emit_logged(z_board(
        entry_hints=Z_ENTRY_PINNED,
        tester_intent=("End-to-end request-path slice drives the intake write surface: AZ-01 "
                       "permitted, denied, and the cross-owner case where a foreign key is refused")))
    assert reason is None, str(reason)[:300]
    assert f"{LEGACY} test-row" in out, out
    z_reset()
    reason, _ = _emit_logged(z_board(entry_hints=Z_ENTRY_PINNED))
    assert reason and "CROSS-OWNER" in str(reason) and "AZ-01" in str(reason), str(reason)[:300]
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


def test_ty9_ingress_typed_dedup_beats_prose_and_neither_is_refused(engine_world):
    slug = "tyi"
    _strategy(slug, ingress={"delivery": "at-least-once", "dedup_key": "deviceKey+tDevice"})
    errors, out = _consistency(_chain(slug))
    assert not [e for e in errors if "idempotency duty" in e], errors
    assert "ingress-dedup" not in out, out
    _strategy(slug, note="the ingress posture is at-most-once for the POST request path")
    errors, out = _consistency(_chain(slug))
    assert not [e for e in errors if "idempotency duty" in e], errors
    assert f"{LEGACY} ingress-dedup" in out, out
    _strategy(slug)
    errors, _ = _consistency(_chain(slug))
    assert any(e.startswith(f"{slug}:") and "idempotency duty" in e for e in errors), errors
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
    errors, out = _consistency(prose)
    assert not [e for e in errors if "VALUE-AXIS" in e], errors
    assert f"{LEGACY} ingress-correction" in out, out
    _drop_strategy(slug)


def test_ty11_correlation_mechanism_typed_installs_prose_and_neither(engine_world):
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
    _strategy(slug, observability={"correlation_note": "ids propagated via context-propagation"})
    errors, _ = _consistency([plain])
    assert any("the strategy promises" in e for e in errors), errors
    claimed = _unit(slug, "T2-952", 2, "adds the context-propagation dependency and boot wiring")
    errors, out = _consistency([plain, claimed])
    assert not [e for e in errors if "the strategy promises" in e], errors
    assert f"{LEGACY} mechanism-promise" in out, out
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
    gen1_errors, gen1_out = _consistency([t1, t2])
    assert LEGACY in gen1_out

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
    gen2_errors, gen2_out = _consistency(list(batch.values()))
    assert gen2_errors == gen1_errors, (gen1_errors, gen2_errors)     # same verdict
    assert "file-artifact" not in gen2_out and "mechanism-promise" not in gen2_out, gen2_out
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
