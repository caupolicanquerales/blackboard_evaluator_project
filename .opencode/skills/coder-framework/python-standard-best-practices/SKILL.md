---
name: python-standard-best-practices
description: "Coder rules for clean, typed, modern Python method and function bodies. Applies to any Python framework."
---
# Scope
- Implement only the method/function `body`; preserve the contract's signature, decorators, and public name.
- Prefer clear, boring code over clever constructs. Fail early, minimize mutable state, and keep each branch explainable from the task intent.

# Naming
- Classes and exceptions use `PascalCase`; functions, methods, variables, and modules use `snake_case`.
- Constants use `UPPER_SNAKE_CASE`; booleans use `is_`, `has_`, `can_`, or `should_`.
- Use plural names for collections and verb-noun names for commands/actions.
- Avoid abbreviations, Hungarian notation, and one-letter names except short indexes or comprehensions whose scope is obvious.

# Body
- Keep contract parameters fixed. Use guard clauses before the successful path.
- Keep functions focused; prefer comprehension or standard-library composition only when it remains readable.
- Do not add unrequested flags, fallback behavior, classes, records, or helper APIs.
- Add a private helper only when the contract permits one; otherwise solve directly in the body.
- Query functions must not mutate caller-owned objects or unrelated state.

# Typing
- Use the pinned Python types and annotations exactly; do not loosen a typed boundary to `Any`.
- Prefer `Sequence`, `Mapping`, `Set`, and `Iterable` for read-only input contracts, and concrete `list`, `dict`, `set`, or tuples only where required.
- Use `Protocol` for behavioral ports and modern `X | None` syntax when the contract allows absence.
- Never use type ignores, casts, reflection, or dynamic `getattr` to silence a contract mismatch.

# Immutability and exposure
- Prefer immutable values, tuples, `frozenset`, frozen dataclasses, and copied input where ownership must be isolated.
- Do not expose mutable internal dictionaries, lists, or sets; return copies when the consumer must not mutate internal state.
- Do not use mutable values as default arguments. Use `None` plus local creation when the signature allows it.
- Avoid global mutable state and mutable class attributes.

# None and collections
- Treat `None` as a legal state only when the contract says it is.
- When absence is invalid, raise the exact tested exception instead of dereferencing or returning a placeholder.
- Prefer explicit empty collections to `None`; never use an empty list or dict as an implicit "not found" sentinel.
- Do not combine `or []`/`or {}` with populated inputs when doing so would hide an invalid type or value.

# Iteration and expressions
- Prefer `for` loops over opaque chained expressions when intermediate behavior matters.
- Keep comprehensions side-effect free and limited to one transformation/filter level.
- Never use `eval`, `exec`, broad dynamic dispatch, or mutation during a boolean expression.
- Compare against `None` with `is`/`is not`; avoid truthiness for values where `0`, `False`, or an empty string are meaningful.

# Errors
- Do not swallow exceptions with an empty `except`.
- Catch the narrowest exception owned by the body and re-raise or translate to the tested error type.
- Preserve useful exception chaining with `raise ... from ...` when translating.
- Do not use `assert` for runtime validation; assertions may be disabled.

# Side effects
- No logging, print, IO, sleeps, randomness, environment reads, networking, or process/global mutation unless the intent explicitly owns it.
- Use context managers for resources already named by the contract.
- Keep deterministic ordering and output where the test contract depends on it.

# Async
- In an `async` body, await only declared async callables; never create an event loop or call blocking IO.
- Do not create unowned tasks or background threads unless the task explicitly owns their lifecycle.
- Preserve cancellation and do not catch `CancelledError` unless the contract requires cleanup and re-raise.

# Payload rules
- Reproduce generic/base/protocol declarations through the payload's `implements` and `extends` fields; never duplicate header clauses in members.
- Put external symbols in `imports`; put unavailable but required symbols in `missing` rather than inventing definitions.
- Never alter the pinned signature, static/instance binding, or return shape to satisfy a local failure.
