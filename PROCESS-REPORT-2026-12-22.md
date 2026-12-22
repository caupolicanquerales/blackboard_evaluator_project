# PROCESS REPORT — 2026-12-22 — the task-GENERATION process: the 2→37 verdict jump and what it exposed

## 1. The problem observed

The planner wave drafted 5 files (root + 4 contexts), every claim came back **clean at 0
repair attempts**, and the first batch verdict refused only **2 lines**. Minutes later the
next verdict refused **37**. It looked like the repair had broken the plan — a regression in
the middle of task generation. It was not a regression. It was a **hidden layer**.

## 2. The mechanics — why 2 and 37 are not the same measurement

The wave's batch phase (`plan_wave._batch` → `task_queue.emit_tasks`) judges in this order:

1. **Anchor pass** (`resolve_sibling_anchors`): binds every cross-context pin
   `{type, context}` to the producer's concrete id. **If any anchor fails, this layer returns
   its refusals and the batch laws BELOW NEVER RUN** — a short-circuit by design (binding is
   a precondition: every later law reads `task_id`s that only exist after it).
2. **Full batch law set** (`emit_tasks`): per-record validates, z4 twin mirror, collaborator
   surfaces, product identity, config coverage, step-log claims, security reach, the
   pin/provider join, manifest order — every law that needs siblings sees every file.
3. **Routed repair rounds**: each refusal line names its ids; `route_refusals` sends it to
   the owning draft's bucket (cross-file lines to the `domain` bucket with both files open);
   every bucket has 2 bounded rounds, then the verdict stands or the wave refuses fatally.

So the first verdict ("2 lines") measured ONLY the anchor layer. The 37-line verdict was the
**first complete measurement of the plan ever taken**. The counts are not comparable across
layers; the only honest health signal is: **within the full-law layer, every re-emit must
strictly decrease.** (Today: 37 → 36 after the first full pass, repairs running.)

The same jump happened yesterday at 15:05 (29 lines) — nobody read it as layered then either.
**Finding of this run: the process needs no new law here, it needs the verdict line to name
its own layer** (pre-anchor vs full-batch) so the count is never again read across layers.
That is a one-word label on an existing print — NOT done in this pass: the rule of the day is
deletion, and the reading discipline is documented below instead.

## 3. What the full-law layer actually found in the generated drafts

37 lines, all answerable, classified with evidence from the live drafts:

| family | lines | root in the generation process |
|---|---|---|
| **Pin names a product its producer doesn't deliver** | 20 | Parallel drafting: siblings' ids do not exist yet, so cross-file pins go through anchors; when the anchor layer renumbers and binds, a pin typed from the session's LOCAL numbering can land on a stranger unit. Worse: several pins named types **no unit anywhere exports** — a phantom product the drafter forgot to schedule, or an **external** JDK type (`Clock`) given a `task_id` it should never have. The tester compiles the pin's TYPE while the drain orders by its ID — a disagreement freezes two contracts. Caught at the batch, zero sessions spent, every line inside its own draft's reach. |
| **Collaborator with empty method table** | 8 | Data records (`ChatSession`, `TurnCompleted`, `ContextWindow`…) drafted with no accessors spelled. Same family as the 15:05 run; now the verdict discloses the dependent `semantics` obligation in the same line (chain-refusal family closed), so one edit per record answers both laws instead of one round per law. |
| **Product name given to two units** | 6 | Two contexts both minted the obvious name (`ChatPort`, `PromptContract`, `RedactionPort`) for their own port. EXPECTED, designed work: the identity join is judged at the batch precisely because the answer needs both files open; the domain bucket renames one side. Yesterday's run did exactly this and converged. |
| **Dependency cycle** | 1 | Two units pin each other across contexts; pins become `dependsOn` mechanically, so neither could ever be scheduled first. Break one direction — one edit, named ids, routed. |

Every one of these was, yesterday, the content that SHIPPED into the emitted board and
poisoned the drain later (the 14 stale `ChatPort`-family references found in the record audit).
Today the same bytes are caught before emit. **The generation process is working — the
visibility of its layers was the problem, not its laws.**

## 4. One real engine defect this run exposed (in the refusal TEXT)

My own pin/provider join refused with "move the pin to the unit that delivers it (the symbol
table names the id)" — **even when no unit delivers it**. A repair session holding that line
would hunt the symbol table forever: the unanswerable-line class again, introduced by the fix
itself. Corrected the same evening: the verdict now presents exactly the answers the world
actually supports —
- a producer of that type exists → **its id is named**;
- none exists → the product is either **unscheduled** (the consumer's own file must add it)
  or **external** (framework/JDK — an external collaborator carries NO `task_id`).

Pinned two-sided (named-producer case + no-producer case); gauntlet green twice:
**454/454 checks, 193 tests** (`--deep`, `--deep --shuffle`).

## 5. Session-cost observations inside the same process

- Briefs held at 54–68 KB (was 70–87 KB before the perf fixes); worked example appears once,
  in the prompt only; digest slices ~10–14 KB.
- Drafting sessions: 11–12 calls, 1 premium request, LINT-CLEAN self-checks.
- One outlier: `chat-session-management` burned **33 calls** (soft budget 22, kill at 44)
  hand-renumbering `n` values — sequential edit collisions forced retry rounds. Its two
  leftover lint errors cost ZERO repair rounds (claim tier absorbed them: `clean, attempts 0`).
  The renumbering itself is bookkeeping the engine already reconciles at claim → legitimate
  §6.3 subtraction candidate (make `n` an engine wire; drop it from what lint can refuse a
  session for). Deliberately NOT implemented this pass: one incident = one measurement, and
  the rule is deletion-proven-then-applied, not accretion.

## 6. Current state and the stop-conditions I am watching

Waves: drafts 5/5 claimed clean → anchor refusals (2) → repaired → full-law refusals
(37 → 36) → bounded per-bucket rounds running NOW. Board: queue 0 (correct until acceptance),
parks 0, error 0.

The verdict for this generation is decided by exactly three observable rules:
1. **Strict decrease** per re-emit at the full-law layer. Any plateau across a round that
   billed a session = stop, re-adjudicate that line offline, fix the gate (not the draft).
2. **No line may name ids outside its bucket's writable drafts.** A routed-but-unreachable
   line is a routing bug, not a session error.
3. **Fatality is an outcome, not a failure**: if the ladder ends and the batch still refuses,
   the rung is `--retask ai-chat-agent` (archive emitted tasks, keep drafts) — never a manual
   queue edit.

Reading surfaces while it runs (all zero-billing): `/tmp/tasks` mtimes + `.draft-meta.json`
sidecars → session progress and claim verdicts; `agent-planner-architect.log` `[emit  ]` /
`[calls]` / `premiumRequests` lines → the verdict and the spend; `blackboard/ledger/swarm.jsonl`
→ claim/done/refused events; `watchers/doctor.py` → the whole swarm in its own verdicts.

## 7. The flip proven live (2 → 33), and the three fixes that followed

The §2 prediction materialized during the ladder after the relaunch: verdicts ran **36 → 2 →
33**. The "2" was not progress — a domain repair had RE-SPELLED broken task_id pins as bad
anchors (`{type: Clock, context: "external"}`, an invented pseudo-context), the anchor layer
short-circuited on them, and the batch laws never ran that pass. The next pass re-measured
everything: the count looked like a regression; it was a LAYER FLIP, and it burned one full
repair round (plus one memory-bucket session that changed zero bytes and exhausted its
bucket — the model had guessed a rule the refusal never stated). Measured, not theorized:
this is the generation process's real cost shape when one pass reports two different layers.

Three generic fixes followed, each deleting work rather than adding a rule:

1. **One verdict per pass** (`plan_wave._batch`): the anchor short-circuit is gone. The
   batch laws now run on EVERY pass with the anchor lines prepended to their verdict.
   Safety unchanged: an anchor line forces the refusal, emit writes nothing on refusal —
   an unbound context pin can still never ship. Counts are now comparable pass to pass:
   strictly decreasing or stopped.
2. **The anchor refusal now states the external answer** (`resolve_sibling_anchors`,
   rule (k) text): a framework/JDK collaborator is NOT an anchor — no context owns it;
   drop the anchor entry and import it as the external type. This closes the exact move
   the repair made (invent a context to say "external"), which manufactured the flip.
3. **The implements refusal now names the matching port** (`pin_provider_errors`): when
   exactly one delivered product's surface the claimer's own table DOES share, the line
   says "declare that port instead" and names it. A session forced to INFER the rule is
   how the memory round was spent rewriting the same line — the answer was already in
   the engine's hands.

Method note kept honest: the hygiene gate caught a date this session wrote into an engine
comment and made me scrub it — the enforcement is real, including on the person changing
it. Gauntlet green twice after all three edits (454/454 checks, 193 tests, `--deep` and
`--deep --shuffle`).

## 8. Generation-process rules this run established (the standing contract)

- **A verdict count is only comparable within its layer.** Since fix 1 there is one layer:
  every pass reports the anchor lines + the full batch laws together.
- **Strict decrease per re-emit, or stop.** A round that plateaus is a gate-text or routing
  bug (the line failed to carry its own answer), never "try the same session again".
- **Zero-byte repair sessions are evidence**: the ladder's fingerprint guard now makes them
  visible ("changed no draft byte → bucket exhausted"); the fix belongs in the refusal TEXT
  that starved the session, not in more rounds.
- **Refusals must disclose every consequence of their own remedy** (established earlier for
  the semantics chain, for undelivered pin types, for external anchors, for implements
  candidates): a verdict that forces an edit triaging into a second verdict is two rounds
  for one defect.
