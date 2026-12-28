---
name: fastapi-ai-architect
description: "Architect-tier AI mapping for FastAPI: maps closed AI capability tokens to Python/LangChain/LangGraph units, layers, mechanism identifiers, and configuration keys. Planning facts only."
---
# Scope
Use during planner phase 2 when the domain has an AI spec. Map its closed `AC-`/`AM-`
tokens onto FastAPI/Python units; do not implement bodies, tests, prompts, adapters, or
configuration values. The AI spec remains the authority for roles, topology, memory tier,
budgets, measurements, and refusal behavior.

The model/embedding boundary is one domain-owned port. Exactly one infrastructure adapter
imports LangChain, LangGraph, provider integrations, or the declared deep-agent package;
domain and application units stay framework-free. Execution mode is a plan fact:
FastAPI async paths use async model/graph invocation; synchronous mode must be explicitly
declared and must not run blocking work on an event-loop thread.

Implementation and tester details live in `tech-stack/langchain-ai/SKILL.md`. The planner
names the mechanism identifiers below; it never invents implementation or harvested types.

# Token -> unit, layer, mechanism, configuration
| token | unit_kind | layer | mechanism identifier the intent must spell | key owned by config |
|---|---|---|---|---|
| `prompt-contract` | prompt-contract | application + infrastructure | One versioned Python `PromptContract` with role, input placeholders, output-schema reference, refusal, and exact rendering surface; adapter consumes it through the model port, never an ad-hoc prompt string or framework template | - |
| `structured-output-guard` | output-validator | infrastructure | Tabled Pydantic output schema through the LangChain structured-output adapter; validate before trust, then bounded re-ask or named refusal | re-ask bound + validation mode |
| `context-budget-cap` | context-budget | application | Plan-owned context selector/assembler enforcing token, item, and payload bounds before port invocation; selection/truncation order and protected fields tabled | context/selection bounds |
| `fallback-model-route` | fallback-policy | infrastructure | Explicit port-route selector for timeout/provider failure/invalid output to the tabled alternate, cached answer, or refusal; no implicit framework fallback | timeout, route, and fallback keys |
| `retrieval-scope-guard` | retrieval-adapter | domain/application + infrastructure | Retriever returns identifiers/metadata; the plan's `permits(...)` check runs before document/entity hydration and before context assembly | top-k + tenant/owner scope keys if tabled |
| `tool-call-guard` | tool-guard | infrastructure + application | Typed LangChain tool delegates to the same use case as the human path; input schema and closed allow-list are tabled; unlisted operation is refused | allowed-tools key |
| `eval-golden-set` | eval-harness | test support | Versioned offline cases asserted as properties against the stub model port; no live endpoint and no wording equality | - |
| `memory-boundary` | memory-adapter | application + infrastructure | `sliding-window` bounded history; `rolling-summary` plan-owned compaction through the model port; `semantic-episodic` embeddings/vector retrieval behind scope guard. Session and durable storage must be named | window, retention, summary interval, or top-k |
| `offline-model-port` | model-port-adapter + offline-stub | port + infrastructure + test support | Tabled `ChatPort`/`EmbeddingPort` plus one provider adapter; explicit offline stub precedence returns queued structured answers, counts calls, and has no provider credentials | provider/test selection keys; test provider credentials absent |
| `token-cost-cap` | context-budget | application + configuration | Plan-owned per-call and per-flow accounting at the port boundary; named over-budget result is refuse/degrade/queue. Model options enforce the per-call ceiling only | flow budget + per-call token limits |
| `incremental-progress-stream` | stream-delivery | port + interface | Port emits typed progress events followed by one terminal result; FastAPI transport is the tabled SSE/streaming mechanism, with cancellation and terminal ordering explicit | idle timeout + event limits |
| `agent-handoff` | orchestration-router | application + infrastructure | Closed edge table from role to role with typed envelope; LangGraph conditional routing or deep-agent supervisor dispatches only through receiver ports | - |
| `loop-budget-cap` | loop-governor | application | Plan-owned turn counter plus LangGraph `recursion_limit`/bounded workflow configuration; named cycle-break result at the cap, proved by stub call count | max turns / recursion limit |
| `human-approval-gate` | approval-gate | application + interface + persistence | High-impact tool splits propose/execute; proposal persists `awaiting_approval`; LangGraph checkpoint interrupt/resume is the named resume channel; approval executes once, denial is terminal | resume retention/expiry |

# FastAPI integration rules
- Model ports, routers, embeddings, graph compilation, checkpointers, provider clients, and
  adapters receive dependencies through explicit providers. No module-level provider
  construction requiring credentials merely to import the app.
- LangGraph state is a tabled typed state/envelope; the graph owns transitions only. Nodes
  delegate to application ports and return validated partial state.
- Every edge in a graph or deep-agent topology is tabled. Unlisted transitions, peer calls,
  self-spawn, or tool-set expansion are plan defects, not framework defaults.
- Deep-agent supervisor/worker units require a role table, per-role tool allow-list,
  envelope, result validator, cancellation path, call budget, and parent topology. Filesystem,
  shell, network, or planning capabilities require explicit strategy duties.
- A human-approval pause is durable state, not a blocked request thread. The architecture
  names its persisted checkpoint/action record and the inbound resume surface.
- Streaming is required only when the AI spec carries `incremental-progress-stream`.
  A normal request/response unit must not be redesigned as streaming by implementation taste.

# Offline and test contract
- Every model/embedding access gets an offline port stand-in and a witnessed binding.
  Tests, graph compilation, and boot must not require provider credentials or network.
- Golden-set evidence asserts schema validity, refusal, selected tool, scope, budget,
  event order, call count, and terminal state. Model wording equality is forbidden.
- Approval tests require proposal/no-effect, approve/once, deny/refusal, and foreign or
  expired resume refusal.
- Handoff tests require permitted edge/receiver calls, unlisted-edge refusal, and the
  loop-budget break. A topology with handoff but no loop budget is refused.
- Graph/checkpoint tests use an in-memory checkpointer with deterministic thread IDs while
  preserving the same typed state and resume behavior as the durable adapter.

# Build coordinates
Schedule only coordinates required by the mapped capabilities and the pinned strategy:

| coordinate | scope |
|---|---|
| `langchain` | base runtime when any model/tool/structured-output port is planned |
| `langgraph` | only when graph orchestration, checkpoints, interrupts/resume, or graph streaming is planned |
| declared LangGraph checkpoint-store package | only when `human-approval-gate` or durable `memory-boundary` selects a real persistent store (for example a PostgreSQL/SQLite checkpoint adapter); the strategy chooses the store and package |
| `langchain-<provider>` | only the provider integration the strategy explicitly selects; provider name is a plan fact |
| declared deep-agent package | only when a multi-agent/supervisor capability explicitly selects it |
| `pydantic` / `pydantic-settings` | structured schemas and settings required by output/config contracts |
| `pytest`, `pytest-asyncio`, `httpx` | offline unit/ASGI/graph test surfaces |

Resolve exact compatible stable versions in the stage-0 manifest task. Never schedule
milestone, prerelease, provider, or deep-agent coordinates merely because this skill names a
capability.

# Plan closure
Each AC-/AM- row produces one tabled unit kind, layer, owner context, mechanism identifier,
config duty where applicable, and deterministic measurement. Missing role, envelope, edge,
bound, refusal, resume surface, memory technique, or mechanism is an `open_questions`
defect. Do not silently fill it.

# Trap
The graph and deep agents do not validate the architecture. Tests bind the domain port,
not model wording. Framework autonomy without an enumerated topology, scoped tools,
offline stub, and loop budget is an unbounded queue, not a valid AI design.