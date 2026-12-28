---
name: fastapi-security
description: "FastAPI coder/tester security: authentication, authorization, ownership, custody, crypto, redaction, and deterministic security tests."
---
# Scope
Read only for a security-bearing task (`AZ-`, `SI-`, `DC-`, `TB-`, `SD-` or tabled capability).
Task/AST tables win; report disagreement, never re-decide the posture.
# Authentication and route policy
- One dependency/ASGI middleware verifies bearer, API/device/service proof, or server-supplied
  mTLS identity and returns a domain `PrincipalContext`. Missing, malformed, expired, revoked,
  or unverifiable proof fails closed—never an anonymous/default tenant.
- Deny by default with `APIRouter(..., dependencies=[Depends(require_authorized_principal)])`;
  new routes inherit it. Public routes must be explicitly tabled. Do not rely on endpoint
  order, CORS, hidden routes, or client fields.
- Bearer, cookie/session, and certificate flows stay separate. Cookie flows own CSRF,
  secure/same-site flags, expiry, and logout; bearer flows do not silently acquire sessions.
- Register `app.add_exception_handler` for `HTTPException`, `RequestValidationError`, and
  unhandled exceptions. Emit one opaque shape: safe code, message, correlation id—never stack,
  SQL, claims, provider details, or resource-existence disclosure.
# Principal and ownership
- Exactly one infrastructure adapter imports JWT/OAuth/credential-provider types.
  Domain/application code receives immutable `PrincipalContext`/`TenantScope`, not `Request`,
  tokens, raw claims, or provider objects.
- Identity, role, scope, tenant, and owner come from verified proof. Client fields cannot
  override them. Missing required claims deny; roles/scopes are maxima, not ownership bypasses.
- Route dependencies authorize operations, not rows. The lookup unit binds identity plus
  owner/tenant in the repository query; never fetch broadly and authorize in memory.
  Cross-owner responses match not-found unless audit-only distinction is tabled.
# Validation and credentials
- Use typed Pydantic models and tabled `Path`/`Query`/`Header`/`Cookie`/`Depends` sources.
  No raw `Request.json()`, `dict[str, Any]`, untrusted polymorphic decode, or client filename
  as a storage path.
- Store hashes, never raw secrets. Structured credentials carry tabled id/hash/scope/status/
  lifetime; expiry/revocation denies. Rotation verifies old material only for the stated overlap.
- `bcrypt`/`argon2` work is blocking CPU: use the async helper or bounded
  `run_in_threadpool`; never block FastAPI's event-loop thread.
# Custody, crypto, and egress
- Encrypt only at the tabled store boundary using the declared AEAD with a fresh nonce and
  authenticated data. Envelope mode uses separate DEK/KEK; persist algorithm/version/nonce.
- Transport, token, and data keys have separate providers/purpose. Never log, return,
  serialize, or retain keys beyond rotation policy. Tokenization/opaque references are
  one-way/non-derivable; append-only stores expose insert, not update/delete.
- Apply `RedactionPort` before logs/errors/audit/exports. Audit uses one application port and
  adapter; metrics use a closed tag allow-list. `BaseSettings` owns verifier, lifetime/skew,
  credential/key, CSRF, redaction, and rotation references—never production literals.
# Coder and test wiring
- Preserve Python `decorators`/`function_decorators` when emitted; otherwise carry complete
  router/endpoint declarations in `members` or body. Never emit Java `methodAnnotations`.
- External types go in `imports`, absent required symbols in `missing`. Security bodies are
  deny-first: no fallback tenant, default role, broad `except`, live provider, or success-shaped
  failure. Test `dependency_overrides` replaces principal/credential/key ports—not the policy
  under test.
# Tester law
For every authorization row drive the entry with:
1. **Permitted**—valid principal and owned resource: expected 2xx and boundary call.
2. **Denied**—absent/invalid/expired proof or role/scope failure: exact 401/403, opaque body,
   and no protected-collaborator call.
3. **Cross-owner**—valid caller and another tenant's well-formed id: missing-equivalent
   response/audit; owner/tenant reaches the repository as a bound argument.
Assert verifier issuer/audience/algorithm/expiry/claims; cookie CSRF/flags/expiry where
tabled; rotation/revocation; fresh-nonce round-trip and wrong-key refusal; no secrets in
repr/log/error/audit; bounded redaction/tags. Use deterministic fixtures—no live provider,
secret service, network, or certificate chain.
# Prohibitions
No default tenant, wildcard grant, client-declared authority, unrestricted pre-authorization
query, disabled verifier, permissive CORS/CSRF, raw secret, home-grown crypto, swallowed
denial, or weakened production control.
