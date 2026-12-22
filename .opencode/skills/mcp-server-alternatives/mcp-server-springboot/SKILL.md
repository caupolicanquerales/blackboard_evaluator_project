---
name: mcp-server-springboot
description: Creates Spring Boot Maven projects by calling the generateSpringBootProject tool of the Spring Boot MCP server running in the Docker image named by SPRINGBOOT_MCP_IMAGE in the project .env file. Use when the agent must check, start or create the springboot-mcp container, or generate a new Spring Boot project.
---
# Purpose
Spring Boot Maven project via `generateSpringBootProject(artifactId, ...)`; ready = `BUILD SUCCESS`|`PROJECT READY`.
# Facts
`SPRINGBOOT_MCP_IMAGE`/`SPRINGBOOT_MCP_PORT` (8900) from `.env`. Container `springboot-mcp`; MCP over SSE: GET /sse, POST /mcp/message?sessionId=...
# Step 1 - ensure container (one block, project root)
    export $(grep -v '^#' .env | xargs); P="${SPRINGBOOT_MCP_PORT:-8900}"; [ -n "$SPRINGBOOT_MCP_IMAGE" ] || { echo MISSING_IMAGE; exit 1; }
    S=$(docker ps -a --filter "name=^springboot-mcp$" --format '{{.Status}}')
    case "$S" in Up*) ;; "") if (command -v ss >/dev/null && ss -ltn "sport = :$P" | grep -q ":$P ") || (command -v lsof >/dev/null && lsof -iTCP:"$P" -sTCP:LISTEN >/dev/null); then echo PORT_BUSY; exit 1; fi; mkdir -p "$(pwd)/../mcp_workspace/projects"; docker run -d --name springboot-mcp --user "$(id -u):$(id -g)" -e HOME=/tmp -p "$P:8900" -v "$(pwd)/../mcp_workspace:/workspace" "$SPRINGBOOT_MCP_IMAGE" >/dev/null ;; *) docker start springboot-mcp >/dev/null ;; esac
    for i in $(seq 1 60); do c=$(curl -s -m 2 -o /dev/null -w '%{http_code}' "http://localhost:$P/sse"); [ "$c" = 200 ] && break; sleep 1; done; [ "$c" = 200 ] && echo READY || { docker logs --tail 50 springboot-mcp; echo NOT_READY; }
READY => Step 2; MISSING_IMAGE/PORT_BUSY/NOT_READY => report it + log tail, stop. Never `docker exec`; one shared container.
# Step 2
Call `generateSpringBootProject(dependencies, bootVersion, groupId, artifactId, javaVersion)`:
- `dependencies`: ONLY IDS VERIFIED IN THE LIVE METADATA. Query the catalog FILTERED, never
  raw - the whole metadata document is tens of thousands of tokens and re-rides EVERY later
  turn of this session. Pipe it through one selector IN THE SAME command so only the id/name
  pairs reach the transcript:
  `curl -s https://start.spring.io/metadata/client | python3 -c "import json,sys; rows=[x for c in json.load(sys.stdin)['dependencies']['values'] for x in (c.get('values') or []) if isinstance(x,dict) and x.get('id')]; print(*sorted(r['id']+' '+str(r.get('name','')) for r in rows), sep='\n')"`
  Pick the id whose name matches each plan artifact from that listing; NEVER invent or
  remember an id (an unknown id => whole request 400s). Artifacts the catalog does not list
  (test aggregates, reactive test libs)
  are NOT sent and NOT dropped from the plan: they are added by the Step 4 re-pin/require step,
  which writes them as BOM-managed test-scope dependencies and verifies the whole pom.
  Every plan artifact must be traceable at the end: either a metadata id was sent, or Step 4 `--require` lists it.
- `bootVersion`: NEVER silently the server default - resolve it from the intent's framework pin:
  the HIGHEST metadata release of the pinned major. If metadata lists NO release of the pinned major
  (generator retired it - 2026-11 reality: Boot 3.x is gone from Initializr while Central still
  publishes 3.5.x), that is the REPIN CASE: generate with the CURRENT catalog release and continue to
  Steps 3-4 BEFORE the move. Pass the PLAIN artifact version (`4.1.2`), NEVER the suffixed metadata
  id (`4.1.2.RELEASE` is not published on Maven Central: the container build dies on it and the tool
  returns BUILD FAILURE for a tree Step 4 could otherwise have fixed).
  The plan's pin wins over the generator's catalog; hand-editing the pom never does.
- `javaVersion` = the strategy's language pin, EXACT number. `artifactId` kebab-case (empty => default).
If the server rejects `javaVersion` as an unknown parameter, the running image predates it: report
`STALE_MCP_IMAGE` and stop - do NOT generate an unpinned scaffold. BUILD SUCCESS => Step 3 else report verbatim.
# Step 3 - verification (mandatory, all five checks; in the REPIN CASE checks 2-3 run
# AFTER Step 4 on the final pom - the generated 4.x tree is intentionally pre-repin)
`mcp_workspace/projects/<name>/pom.xml`:
1. `<java.version>` EQUALS the language pin (`21` matches "Java 21"; a `17` under any pin is drift).
2. `<parent><version>` matches the framework pin at its stated precision (pin 3 => `3.x.x`; `4.`
   under a 3-pin is drift; a full `x.y.z` pin must be equal - pass it whole to `--major`).
3. EVERY intent-named artifact appears in the pom (starter artifactIds + `spring-boot-starter-test`
   + `reactor-test` when named) - map each sent id back to its artifactId before checking.
4. `mcp_workspace/projects/<name>/mvn-build.log` contains `BUILD SUCCESS` - generation is not trusted
   from the tool's return text alone.
5. `mcp_workspace/projects/<name>/src/test/resources/application.properties` EXISTS and carries
   `spring.profiles.active=test` - the boot test's profile-activation route. It is a runtime CONFIG
   resource, not test code: when the generator omits it, YOU - the agent running this skill -
   CREATE IT with one shell line (`mkdir -p src/test/resources && printf 'spring.profiles.active=test\n' > src/test/resources/application.properties`).
   This is the one allowed file write after generation ("the container creates it" means the
   container AGENT, never the MCP image). Without it no profile document is ever active, and the
   only route left to a green boot is H2 as a base default - production wiring fiction (seed-002
   rerun 2026-11-13 13:41 live shape).
6. When the scaffold intent names a TEST-RUN TIMEOUT guardrail: the final pom must contain
   `forkedProcessTimeoutInSeconds` - add it with Step 4's script flag `--surefire-timeout
   <seconds>` (same sanctioned, verified, self-reverting edit; usable OUTSIDE the REPIN CASE -
   pass `--major` the planned major, the parent rewrite is idempotent when already conforming).
7. COMPOSITION-ROOT PLACEMENT: when the intent names the base package for the single
   composition root, the generated `*Application.java` must sit EXACTLY at that package.
   Initializr nests it one level deeper (`<base>.<artifact_with_underscores>`), and a root
   in a subpackage is a different, quieter failure than a missing one: the app boots, the
   scaffold's own smoke test passes (same package), while component scan covers only that
   subtree and every `@SpringBootTest` planned in a sibling package dies on the upward
   config search (2026-11-17 live: a whole domain's e2e and config gates burned attempts
   on it). The relocation is the second sanctioned post-generation edit - move the file
   and rewrite its package line, nothing else:
       APP=$(find src/main/java -name '*Application.java' | head -1)
       DIR=src/main/java/$(echo <base-package-dots> | tr . /)   # e.g. com/pulsestream/telemetry
       mkdir -p "$DIR" && sed -i "1s|.*|package <base-package-dots>;|" "$APP" && mv "$APP" "$DIR/"
   Its generated smoke test stays where it is (upward search now finds the root). Verify
   with `./mvnw -q -DskipTests test-compile`; still misplaced after ONE attempt => report
   BLOCKED with the found path - never leave the nested root silently.
Any miss => ONE regeneration with corrected params (fixed id list / resolved bootVersion); still missing
=> report `BLOCKED: generator lacks id <x>` with the exact list - never hand-edit the pom, never proceed.
`BLOCKED` leaves NO artifact at the task path and aborts the whole pipeline by design: it is reserved
for a true catalog gap, NEVER for the check-5/check-6 guardrails, which have sanctioned tools.
Report name, path, java version, boot version, status; never edit generated code beyond the
sanctioned edits above: the check-5 profile file, the check-6 script flag, the check-7
composition-root relocation.
# Step 4 - re-pin when the generator retired the planned major (REPIN CASE), and the
# sanctioned route for any Step-3 check-6 pom addition (works outside the REPIN CASE too)
Run the skill's deterministic transformation from the repository root (it rewrites ONLY
<parent><version> to the newest release of the pinned major read live from Maven Central, collapses
Boot-4-only per-starter test slices into `spring-boot-starter-test`, adds any `--require` artifact as
a BOM-managed test dependency, adds `--surefire-timeout <seconds>` as the surefire
`forkedProcessTimeoutInSeconds` guardrail when the intent names one, verifies with `mvnw -q -DskipTests
test-compile`, and RESTORES the original pom on any failure; this scripted edit is the one sanctioned
manifest change - never hand-edit the pom yourself):
    python3 .opencode/skills/mcp-server-alternatives/mcp-server-springboot/repin-parent.py \
        --project-root ../mcp_workspace/projects/<name>-<timestamp> --major <pinned major> \
        --require <plan artifacts the generator catalog lacked, e.g. test,reactor-test> \
        [--surefire-timeout <seconds>]
COMPANION VERSIONS: the Initializr pins a companion library (e.g. the Spring AI BOM) to the
framework release IT ships, so after a cross-major parent re-pin the companion property is left
on the NEWER line - the tree still `test-compile`s but dies at RUNTIME on an API the pinned
framework lacks.
For every companion the scaffold intent names whose release must track the pinned framework major,
add `--companion NAME=groupId:artifactId:compatibleMajor` (repeatable): the script resolves the
newest release of that BOM on the compatible line live from Central (the same mechanism as the
parent) and reverts itself if the whole pom no longer compiles. The pairing is stack data the
intent carries, never a number baked into the script - Spring AI tracks Boot by line (Boot 3.x ->
Spring AI 1.x, Boot 4.x -> Spring AI 2.x), so a Boot-3 plan re-pins `--companion
spring-ai.version=org.springframework.ai:spring-ai-bom:1`; a Boot-4 plan needs no companion (the
generator already emits the matching line).
status ok (with `to` = a <major>.x version, `changed[]` covering every catalog gap and
`verified: true`) => move to the domain root and finish; status error => report the JSON verbatim
and STOP: an unproven pin must not enter the board.
BUILD-MANIFEST AUGMENTATION (a duty of its own, not the REPIN CASE): when the task is an
engine-queued build manifest - its `path` names an ALREADY-DELIVERED build file and its
`build_coordinates` rows list `coordinate` + `scope` - the existing manifest is the TARGET:
run this same script ON THE DELIVERED TREE (its `<project-root>`, not a fresh generation). Route
each owed row by its scope - the script names no library, the rows are the caller's plan data:
- a `compile|test|runtime|provided` row -> `--add groupId:artifactId[:scope]` (version-less, the
  parent/BOM owns it);
- a row whose scope is `import` (a BOM the Boot parent does NOT manage, e.g. the AI layer) ->
  `--bom groupId:artifactId:major` (repeatable): the script resolves the newest STABLE release on
  that line live from Central (same mechanism as the parent and the companion - a milestone/RC/beta/
  snapshot pin is REFUSED, so the pom never carries a demo version) and writes a
  `<dependencyManagement>` `scope=import` block, creating it when absent. This is the ONLY sanctioned
  way to bring in a non-Boot-managed BOM; `--add` with scope `import` is rejected by design.
The script is idempotent on present artifacts, verifies `test-compile`, and reverts on any failure.
Regenerating the tree to carry the rows is FORBIDDEN (it would discard delivered code); stopping
because a manifest already exists governs only the scaffold-generation duty - never this one.
`changed[]` + `verified: true` over the owed rows => delivered; status error => report verbatim and STOP.
The script also maps known 4.x-only starters
to their 3.x equivalents (built-in proven table: `spring-boot-starter-flyway` ->
`flyway-core`, `spring-boot-starter-security-oauth2-resource-server` ->
`spring-boot-starter-oauth2-resource-server`, 4.x test-slices -> `spring-boot-starter-test`,
h2console dropped); a gap outside
that table fails verification, reverts itself, and must be added to the table by the operator -
never improvised around.
