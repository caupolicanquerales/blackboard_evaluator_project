---
name: java-springboot
description: Coder rules for Java (default 21; the strategy pin is exact) with Spring Boot 3. Method body generation, imports, idioms, anti-patterns.
---
# Syntax
Java at the strategy-pinned version (21 default; modern language features allowed at the pin, never assume 17-only), `jakarta.*` only. `body` = pure body. A table binding spelled WITHOUT a visibility modifier is a PUBLIC API member (frozen tests consume it across packages; the weaver lands the default) - never ship a package-private accessor the table did not spell. Framework annotations via fields, never in signature: `annotations` (type level: RestController, Service, Configuration...), `methodAnnotations` (GetMapping("/x"), RequestBody...) - no `@`, classes into imports. Parameter annotations (@Valid, @RequestBody, @PathVariable) stay inside `signature`. Observability units implement ONLY what the task tables: audit adapter persists the port's record shape, meters use the exact tabled names with bounded tags, a logger field is added only when the intent names the step - never invent ad-hoc log lines in other units' bodies.
# Payload shaping
- `kind` must include the SHARED floor (`.opencode/skills/code-weaver-dispatcher/builders/base_weaver.py`: `class`, `interface`/`protocol`/`port`, `method`, `exception`, ...); a language may add its own (`enum`, `record`, `sealed`) — the dispatcher defers a language-specific kind to this weaver, never refuses it. Spell supertypes in `extends`/`implements`.
- Missing class in red: `kind` + `members`: class: fields+ctor; interface: abstract sigs+empty body; enum: constants; record: one entry per component, never a joined line (bare components route to the header).
- Generic: `export` = `Box<T>` / `Table<K, V extends Comparable<V>>`; the shell carries parameters, members use them; ctors/methods never repeat `<T>`.
- IS-A (isInstanceOf, port injection, @Override blame): `"implements": ["NotificationGateway"]` / `"extends": "AuditHandler"` - header clause lands once; supertype FQNs into imports; interface payload: implements = extends. Never the header as a member.
- Static factory (`Order.from(cart)`): full `signature` `public static Order from(Cart cart)` - redeclared from the text (modifiers, generics, return), existing annotations kept; a bare signature keeps the current shape.
# Reactive
Mono/Flux per contract; never block (.block, sleep, sync IO); Sinks: check EmitResult (retry FAIL_NON_SERIALIZED only; FAIL_OVERFLOW per declared posture); bounded buffers, capacity+overflow from config; compose chains (.map/.flatMap/.onErrorResume), never subscribe in business code; @RestControllerAdvice + ProblemDetail; time/capacity from config only.
# Non-code payloads (config files)
When the unit's path is a configuration artifact, the payload is the FILE, and the file's FORMAT is decided by its KIND, not by how the plan spelled the pairs: a plan/intent tables KEY/VALUE facts as SEMANTIC property paths (`spring.r2dbc.url -> ${VAR}`) - serialize them in the artifact's NATIVE form (the active tech-stack skill's YAML CONFIG FORMAT clause): nested YAML mappings and sequences into `.yml`/`.yaml` (list-of-objects = sequence, never `key[0]` pseudo-lines); flat `key=value` into `.properties`; a dotted-LEAF key (`com.blackboard.telemetry: INFO`) is one key at its nesting level. NEVER copy a plan's dotted pairs into a structured document as flat lines, and never let the same fact exist in two artifacts with two values.
# Misc
imports: clean FQNs, no keyword/`;`/wildcards, no java.lang. `var` only when obvious. records for immutable payloads. Tests: StepVerifier (reactor-test).
# Security units (only when the task names a security token)
Chain DSL, the principal adapter, custody/crypto bodies: read `.opencode/skills/tech-stack/spring-security/SKILL.md` §Chain/§Adapter/§Custody/§Config once for the batch; the task's table wins over it, and a disagreement is reported, not re-decided.

# Performance units (only when the task carries a PB-/PI- claim)
Counting decorator, bounded retry/concurrency/timeout bodies, cache ACTIVATION, deterministic
saturation wiring: read `.opencode/skills/tech-stack/spring-performance/SKILL.md` once for the
batch - the same rule: the task's table wins, disagreements are reported, never re-decided.

# AI units (only when the task carries an AC-/AM- claim)
Port adapters over `ChatClient`/`EmbeddingModel`, the offline stub, output validation, memory:
read `.opencode/skills/tech-stack/spring-ai/SKILL.md` once for the batch; the adapter is the
only class importing the framework, and a use case holding a client is a defect you report.
The flow's declared invocation mode is part of the contract: in a reactive flow the model
`call()`, terminal and blocking, is wrapped - never `block()` on an event-loop thread (the
§Reactive rule, applied to model hops).
