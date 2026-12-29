# task-decomposition-dag - QUICK REFERENCE (planning sessions)

Default read. `SKILL.md` = one-line invariants keyed by the `ERR` pointer's letter;
open it ONLY for shapes this map does not summarize. `DECISIONS.md` = history, never
read.

**What the gate refuses:** record schema, unsafe paths, duplicate ids, unresolvable
`dependsOn`, cycles; and at batch emit a sibling anchor no export answers, an owned
authorization row with no typed cross-owner `test_rows` entry, a security duty realized by a
stage-2 unit but proven by no stage-1 `test_rows`, a data-only unit whose `methods` and `record`
are both empty, and a `test_rows`/`record`/`kind` entry outside the closed vocabulary. Everything
else below (including any "refused" wording) is drafting guidance that the engine reports as
`[advice]` or does not check, so coverage of your slice is your responsibility.

## Draft record - what you write

TWO honest shapes, one shape per file, both expanded through ONE validator. The
COMPACT form is the taught DEFAULT; board objects stay honest but pay ~3x the
output tokens:
- COMPACT UNIT FORM:
  `{"n": 7, "project", "layer", "feature", "dependsOn": {"test": [], "code": []},
  "test": {"path", "export", "intent"},
  "code": {"path", "export", "intent", "ast_hints",
  "uses_meters"?, "uses_routes"?, "uses_config"?, "claims_steps"?, "root_gate"?},
  "refactor_intent"?}`
  `n` mints the ids: unit n IS `T1-<n>` (test), `T2-<n>` (code), `T3-<n>` (refactor),
  zero-padded to 3 digits. `dependsOn` and `ast_hints.dependencies` name another unit of
  this file by those ids, never by `n`.
- BOARD TASK OBJECTS: full T1+T2+T3 records, keys exactly `id` (T<stage>-<3 digits>),
  `targetAgent`, `stage`, `dependsOn`, `path`, `kind`, `layer`, `feature`, `export`,
  `project`, `intent`, `ast_hints` (required 1-2), `observability` (stage-2).
Extras allowed: the (p) slice's lone stage-1 (the build manifest is ENGINE-queued;
the config unit and the root gate belong to the ROOT pass). OMISSIONS the engine
COMPLETES (R4): in BOARD objects you may omit T3 records and T1's `ast_hints` -
the code side owns the interface; claim issues the triple and mirrors the table.
Never a generator script or a per-task file. In the
COMPACT form the step-log syntax is `claims_steps` ONLY: never type
`code.observability` - the engine creates `observability.step_logs` at hydration
(rule (j) names the canonical field because the BOARD side - and the claimed,
hydrated compact side both end up carrying it). T1/T2 carry IDENTICAL
`ast_hints` tables - type the table ONCE per unit (z4).

## Graph & shapes (lint-checked)

- T1 dependsOn stage-0 + earlier T1s - NEVER a T2; T2 on its own T1 + the T2s of
  pinned producers; T3 on its own T2.
- stage 1 -> `agent-tester`, kind `test`, path = the TEST file (never the stage-2
  path); stage 2 -> `agent-coder`, kind `code`, production path; stage 3 ->
  `agent-evaluator`, kind `refactor`, stage-2's file.
- (p) DUTY: a project with inbound adapter units needs its request-path slice; the
  slice's stage-1 intent spells a marker the gate greps - `end-to-end`,
  `integration slice`, `request-path` - asserts only TABLED outcomes, citing them,
  and NAMES its isolation choice: UNIQUE identity per case, a RELATIVE delta
  against its own baseline, or a CLEANUP.
- Ids from the brief's next-free; pins resolve ONLY against queue/complete, the
  symbol table, or this file.
- ONE PRODUCT, ONE NAME per project tree: `export` is what the pipeline selects a test by,
  attributes a verdict to, and resolves an anchor against. Two contexts meeting one
  cross-cutting need share ONE unit - pin it through the symbol table, or the sibling anchor
  the context map's flow names - or each mints a context-qualified name. A collision is
  refused at lint (against a sibling already drafted) and at the batch emit, which routes the
two-context line to one repair opening BOTH drafts; rename the side your context owns.
Concurrent siblings cannot see each other's tables at lint, so decide the name upfront: a
shared unit pinned once is cheaper than the batch repair an after-the-fact collision buys.
- THE NAMESPACE IS THE LOCATION: `package` is the namespace your own `path` encodes under
  the planned stack's source roots (tech-stack profile: `source_roots`). One record typing
  `a.b` at the directory of `a.c` delivers an artifact that sits where it does not claim to
  live; a stack whose layout encodes no namespace declares no roots and the join is silent.

## Tables & references (ast_hints - the single interface truth)

Keys are BOARD SLOTS: the stack skill's Record-keys section gives each its language
reality. You type: `package`, `implements`, `dependencies` [{type, task_id}],
`methods` [{signature, returns, semantics?}] - EVERY boundary method, `returns` ""
when none, `semantics` REQUIRED when the intent rejects null or bounds an argument; a
signal's on_true/on_false behavior lives in the CONSUMER's intent (m).
A unit whose interface is DATA, not behavior - a domain event, value object, immutable record,
DTO, or a constructor that enforces an invariant - carries `record` [{name, type?, null?,
default?, semantics?}] (the field shape + nullability + defaults + the invariant `semantics`
states). `methods` and `record` are the two halves of ONE interface table: a unit may have
either, both, or (a port) methods only - but a unit with NEITHER and no `config`/`meters`/
`routes`/`security` is a plan hole: the test twin would have no oracle to fail on. Like
`methods`, `record` lives on the code side and the engine mirrors it onto the stage-1 twin.
You REFERENCE what other units own; the engine tables the canonical entry at claim -
`uses_meters`: [names] -> `ast_hints.meters` {name, duty: uses} (z);
`uses_routes`: ["METHOD /path"] -> `ast_hints.routes` {method, path, duty: uses};
`uses_config`: [paths] -> `ast_hints.config` {path, kind: value|list|map, fields?}
(z5); `claims_steps`: [strategy floor strings] -> `observability.step_logs` (j) - a
METER never claims a step; `root_gate`: true (typed by the ROOT pass ONLY) -> one per project, the engine tables
the root's whole address list into its routes (y4). The join (z) stays the batch
defense. A published `returns` type needs its consumer's pin or an out-of-process
boundary (k); the engine closes guarded-surface wiring (z6) and budget pair-tests (z7). A BOARD-object draft carries the same reference
keys directly on the stage-2 record - hydration is identical for both shapes.

The `ast_hints` key set is CLOSED: the four above, the shared-literal tables and the typed
fields below. A spec family is never a key - there is no `ast_hints.ai`, `.performance` or
`.uses_config`. A performance or AI duty is spelled as its ref, capability token and
mechanism in `intent`, its keys in `config` and its meters in `meters`; `uses_*` references
sit beside `ast_hints`, not inside it.

## Digest slice & claims (the planning input you are graded on)

The digest slice arrives per context with every duty COMPLETE: `surface`, `test_duty`,
`measurement`, `surface_kind` (+ `surface_method`/`surface_path` for addressed surfaces)
joined onto the duty, `covers` expanded, and the matched mapping-table row attached as
`table_row` - the identifier the intent spells and the key the config unit owns: COPIED,
never recalled. A duty whose `table_row` is `null` has NO row mapped to its token: report
the flow defect for phase 1, NEVER borrow a mechanism from a neighbouring row.
`build_coordinates` is ALWAYS present and may be EMPTY: empty means nothing beyond the
scaffold is needed - schedule no manifest. A RUNTIME KEY YOU NAME, YOU TABLE: any property
path an intent spells has to appear in some unit's `ast_hints.config` - yours when the unit
writes the configuration document, the configuration unit's otherwise (the coverage wire
copies the entry verbatim from whichever record tables it first). A key that lives only in
a sentence binds nothing: the reader/connection pairing, the shared-literal join and the
paired test all read tables, so the delivered document can omit it with every gate green. `commitments` are behavior the strategy promised
beyond the rule values (an ordering, a fallback, a serialization the context map
adjudicated): each one lands in the ENFORCING unit's intent here, or it is a reported
phase-1 gap - a commitment no unit carries ships as documentation, and a map decision
nobody implements was never made (`accepted:` risk lines are NOT commitments; those
exposures stay unplanned by choice).
- Claim form (y1): discharge a duty INSIDE the enforcing STAGE-2 unit, spelling its
  `spec_ref` AND `capability` VERBATIM beside the mechanism copied from that duty's
  `table_row`. Security adds row coverage (y1-row) and the reach geometry (y5): the entry
  unit pins the enforcing unit; its T1 carries the row id and the cross-owner case.
  Performance (PB-/PI-, WB- only where no PB- covers the capability) and AI (AC-/AM-) ride
  the same form and placement WITHOUT the reach law; the digest's `spec` label names each
  family. PA- assumptions and AI roles/assumptions NEVER carry claims. A unit that enforces
  a duty also cites every id in that duty's `covers` (in its intent or typed `security`).
- The HOME OF THE ARTIFACT is a SOURCE unit, and the writable channel is language source or
  configuration document ONLY - a template file has no writer on this board.
- Parallel siblings: when the brief names siblings drafting NOW, their ids do not exist
  yet. Never type one. To consume a sibling unit add the anchor entry
  `{"type": <the product the sibling provides>, "context": "<exact sibling context name>"}` to
  `ast_hints.dependencies` with NO `task_id` - the engine binds the concrete id and the
  mirrored test-side edge at the batch. The type is the PRODUCT NAME the
  CROSS-BOUNDARY FLOWS section states for that sibling, spelled as its exported type
  name; a name matching the sibling's only product binds itself, and anything else refuses
  the batch for the bounded repair. A product the flows section does not state has no name
  to guess: never invent or shorten one. When two contexts would export the same simple type
  name, qualify yours with your context, or depend on ONE shared unit. `dependsOn` still cites only symbol-table ids,
  queued/complete ids and ids inside this file.

## Persistence & config (emit-checked)

- (o) statements against a schema => the paired test demands the REAL migrated
  substrate run.
- (b) ONE config unit per domain (ROOT pass) seeds every `rules` default, every
  enabled reader's own keys (h), PACKAGED migration locations (r), the test-profile
  activation route, and the BOOT POSTURE of any seeded key whose mechanism row names
  one; `${VAR}` defaultable or seeded.
- (v) table the semantic path; the artifact's own kind spells the file layout.

## Security & egress (emit-checked)

- Entry unit per surface kind (y5): its intent names `surfaces[].name` verbatim and
  pins the enforcing unit; its T1 carries the row id + the per-kind cross-owner
  refusal case (y1-y3).
- (q) retryable inbound over append-only => named dedup identity; (s) corrections =>
  the identity-axis sentence spelled, both resend classes tested.
- (i) every published stream names its consumer unit - or the publisher's OWN intent
  spells the boundary (`out-of-process`/`external subscribers`/`downstream subscribers`).
- A refusal status is a TABLED fact - spec, `rules` or a stack line names it; else
  assert the behavior (refused + code-only body), never an invented oracle number.

## Typed fields (gen-2)

State the fact as DATA beside (never instead of) your intent; the gates read the field first.
Each is optional except `test_rows` on an owned authorization row.
Record level: `pairs` "T1-nnn" (on a T2/T3: its stage-1 twin - renumbering follows it, the id
suffix is only the fallback); `kind` "integration" (a T1 that IS the end-to-end / real-substrate
slice: the request-path and real-DDL demands read the mark, not your wording).
`ast_hints` level (beside `package`/`implements`/`dependencies`/`methods`):
- `meters` [{name, duty: owns|uses}], `routes` [{method, path, duty}], `config` [{path, kind,
  fields?, value?}] - the shared-literal tables above (rule z).
- `record` [{name, type?, null?, default?, semantics?}] - the field shape a data-only unit
  (event / value object / DTO / record) exposes when it declares no boundary methods; mirrors
  to the test twin like `methods`. The tester asserts construction + each field's nullability/
  default + the invariant `semantics` states, and it is the oracle when `methods` is empty.
- `files` [path] - every file artifact this unit's duties name; each must be OWNED by some
  task `path` (normalized equality) - replaces scanning your intent for file names.
- `test_rows` [{ref, case}] - a security row/duty the unit's test asserts; `case` is `cross-owner`
  (a valid identifier owned by someone else, refused) or `asserts` (the test proves the duty's own
  observable effect - redaction, ciphertext != plaintext, typed-deserialization refusal, egress
  scope). REQUIRED for every authorization row whose `ownership_rule` is not `none`/`public`, AND
  for every security duty a stage-2 unit realizes - a duty claimed by code but carried by no test
  ships unverified, so the batch refuses it (symmetric with the IDOR rule). Compact form:
  type it in `code.ast_hints`.
- `security` [{ref, capability}] - on a T2: the duty ref + the spec's capability token it
  enforces - replaces pasting both tokens into the intent.
- `installs` [token] - on a T2: the mechanism token(s) it installs (dependency + boot wiring),
  matching the strategy's `observability.correlation.mechanism`.
Strategy v2 (phase 1 writes it, you only read it): `ingress` {delivery: at-least-once|
at-most-once, dedup_key, correction_policy: revision|no-op|reject} answers rules (q)/(s);
`observability.correlation.mechanism` is the promise rule (t) holds a unit's `installs` to.
Zero-billing upgrade of an old draft: `python3 watchers/board.py migrate-typed <slug> --apply`.

## Intent economy

40-80 words (180 refused): claim, config literals, both signal branches. Never
re-spell a tabled fact; a collaborator's method is NAMED, not its parameters; values
come from `rules` - never invented, no open bound closed.
