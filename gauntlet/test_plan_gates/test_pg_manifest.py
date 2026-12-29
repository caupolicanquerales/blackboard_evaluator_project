"""test_plan_gates/test_pg_manifest.py: the build manifest promises ONLY literal artifact
identifiers - a table cell expressed in words is never queued and never gates.

A mapping table's coordinate column can mix deliverable names with choices expressed in
words: prose, an angle-bracket template, one cell joining several names. A word-shaped cell
can never appear verbatim in ANY build file, so promising it guarantees an undeliverable
stage-0 record - the container gate refuses forever and the manifest duty parks on rows
nobody could ever deliver. One pure shape test decides for every stack's table alike: the
queue side filters at mint, the gate side re-filters so an earlier record self-heals when
the law moves. Reverting either filter turns exactly its pin red; loosening the shape into
an ecosystem allow-list turns MB1 red on the other ecosystems' spellings."""
from ._shared import SEC_REPO, ddd, json, settings

KEEP = ("fastapi", "some.pkg-name", "group.id:artifact.id", "thing[extra]", "lib>=1.2.3",
        "@scope/pkg", "lib@2.1", "namespace/tool", "uvicorn[standard]", "_private")
DROP = ("name-<provider>", "the package a later unit selects", "`one` / `two`",
        "one, two, three", "word / phrase chosen later", "@", "")


def test_mb1_coordinate_test_is_pure_shape(engine_world):
    bad = ([k for k in KEEP if not ddd.is_buildable_coordinate(k)]
           + [d for d in DROP if ddd.is_buildable_coordinate(d)])
    engine_world.check(
        "MB1 identifier-shaped cells are promised in every ecosystem's spelling - plain, "
        "namespaced, segmented, bracketed extras, a version clause of any operator - while "
        "any word-shaped cell (spaces, templates, joined names, markup) never is",
        not bad, str(bad))


def test_mb2_gate_promises_literals_and_self_heals(engine_world):
    """The container's delivery judge re-applies the same shape test to the ALREADY-QUEUED
    record: the parked manifest closes with zero sessions once the law learned the difference
    between an artifact name and a deferred choice."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "mb_container", str(SEC_REPO / "watchers" / "agent-container.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    rows = mod._manifest_rows({"build_coordinates": [
        {"coordinate": "real-package", "scope": "runtime"},
        {"coordinate": "the hashed-secret package chosen later by a unit", "scope": ""},
        {"coordinate": "`two` / `names`", "scope": ""},
    ]})
    engine_world.check(
        "MB2 the container gate judges only the literal rows of an existing record - word-"
        "shaped promises are ignored, so a park made under the old assumption self-heals at "
        "the next look, no session billed",
        rows == [("real-package", "runtime")], str(rows))


def test_mb3_unnamed_dependency_refuses_until_the_strategy_names_it(engine_world, monkeypatch,
                                                                    tmp_path):
    digest = tmp_path / "digest.json"
    digest.write_text(json.dumps({
        "duties": [{"capability": "model-port"}],
        "build_coordinates": {"ai": {"rows": [["provider-<name>", "with `model-port`"],
                                              ["unused-<name>", "with `not-planned`"]]}},
    }), encoding="utf-8")
    monkeypatch.setattr(ddd, "write_phase2_digest", lambda slug: (digest, []))
    stack = {"tech_stack": {}}
    monkeypatch.setattr(ddd, "strategy_for", lambda slug: stack)
    _rows, unnamed = ddd._manifest_rows("mb3")
    stack["tech_stack"]["dependencies"] = [{"coordinate": "real-provider",
                                            "capability": "model-port"}]
    rows, named = ddd._manifest_rows("mb3")
    engine_world.check(
        "MB3 an applicable row nobody named refuses the manifest; the strategy's literal "
        "choice for that capability supersedes it",
        len(unnamed) == 1 and "provider-<name>" in unnamed[0] and named == []
        and [r[0] for r in rows] == ["real-provider"], str((unnamed, rows, named)))


def test_mb4_every_stack_table_ships_literal_conditional_rows(engine_world, tmp_path):
    bad = [(path.parent.name, row[0])
           for path in sorted((settings.SKILLS_DIR / "tech-stack-architect").glob("*/SKILL.md"))
           for row in ddd._digest_build_coordinates(str(path))
           if not ddd.is_buildable_coordinate(row[0])]
    table = tmp_path / "t.md"
    table.write_text("# Build coordinates\n| coordinate | scope |\n|---|---|\n"
                     "| `pkg` | compile, with `some-token` |\n", encoding="utf-8")
    rows = ddd._digest_build_coordinates(str(table))
    engine_world.check(
        "MB4 every shipped table names one literal package per row, and a condition that "
        "ends a cell keeps its backticks",
        not bad and rows == [["pkg", "compile, with `some-token`"]], str((bad, rows)))
