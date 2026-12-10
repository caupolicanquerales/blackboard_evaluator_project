# PROCESS-REPORT-2026-12-10 — fifth relaunch (seed 003, github): the plan tier now runs; the engine's own manifest record is self-contradictory

**Run parameters**: backend `github` · `SWARM_SUPERVISOR_MODEL=claude-haiku-5.5` · `SWARM_MODEL=claude-haiku-5.5` · board: repo default `blackboard/` (fresh) · seed `seed/003_description.md` via `SWARM_SEED` AND explicit `--seed` on discovery.
**Pre-flight**: gauntlet ALL GREEN (50/67/36); `test_board_carriers.py` still loaded by no runner layer (N-E open, by admission).

**State at stop**: discovery, mapping, strategy, database, AI, performance, security, container-scaffold — all **DONE, one session each, zero kills, zero parks** (16:23–16:28). The run died at the first engine-minted record: `T0-005` build-manifest — the container **PARKED** on it (16:29:05) after two sessions that were both CORRECT per the record's prose and both refused by the record's gate. The planner wave was mid-draft at stop. Every stop is clean; the drain was already structurally dead behind T0-005.

---

## 1. Live-verified by this run (the fix pass works in the field)

| Fix | Evidence |
|---|---|
| N-B launch echo | every watcher's first line: `board=…/blackboard project-root=… backend=github` |
| N-A provenance stamp | `projects/ai-chat-agent-service/projects/ai-chat-assistance/.swarm-run.json` = `{"board": "…/blackboard", "stamped_at": "16:24:09"}` |
| N-C self-emitted family | T0-002…T0-004 (migration records emitted AFTER their files) **closed** via `close_delivered()` — the round-4 freeze class is gone for file-exists duties |
| Same-verdict park stop | container refused identically twice and PARKED ON THE SECOND refusal (attempt cap 3 never used) — sessions stop when a verdict cannot move |
| Budget calibration | worst planning session 11 calls; no hard kills at all this run |
| Wrong-seed guardrail (partial) | the relaunched discovery cited `seed/003_description.md` + `ai_directive` — the intended seed now flows when `--seed` is passed |

## 2. Incident 1 (early): five banking slices on an AI-chat run

The first launch of this round omitted `--seed` on discovery (my loop dropped it; `SWARM_SEED` was exported). Discovery globbed `sorted(seed/*)[0]` and planned **seed 001** — five banking slices, every gate green (`done … boot`), no refusal anywhere, until the operator stopped it at mapping-claim.

**Roots (one operator, two systemic):**
1. **Operator**: WATCHERS.txt: "THE SEED: --seed only has to be given to the DISCOVERY watcher" — violated.
2. **System**: `watchers/domain-boundary-discovery-specialist.py` has its OWN seed resolver (`_seeds()`: flag → `sorted(glob)[0]`); `grep -c SWARM_SEED` in it = **0**. The env-aware fix lives in `workspace.resolve_seed`, which discovery never calls. README:1561 still says the tree-wide default for seed-reading watchers (i.e. discovery) is `SWARM_SEED` — documented promise ≠ implemented, at exactly the one role that reads seed CONTENT. One fact, two resolvers — the P2 class fixed for consumers, open at the producer.
3. **System**: **run identity has no seed axis.** The board records `project-root.txt` but no `seed`; `validate_domain_files` joins quotes to the slice's CITED seed — a wholly lawful wrong-seed board is indistinguishable from a right one until phases disagree later. The fix round's own doctrine ("every shared fact gets one home; the gates join it") was applied to board/root/law — not to the seed.

Wrong-seed board archived to `/tmp/opencode/board-001-mistake/`, board cleared, relaunched with both mechanisms.

## 3. Incident 2 (the deep one): the build-manifest record fights its own gate

**Symptom.** `T0-005` (engine-queued, PHASE 1.5) refused twice, identically: *"the promised build coordinates are not all in the build file"*, and the container parked. The drain's manifest-reachability law pins every stage-1/2 task transitively on this record → had the wave emitted, **zero stage-1 task could ever be claimed** — round 4's freeze, re-rooted one level up.

**What the container agents did (both sessions, from the log):**
> "**Not added:** `spring-boot-starter-oauth2-resource-server`. The task gives no evidence of a planned bearer-JWT duty, so it's excluded." — and then verified `./mvnw -q validate` exits 0.

They were **right**. The intent they were obeying says, verbatim: *"(compile, ONLY when a bearer-JWT duty row … is planned — an httpBasic/certificate-only plan does NOT schedule it …)"*. Meanwhile the security spec on this very board planned `bearer-jwt-proof` (×2 occurrences), so the gate's `delivered()` — which demands **all** scraped coordinates present in the pom — could never pass while the prose forbade blind addition. Three readings of the same record:

| Actor | Reads | Conclusion |
|---|---|---|
| `ddd/_manifest.py:45-47` (engine, at mint) | table row's capability tokens ∩ planned duties | row IS required (condition met) → include |
| `:105` intent composition | — | copies the table's CONDITIONAL PROSE into the record verbatim, WITHOUT the engine's verdict that the condition already fired |
| container agent | the prose | "no evidence the condition is met → do not add" |
| `agent-container.py:_manifest_coordinates` + `delivered()` | regex over the English between magic markers `'definition: '` / `'. Engine-queued'`, then `all(coord in pom)` | "every coordinate, unconditionally, must be in the pom" |

**Root causes:**
1. **A record that breaks the system's own two laws.** Rule (e) — *"prose must not fight the table"* — is refused at emit for every DRAFT the agents write; the ENGINE's minted record ships prose fighting its gate. O1 — *"every decision that can bill a session binds only to typed fields, registry lookups, filesystem facts"* — is violated twice in one function: the promise set is **scraped from intent prose** (`_manifest.py:76-84`, regex on English) and delivery is a **raw substring test** on pom bytes (`coord in text`). This is precisely the `[legacy-prose]` class M4 typed the drafts out of — the manifest record was exempted because it never went through the draft path.
2. **The condition's truth is destroyed at mint time.** `_manifest_rows` computes `tokens & planned` (it KNOWS the bearer-JWT row is owed) and then discards that fact — the record carries the rule, not its adjudication. The agent must re-derive the join it cannot see (the spec's duty table is not in its brief), and the honest answer to "is this condition planned?" inside a container session is no.
3. **Asymmetry of consequence.** An agent that obeys the prose parks the run (this case); an agent that ignores it ("just add everything") passes the gate and silently violates the table's dead-weight law — the record cannot be satisfied by a fully informed correct actor, only by a compliant wrong one or by the operator. That is the definition of a trap-gate, the "gate that fires on a field the agent was never given" class (principle 5's fourth condition) wearing the engine's own hat.

**Why the gauntlet missed it:** `plan_build_manifest` golden tests cover queueing and ids; the N-C pin covers the per-family `delivered()` rules on fixtures whose intent prose has no live conditional row whose condition is TRUE. The condition-met case is the one shape no fixture mints.

## 4. Where each fix belongs (analysis only; nothing changed in tree)

| Problem | Home layer | The law it needs |
|---|---|---|
| Manifest record self-contradiction | `ddd/_manifest.py` + the record schema | the mint must write the **adjudication**, not the rule: typed `coordinates: [{gav, scope, because: "<duty-id> <token> planned"}]` on the record; `delivered()` reads the typed field (O1), the intent drops the conditional prose for a flat scheduled list, and the evidence line lets the agent verify the join instead of guessing it |
| Prose-scraped promise set | `agent-container._manifest_coordinates` | delete the regex — it is the O1 violation, not a parser |
| Substring delivery test | same | `coord in text` matches `groupId:artifactId` only by spelling luck — a pom that uses `<artifactId>` with the groupId on its own tag defeats it; the check belongs in the stack-profile vocabulary (runner-aware), like every other join |
| discovery's private seed resolver | `domain-boundary-discovery-specialist._seeds` | call the ONE `workspace.resolve_seed(self.seed)`; delete the glob fallback or make it refuse when `SWARM_SEED` is set |
| no run-seed fact | board + gates | `<board>/seed.txt` written at first launch echo; `validate_domain_files` refuses a slice whose `metadata.source_description` differs from it (a refusal that names the remedy) |
| N-E unregistered suite | `run_gauntlet.py` | discovery-by-glob with explicit exclusions (the suite already prints its own count; make the count include every `test_*.py` or fail) |

## 5. Cost and residue

- Billed this round: 10 sessions (8 clean closes + 2 doomed manifest attempts — the park rule saved the third); wrong-seed round before it: 2 sessions.
- Board: `queue/T0-005` (permanently unsatisfiable as minted), `parked/agent-container.ai-chat-assistance.json`, `complete/` = strategy + 3 specs + T0-001…T0-004, planner sidecars/drafts under `/tmp/tasks/ai-chat-assistance-*` (root pass drafted; wave resumable at $0 by R5).
- `projects/ai-chat-agent-service/projects/ai-chat-assistance/` = this run's, stamped; no foreign trees; `projects/mcp_workspace/` untouched scratch.
- All watchers and sessions stopped (verified 0/0).

## 6. One-sentence diagnosis

The swarm plans a whole domain in one session per role now — and the run dies on the **only record the engine writes itself**, which hands the agent a conditional sentence, hands the gate the same sentence's unconditional list, and bills whoever trusts the prose.
