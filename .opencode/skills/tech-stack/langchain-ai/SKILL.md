---
name: langchain-ai
description: "Coder/tester rules for LangChain, LangGraph, and bounded deep-agent units: ports, structured output, tools, memory, graphs, offline stubs, and deterministic tests."
---
# Scope and import law
For `AC-`/`AM-` units, task/AI spec are authoritative; never infer provider, model, prompt,
tool, topology, memory tier, or budget. Only one infrastructure adapter imports LangChain,
LangGraph, provider SDK, or deep-agent objects. Domain/application ports expose context DTOs
and methods (`invoke`/`stream`/`embed`/`structure`), not `BaseChatModel`, `Runnable`, graph
state, messages, or vendor payloads. Embeddings use a separate port unless tabled otherwise.
# Prompt, output, and execution
- `PromptContract` carries tabled version, role, placeholders, output schema, and refusal.
  Preserve message roles; never assemble hidden prompts or log prompts, retrieved data,
  model text, secrets, or tool arguments.
- Use Pydantic/LangChain structured output; validate before trust. Never parse model prose.
  Invalid output may re-ask only within the tabled bound, then return declared refusal.
- Config owns model options, tokens, timeout, retries, and stop conditions—no literals.
  Async paths use `ainvoke`/`astream` and async tools, never blocking `invoke`/`batch`.
- Bound provider failure, timeout, invalid output, policy refusal, and over-budget outcomes.
  Stream typed progress then one terminal result; batch/concurrency are finite and ordered
  when tabled.
# Tools and retrieval
- A tool is a schema/allow-list wrapper delegating once to the same use case as the human
  path. Unlisted operations refuse; authorization/tenant checks stay in that use case.
- Retrieval returns identifiers/metadata, then re-checks human-path ownership before hydration.
  Selection is bounded by configured count/tokens/payload and cannot bypass prompt/tool scope.
- High-impact tools split persisted `propose` from approved `execute`; the resume channel owns
  approval, not a blocked thread.
# Memory and context
- `none`: complete envelope, no hidden state. `session`: bounded per-thread history, scoped
  IDs. `durable`: persisted/checkpointed state and explicit resume.
- `sliding-window` keeps configured recent turns; `rolling-summary` compacts once per tabled
  threshold through the model port; `semantic-episodic` embeds/retrieves with owner metadata
  and scope guard.
- Context assembly has token/item/payload ceilings and tabled truncation order; system policy
  and refusal contract are never silently dropped.
# LangGraph
- State is a tabled typed `TypedDict`/dataclass/Pydantic value; nodes are ports/reducers
  returning partial updates. Edges are an explicit table—no model-wording routing.
- Enforce `recursion_limit`/loop governor and named terminal cycle-break; no `None` success.
- Approval uses durable `interrupt(...)`: persist `awaiting_approval`; resume through
  `Command(resume=...)` or tabled wrapper. Resume is authorized and single-use/idempotent;
  replayed, foreign, expired, or denied values cannot execute. Revalidate after resume.
- Handoff edge/receiver/envelope, stream events, terminal event, checkpointer/store, and
  cancellation are tabled. Infrastructure owns persistence, not hidden node state.
# Deep agents
- A deep agent is a bounded supervisor/worker graph, not an autonomous loop. Each worker has
  tabled role, inputs, closed tool allow-list, envelope, call budget, and parent topology;
  parent and workers share one flow ceiling.
- Supervisor delegates through typed ports. Workers cannot self-spawn, call peers, alter
  topology, or expand tools. Parent validates/de-duplicates results before merge/continuation.
  Unlisted/duplicate handoffs refuse.
- Filesystem/shell/planning capabilities require tabled roots, command allow-list, and write
  permissions. No raw prompts, hidden reasoning, traces, or scratch files are results.
  LangGraph checkpoint/approval/retry/cancellation/budget rules apply at every depth.
# Offline port and tests
- Production ports have deterministic stubs recording calls and returning queued
  schema-shaped answers/failures. Test binding is witnessed; credentials/network are absent.
  Never select adapters by import order/monkeypatch; stubs never enter production.
- Golden sets assert properties—schema/refusal/status/tool/budget/scope/event order/envelope—
  never exact model wording. Assert call bounds, no leakage, and configured ceilings.
- Tools: allowed executes once; unlisted refuses. Approval: propose/no effect, approve/once,
  deny/refusal, foreign/expired resume refusal. Handoffs: permitted edge runs, unlisted
  refuses, cycle reaches named break within the bound.
- Memory: window/summary threshold and owner separation. Streaming: progress before terminal,
  none after, cleanup on cancellation. Graph/deep-agent: real transitions with offline stub
  and in-memory checkpoint; verify state, route, resume, topology, result validation.
- Inject clocks/IDs/timeouts. No sleeps, timing equality, live endpoints, or random fixtures.
# Prohibitions
No model objects in domain signatures, hidden state/prompts/credentials, unrestricted tools,
unbounded recursion, raw-output parsing/logging, direct vendor calls outside the adapter,
framework facts harvested from code, or guessed missing plan facts.
