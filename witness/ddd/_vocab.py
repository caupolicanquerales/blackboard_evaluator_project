"""ddd._vocab: module-level constants, verbatim (regexes, path templates,
vocabulary tables). Constants have no sibling dependencies, so this is the leaf."""
import json
from pathlib import Path
import re
import subprocess
import sys
import settings
from task_rules import STACK_KEYS, stack_table, stack_terms, strategy_layers

SECURITY_SPEC_PREFIX = "security-spec-"

STRATEGY_PREFIX = "execution-strategy-"

# Phase 1's inbound-surface table (the security step's join key). The architect writes it,
# the spec copies `name` VERBATIM into `authorization_matrix[].surface`, and the
# decomposition wires the unit that enforces the row to the unit that IS the surface.
# A surface the plan never names cannot get a row, and a row with no surface is invention.
SURFACE_KEYS = ("name", "kind", "context", "operations")

SURFACE_OPTIONAL_KEYS = ("traced_from", "method", "path")

SURFACE_KINDS = ("http", "consumer", "job", "cli", "internal-call")

# The keys phase 1's OWN gate refuses a strategy for missing. Declared once because it has
# two users that must never drift: the refusal messages below print these names, and the
# contracts suite asserts the artifact's PRODUCER profile names every one of them.
#
# That assertion is the fix for the class, not the instance (2026-12-03): `tech_stack` was
# required by three readers, refused by nothing, and named in NO profile and NO skill. The
# strategy agent therefore produced a strategy that satisfied every gate it was shown while
# omitting a field it had never been told existed, and the planner parked with no stack to
# resolve its skills from. A model cannot violate a rule it was never given - so either the
# rule is in the profile, or the gate is a trap.
STRATEGY_CONTRACT_KEYS = ("tech_stack", "bounded_contexts", "surfaces",
                          "contexts_without_inbound", "observability")

# A `principals[].source` may cite an entry of the slice (the law) or, on boards written
# before the trace was machine-checked, the NAME of the section it came from.
SECURITY_SOURCE_SECTIONS = ("actors", "external_systems", "external system", "context-map",
                            "cross_boundary_flows", "principals", "relationships")

# The spec's own key list (the skill's references/security-spec.schema.json is the same
# contract in data form): a missing surface is an unasked question, not an empty table the
# next agent reads as "none needed".
SECURITY_SPEC_KEYS = ("schema_version", "report_type", "slug", "metadata", "assumptions",
                     "trust_boundaries", "principals", "data_classification",
                     "authorization_matrix", "invariants", "secrets", "error_policy",
                     "duties", "risks", "open_questions")

SECURITY_ID_SECTIONS = ("assumptions", "trust_boundaries", "principals", "data_classification",
                        "authorization_matrix", "invariants", "risks")

SECURITY_VISIBILITY_FIELDS = ("log_visibility", "error_visibility", "export_visibility")

SECURITY_CAPABILITY_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+){0,3}$")

# FALLBACK ONLY: decision_point.layer is checked against the PLAN's declared
# strategy `layers` first (task_rules.strategy_layers); this legacy set applies only
# to strategies that declare no vocabulary. The engine owns consistency, the seed
# owns the architecture.
SECURITY_LAYER_WORDS = ("interface", "application", "domain", "infrastructure")

SECURITY_UNIT_KINDS = ("policy-port", "policy-adapter", "ownership-predicate", "validator",
                       "redaction", "audit-event", "credential-handling", "key-custody",
                       "classification-rule")

# A risk is discharged by a control this spec declares, OR accepted on the record - never left
# hanging. `RISK_ACCEPTED_PREFIXES` is the explicit form of "we will not mitigate this here": legal,
# but it must state its residual, and the pipeline prints it. An unbacked risk is the one finding a
# green run forgets, because nothing downstream is required to claim it.
RISK_ACCEPTED_PREFIXES = ("accepted", "none", "operator", "out-of-scope", "not-applicable")

# "Stack-agnostic" is only real if something checks it. The words below name a REALIZATION -
# a product, a library, an annotation, a file, a package path, a task id, an engine folder -
# and every one of them belongs to the architect (with the tech-stack skill) or to the
# container, never to this artifact. Ordinary English stays legal, so the list holds
# unambiguous proper nouns only: no "passport" (a traveller's document is PII), no "flask"
# (lab glassware is an asset), no "queue" (a buffer is a domain concept), no "react" or
# "angular" (verbs and adjectives first).
SECURITY_LEAK_WORDS = (
    "spring", "springboot", "spring-security", "springframework", "hibernate", "shiro",
    "keycloak", "passport-jwt", "passport-http", "fastify", "django", "gorilla-mux", "jsonwebtoken",
    "nestjs", "fastapi", "flyway", "liquibase", "logback", "log4j", "slf4j", "micrometer",
    "hashicorp", "istio", "envoy proxy", "tomcat", "undertow", "netty", "okhttp", "axios",
    "jackson", "gson", "serde", "webpack",
    # the performance/AI tiers' vocabularies (2026-11-19): the same law - a spec that names
    # a realization has decided the architect's job. Ambiguous common nouns stay OUT of the
    # list by doctrine (no "celery", no "prometheus", no "transformers").
    "hikaricp", "resilience4j", "langchain", "langgraph", "litellm", "vllm", "ollama",
    "openai", "anthropic", "pgvector", "pinecone", "weaviate", "memcached", "redis",
    "kafka", "rabbitmq", "sidekiq",
)

SECURITY_LEAK_RE = re.compile(
    r"\b(?:" + "|".join(SECURITY_LEAK_WORDS) + r")\b"
    # an annotation or decorator is a realization by shape, wherever it appears
    + r"|(?:^|(?<=\s))@[A-Za-z][\w.]*"
    # a framework-suffixed class name (UserController, BearerTokenFilter)
    + r"|\b[A-Z][A-Za-z0-9]*(?:Controller|Filter|Middleware|Interceptor|Decorator|Provider|"
      r"Guard|Bean|Repository|Strategy)\b"
    # a file name, a package path, a task id, or a board folder
    + r"|\b[\w.-]+\.(?:java|kt|kts|py|ts|tsx|js|jsx|go|rs|ya?ml|properties|toml|ini|sql|xml|json)\b"
    + r"|\b(?:[a-z][a-z0-9]*\.){2,}[a-z][a-z0-9]*\b"
    + r"|\bT[0-4]-\d{3}\b"
    # a stage NUMBER is a scheduling decision; the word "stage" in prose is not
    + r"|\bstage\s*[0-4]\b"
    # an agent name is a handoff to a session, not a requirement (metadata.agent is exempt)
    + r"|\bagent-(?:container|architect|coder|tester|evaluator|assembly|database|security|"
      r"performance|ai)\b"
    + r"|\b(?:blackboard|red-phase|coder-changes|ast-context|gate-cache|weave-results|"
      r"execution-strategy)\b", re.I)

# ONE home for the board's artifact filename shapes (2026-11-26: these prefixes were
# re-spelled as raw literals at a dozen sites - same "case per problem" growth as the
# toolchain tables that stacks.py consolidated; the layout belongs here, once).
DOMAIN_PREFIX = "domain-boundary-"

DOMAIN_GLOB = DOMAIN_PREFIX + "*.json"

CONTEXT_MAP_PREFIX = "context-map-"

CONTEXT_MAP_GLOB = CONTEXT_MAP_PREFIX + "*.json"

# ---------------------------------------------------------------------------
# PHASE 2 DUTY DIGEST (2026-11-20 context-blow-up fix)
# The architect's tasks phase used to read three raw specs (matrix rows, classifications,
# secrets, error policy, workload, risks - sections it never maps) plus three markdown
# mapping tables, and hand-join every duty's covers back to its rule row. The digest does
# that join in Python: ONE compact file with each duty carrying its own rule row, its
# expanded covers, and its mapping-table rows pre-attached. A token with no table row is
# recorded in `gaps` - visible, so the architect reads THAT table section instead of the
# whole file, and a missing row can never silently degrade into recall.
PHASE2_DIGEST_PREFIX = "phase2-digest-"

_SKILLS_REL = settings.SKILLS_REL

PHASE2_TABLES = {  # spec file prefix -> mapping table (the spring stack is the only one today)
    "security-spec-": f"{_SKILLS_REL}/tech-stack-architect/spring-security-architect/SKILL.md",
    "performance-spec-": f"{_SKILLS_REL}/tech-stack-architect/spring-performance-architect/SKILL.md",
    "ai-spec-": f"{_SKILLS_REL}/tech-stack-architect/spring-ai-architect/SKILL.md",
}

BUILD_COORDINATES_RE = re.compile(r"^#+\s*Build coordinates.*?$", re.M | re.I)

# ---------------------------------------------------------------------------
# PER-CONTEXT PLANNING (2026-11-20 architect split): the planner agent runs ONE
# session per bounded context, so the digest is sliced per context and the draft
# order is decided HERE, deterministically, from the context map: providers draft
# before consumers, because a session may only pin ids that already exist on disk
# (the symbol table) - a forward pin into an undrafted context is unlawful by
# construction, and the final batch emit is the only full-plan gate.
PHASE2_SLICE_PREFIX = "phase2-slice-"

STRATEGY_SLICE_PREFIX = "strategy-slice-"

# PHASE 1.5 (2026-11-25 root restructure): the domain-wide singletons - the ONE
# configuration-artifact unit and the ONE root admission gate - belong to a dedicated
# micro-planning pass, not to "whichever bounded context drafted first". The manifest
# itself is pure data and is ENGINE-queued by plan_build_manifest(). ROOT_CONTEXT is a
# reserved pseudo-context name; strategy validation refuses a real context that claims it.
ROOT_CONTEXT = "Root & Infrastructure"

# the flattened duty - everything a claim needs travels ON the duty (2026-11-20 context
# audit round 2: the slice's rules map repeated 5.2KB of spec rows the duties already
# joined; the planner session never needs authorization_matrix, principals, assumptions,
# trust_boundaries, secrets, error_policy or risks - the FULL digest keeps all of that
# for the repair pass, which is the only session that reads forensics)
SLICE_DUTY_JOIN_KEYS = ("surface", "test_duty", "measurement", "effect_on_deny",
                        "statement", "operation", "class", "threat")

# the y5 entry-shape keys ride the duty (2026-11-24 v4): the session gets the declared
# KIND and, for route-taking surfaces, the tabled method+path ON the record it discharges
# - the entry shape is decided in Python from the strategy table, never guessed per session
SLICE_DUTY_KEYS = ("spec", "spec_ref", "capability", "unit_kind", "obligation",
                   "owner_context", "covers", "table_row",
                   "surface_kind", "surface_method", "surface_path") + SLICE_DUTY_JOIN_KEYS

# ---------------------------------------------------------------------------
# PHASE 1.5 - the build manifest is ENGINE data (2026-11-25 root restructure).
# The stack tables' `# Build coordinates` rows are machine-readable pipe rows; the
# digest carries them per spec phase. The union of the rows whose capability
# condition is satisfied by the PLANNED duty set becomes the ONE stage-0 manifest
# task, queued deterministically before any planning session - which deletes the
# first-drafter bootstrap, the `missing_coordinates` gap channel and the asymmetric
# cognitive load from the plan, and makes every bounded-context session symmetric.
CAPABILITY_TOKEN_RE = re.compile(r"`([a-z][a-z0-9-]*)`")

# =====================================================================================
# THE PERFORMANCE AND AI SPECS (2026-11-19). Two more stack-agnostic planning phases
# between the strategy and the decomposition, cloned from the security step's contract
# because that contract is what keeps a specialist honest: abstract capability tokens
# keyed VERBATIM to phase 1's tables; every rule discharged by a duty; realization
# vocabulary refused at the gate; open questions stop the run; the author never grades
# itself - the engine does. Where they differ from security is decided BY THE DOMAIN:
#   * performance is the unconditional floor (every executable context has a load side,
#     like the observability floor: silence is not a decision, an exemption is);
#   * the AI phase runs only on a VERBATIM directive in the business description (an
#     AI capability is a product decision the discovery step transcribes and the engine
#     re-reads against the description file - never an agent's inference);
#   * BOTH carry a measurement law (the R5 lesson): a duty that can only be proven by a
#     wall clock or a live external call is not a stage-1 contract. The closed
#     measurement-kind enums are the machine form of "deterministic or unclaimed".
PERFORMANCE_SPEC_PREFIX = "performance-spec-"

AI_SPEC_PREFIX = "ai-spec-"

PERFORMANCE_SPEC_KEYS = ("schema_version", "report_type", "slug", "metadata", "assumptions",
                         "workload", "budgets", "invariants", "duties", "risks",
                         "open_questions")

AI_SPEC_KEYS = ("schema_version", "report_type", "slug", "metadata", "assumptions",
                "model_roles", "capabilities", "invariants", "duties", "risks",
                "open_questions")

# Deterministic proof surfaces only: every kind names something a stage-1 test can count
# or read without a clock. A limit that survives only as "must be fast" is the wall-clock
# flake waiting to happen in CI - the enum has NO timing member, and the refusal says so.
PERFORMANCE_MEASUREMENT_KINDS = ("query-count", "config-key", "status-code", "payload-size",
                                 "queue-depth", "deterministic-count")

AI_MEASUREMENT_KINDS = ("stub-call-count", "schema-validation", "config-key", "status-code",
                        "payload-size", "deterministic-count")

PERFORMANCE_UNIT_KINDS = ("admission-control", "rate-limit-policy", "concurrency-guard",
                          "cache-policy", "retry-policy", "pagination-rule",
                          "resource-ceiling", "batch-policy", "timeout-policy",
                          "budget-observer")

AI_UNIT_KINDS = ("model-port-adapter", "prompt-contract", "output-validator",
                 "context-budget", "fallback-policy", "retrieval-adapter", "tool-guard",
                 "eval-harness", "memory-adapter", "offline-stub",
                 # homes for the multi-agent trio and the delivery shape:
                 "orchestration-router", "loop-governor", "approval-gate", "stream-delivery")

# The AI capability vocabulary is CLOSED on purpose (the user's base set): an invented
# token is a capability no stack table can map, and the mapping tables carry rows for
# exactly these - a token outside the set means the spec decided something the architect
# has no lawful channel to realize.
AI_HANDOFF_TOKEN = "agent-handoff"  # ONE name for the topology-termination trigger (the
                                    # tuple member and the _specs probe restated it twice)
AI_CAPABILITY_TOKENS = ("prompt-contract", "structured-output-guard", "context-budget-cap",
                        "fallback-model-route", "retrieval-scope-guard", "tool-call-guard",
                        "eval-golden-set", "memory-boundary", "offline-model-port",
                        "token-cost-cap",
                        # the multi-agent trio (2026-11-19 operator review): a single-agent
                        # vocabulary silently permits an unbounded autonomous loop - each
                        # call valid and small, the cycle infinite. Delegation, termination
                        # and human custody are separate closed duties, not folklore:
                        AI_HANDOFF_TOKEN, "loop-budget-cap", "human-approval-gate",
                        # the DELIVERY-SHAPE token (2026-11-19 operator review): whether a flow
                        # holds a request-response connection or pushes incremental events is an
                        # architecture decision the spec must make visible to phase 2 - named
                        # transport-free (SSE/WebSockets/queues are the stack table's choice):
                        "incremental-progress-stream")

AI_STATEFULNESS = ("none", "session", "durable")

# Memory TECHNIQUE (2026-11-19 operator review): statefulness names the tier, the technique
# names how history is kept under the tier - window, compaction, or semantic recall. A
# memory decision without a technique leaves context-budget-cap unpairable (what gets
# truncated?) and phase 2 recalling a class name. Kept as a field on model_roles, NOT a
# 15th capability token: the token vocabulary is what duties claim and tables map; the
# technique refines one existing token's (memory-boundary) obligation, and keeping it out
# of the closed set holds PF12 parity stable.
AI_MEMORY_TECHNIQUES = ("sliding-window", "rolling-summary", "semantic-episodic")

# The AI law no spec may omit: model access is a PORT with an offline stand-in, and no
# gate may reach a live endpoint. An AI plan without this invariant can always be built
# to call the world from a unit test - which is how a drain bills real tokens on CI.
AI_REQUIRED_INVARIANT = "offline-model-port"

