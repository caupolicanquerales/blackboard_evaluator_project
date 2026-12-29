---
name: fastapi-security-architect
description: "Architect-tier FastAPI security mapping: converts closed security duties to Python/FastAPI units, layers, mechanism identifiers, and configuration keys. Planning facts only."
---
# Scope
Use during planner phase 2 when a security spec exists. For every duty, the mechanism
column is the identifier the intent must spell; prose citing a token is not a mapping.
Map one duty into one DAG-owned unit and never invent a mechanism the table does not
name. Bodies and test syntax live in `tech-stack/fastapi-security/SKILL.md`.

FastAPI has no single security chain equivalent. Authentication is an explicit dependency
or ASGI middleware, route authorization is a dependency/policy unit, and row ownership is
enforced where the lookup occurs. One infrastructure adapter alone imports provider/JWT
framework types; application/domain units receive a context-owned principal type.

# Capability token -> unit, layer, mechanism, config
| token | unit (`unit_kind`) | layer | mechanism identifier the intent must spell | key owned by config |
|---|---|---|---|---|
| `bearer-jwt-proof` | policy-adapter + credential-handling | infrastructure | Tabled `BearerTokenVerifier` dependency verifies signature, issuer, audience, expiry, algorithm, and clock skew, then returns `PrincipalContext`; never trust an unverified token | issuer, audience, algorithms, JWKS/verification material, clock-skew, offline test binding |
| `device-credential-proof` | credential-handling | infrastructure | Tabled device credential verifier over a structured credential store; identity, hash, scope/role, status, and lifetime are one record. No single hardcoded/default device | credential-store source, lifecycle, test seed/fail-fast posture |
| `mutual-tls-proof` | credential-handling | infrastructure | Mutual-TLS principal extractor from server-provided client-certificate context, mapped once into `PrincipalContext`; transport is not simulated inside business code | certificate/trust material, client-auth requirement, test transport substitute |
| `role-check` | policy-adapter | infrastructure | Authorization dependency such as `RequireRole`/`permits_role` over authenticated principal; dependency is attached to the tabled route | - |
| `scope-check` | policy-adapter | infrastructure | Authorization dependency such as `RequireScope`/`permits_scope`; claim/authority arrival comes from the same proving adapter, never a client header | accepted scope prefix/source if applicable |
| `device-binding-check` | ownership-predicate | application or domain | Plan-owned `binding.permits(principal, resource)` comparison at the use-case/entry point; mismatch refuses and audits | - |
| `service-credential-proof` | credential-handling | infrastructure | Service credential verifier and scoped service `PrincipalContext` over the same structured credential-home rules as device credentials | service credential source and lifecycle |
| `owner-scoped-query` / `tenant-scoped-query` | ownership-predicate + policy-adapter | domain/application + infrastructure | `permits(...)`/`by_id_and_owner(...)` or equivalent owner/tenant-bound repository method on the lookup unit; SQLAlchemy predicate binds owner/tenant parameters, never concatenates identity | - |
| `append-only-history` | policy-adapter | infrastructure | Tabled insert-only store port with no update/delete member; adapter appends revisions and the migration/database duty owns immutable DDL enforcement | - |
| `deny-by-default` | policy-port + wiring duty | infrastructure | Composition root registers an explicit security dependency for every protected route and rejects undeclared access; route omitted from the full surface policy is not silently public | - |
| `hashing` | credential-handling | infrastructure | Plan-named password/credential hasher with an algorithm id prefix and verification supporting the declared rotation overlap; no raw secret comparison | hash algorithm/work factor + rotation version |
| `field-encryption` / `envelope-encryption` | policy-adapter | infrastructure | Plan-owned store-boundary cipher adapter. AEAD gives a fresh nonce; envelope mode uses DEK/KEK. Its paired test proves stored bytes are not plaintext | key provider/bundle, purpose, algorithm/version |
| `tokenization` | policy-adapter | domain/store + infrastructure | Tabled token/opaque-store port mints and resolves surrogate references; raw reference never reaches responses, logs, or exports | token key/provider if required |
| `key-separation` | key-custody | configuration + infrastructure | Distinct named material/providers for transport, token verification/signing, and data encryption; one key cannot serve unrelated purposes | one key-source key per purpose |
| `credential-rotation` | key-custody | configuration + infrastructure | Rotation schedule and overlap are explicit; verifier/provider re-reads or reloads material within the tabled posture and never caches forever | rotation window/refresh posture |
| `external-key-store` | key-custody | configuration | Named secret-provider/environment/mounted-path resolution. Production artifact carries references only, and the support contract owns test substitutes | secret-provider reference/path |
| `log-redaction` | redaction | application port + infrastructure adapter | Tabled `RedactionPort` applied before logs/audit/export; egress adapter consumes the same bounded field posture | configured field names/categories only |
| `error-code-only` | classification-rule | interface + configuration | One FastAPI exception-handler/entry adapter returns safe code, human-safe message, and correlation id; stack, claims, SQL, row-existence, and provider detail are absent | error detail/stack/validation visibility keys |
| `audit-event` | audit-event | application + infrastructure | Tabled `AuditPort` plus one infrastructure adapter; security events are appended at the owning decision boundary, not emitted by an extra ad-hoc logger | audit retention/sink keys |
| `metric-tag-bound` | classification-rule | configuration + shared/infrastructure | Closed metric tag set and tag-refusal adapter; tenant/device/token/request identity is not a label unless explicitly permitted | meter/tag allow-list keys |
| `boundary-validation` | validator | interface | Typed Pydantic DTO and explicitly tabled parameter source/constraints; validation executes at the route dependency/body boundary | body/upload/collection limits |
| `typed-deserialization` | validator | interface | Typed FastAPI request model; no `dict[str, Any]`, raw `Request.json()`, or untrusted polymorphic decode | - |
| `opaque-reference` | policy-adapter | domain/store | Plan-owned `OpaqueReferenceGenerator` mints an unpredictable public id that is not derived from or reversible to the internal key and carries no PII | random/key source if required |

# FastAPI architecture delta
- **Import boundary:** exactly one infrastructure principal adapter imports JWT/OAuth,
  credential-provider, certificate, or secret-provider types. Application/domain code
  receives `PrincipalContext` and value objects, never framework tokens, `Request`, or
  provider claims.
- **One root-wide policy:** plan dependencies/middleware against the execution strategy's
  full `surfaces` table. A policy authored for one context cannot make a sibling's tabled
  route unreachable or implicitly public.
- **Authn before authz:** a role/scope dependency requires its tabled proof adapter. A
  role/scope check with no credential/proof duty is a plan hole, not a default principal.
- **Route is not row:** route dependencies authenticate and authorize an operation; the
  ownership-predicate remains at the repository/use-case lookup and binds owner/tenant.
- **DAG order:** ports and principal type -> ownership/role predicates -> provider and
  credential adapters -> root policy/dependency registration -> inbound handler -> config
  and egress units -> end-to-end permitted/denied/cross-owner slice.
- **One home per kind:** validators live on interface units; predicates on the lookup unit;
  credential and key custody split config/provider ownership; redaction/classification
  live on egress ports and adapters; audit owns its port, adapter, and persistence duty.

# Build coordinates
The engine queues the build manifest from these rows: ONE literal package per row, and a
conditional row names its capability tokens in backticks in the scope cell. These are the
defaults; a strategy `tech_stack.dependencies` entry for a token supersedes them.

| coordinate | scope |
|---|---|
| `fastapi` | runtime framework and typed dependency boundary |
| `pydantic` | runtime DTO and validation |
| `pydantic-settings` | runtime typed settings |
| `pyjwt[crypto]` | runtime, ONLY with `bearer-jwt-proof` |
| `argon2-cffi` | runtime, ONLY with `hashing`, `device-credential-proof` or `service-credential-proof` |
| `cryptography` | runtime, ONLY with `field-encryption` or `envelope-encryption` |
| `pytest` | test |
| `pytest-asyncio` | test |
| `httpx` | test ASGI request cases |

Resolve exact compatible stable versions in the stage-0 manifest task.

# Boot and test closure
- Every production control must have a deterministic test binding or explicit support
  fixture. Test material substitutes transport/key references only; it never disables
  signature verification, authorization, validation, or ownership predicates.
- Credential, TLS, verifier, secret-provider, and key-store construction is owned. Empty
  stores fail fast or receive an explicit test seed—never a fabricated fallback principal.
- Every authorization matrix row produces permitted, denied, and cross-owner request cases.
  The protected collaborator is absent on denials; owner/tenant reaches the store as a
  bound argument on permitted and cross-owner paths.
- Configuration-only claims are not controls. A key is joined to the adapter that reads it
  and the request/crypto/audit behavior proving it.

# Trap
A FastAPI route dependency can authorize a route and still leave an IDOR open. A security
mapping without its owner/tenant repository predicate, one full-surface registration,
explicit authentication proof, and deterministic three-case test is incomplete. Missing
mechanisms are plan defects to report, never framework guesses.