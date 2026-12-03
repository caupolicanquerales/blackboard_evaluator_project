"""ONE reader for what an agent profile DECLARES, as data.

WHY THIS MODULE EXISTS (2026-12-03). The `.md` profile IS the agent's system prompt: the
law lives there, and the engine may only inject runtime data and pointers. But three
separate engine needs were about to each write their own parser of that file:

  * the copilot backend mirroring the profile's `deny` entries into `--deny-tool` argv;
  * "which role owns this artifact?" - the answer is already in the profile, because a
    role's `edit` allow-list IS its ownership declaration;
  * "was the agent ever told about a field the gate refuses on?" - an implicit contract
    is unfalsifiable while nobody reads the profiles as data.

The live proof of the third question: `tech_stack` appeared in NO profile and NO skill,
yet the planner resolves its skills, its record-key vocabulary and its language-keyed
rules from that field. The strategy agent therefore wrote a strategy that passed every
gate it was shown, the planner resolved nothing, and the wave parked. A gate that fires
on a rule the model was never given is a bug in the CONTRACT, not in the model.

So: parse once, answer many. No role names are hardcoded here - the role list is a
directory listing, ownership is derived from each profile's own grants, and a new agent
needs no edit to this file.
"""
import fnmatch
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# Where a profile lives, per harness. `.github/*.agent.md` is the copilot mirror of
# `.opencode/*.md`; the two BODIES must agree (the front matter differs by design).
PROFILE_DIRS = ((REPO / ".opencode" / "agents", ".md"),
                (REPO / ".github" / "agents", ".agent.md"))

# Grant patterns that are not repository paths: a bare wildcard, an absolute or a
# tmp/world-sandbox path. They say nothing about artifact ownership.
NON_ARTIFACT = ("*", "/tmp/**", "~/**", "**")

# Where a board artifact lives. A grant anchored anywhere else is a SOURCE-tree capability
# (`**/src/main/**` lets the assembly agent build, and `**/*spec*` lets the tester name a
# test file) - letting those participate in artifact ownership would report every source
# glob as an unclaimed board artifact and hide the real answer.
BOARD_PREFIX = "blackboard/"

FRONT_RE = re.compile(r"^---\n(.*?)\n---\n", re.S)


def _role_of(name):
    stem = Path(name).name
    for suffix in (".agent.md", ".md"):
        if stem.endswith(suffix):
            return stem[:-len(suffix)]
    return stem


def profiles(root=None):
    """{role: {"opencode": Path|None, "github": Path|None}} from the two profile trees.

    Derived from the filesystem, never from a role table: an agent added later is read
    automatically, which is the whole point of keeping this out of the engine's role
    constants."""
    base = Path(root) if root else REPO
    out = {}
    for sub, suffix in ((".opencode/agents", ".md"), (".github/agents", ".agent.md")):
        for path in sorted((base / sub).glob(f"*{suffix}")) if (base / sub).is_dir() else ():
            entry = out.setdefault(_role_of(path), {"opencode": None, "github": None})
            entry["opencode" if suffix == ".md" else "github"] = path
    return out


def _walk(text):
    """Yields (section, pattern, decision, inline) for every entry of `permission:`.

    `inline` separates the two spellings a profile uses and a backend must not confuse:
    `read: allow` (the whole tool, no path scope) versus

        shell:
          "*": deny
          "*reader_file.py*": allow

    (a path-scoped list whose `"*"` entry is a DEFAULT within that tool, not a denial of the
    tool itself). Flattening them together would turn a scoped deny into a bare `--deny-tool
    shell`, which on the copilot argv removes capabilities the grants give - so the traversal
    keeps the shape and each caller reads the view it needs."""
    m = FRONT_RE.match(text or "")
    if not m:
        return
    section, in_perm = None, False
    for line in m.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        stripped = line.strip()
        if indent == 0:
            in_perm = stripped.rstrip(":") == "permission"
            section = None
            continue
        if not in_perm:
            continue
        key, _, value = stripped.partition(":")
        key = key.strip().strip('"').strip("'")
        value = value.strip().strip('"').strip("'")
        if indent == 2 and not value:
            section = key
            continue
        if indent == 2:
            yield key, "*", value, True
            section = None
            continue
        if indent >= 4 and section:
            yield section, key, value, False


def permissions(text):
    """The `permission:` block as {section: [(pattern, decision)]}.

    Scalar entries (`read: allow`) appear as ("*", "allow"), so a caller asking "is `read`
    denied for this role" gets an answer either spelling. Malformed or absent blocks yield
    {} - an unreadable grant list must not invent a restriction, and must not invent a
    permission either."""
    out = {}
    for section, pattern, decision, _inline in _walk(text):
        out.setdefault(section, []).append((pattern, decision))
    return out


def scalars(text):
    """{tool: decision} for the INLINE entries only - the whole-tool grants and denials."""
    return {section: decision for section, _p, decision, inline in _walk(text) if inline}


def read(role, root=None):
    """One role's profile text (opencode first, copilot mirror as fallback)."""
    entry = profiles(root).get(role) or {}
    for key in ("opencode", "github"):
        path = entry.get(key)
        if path and path.is_file():
            try:
                return path.read_text(encoding="utf-8")
            except OSError:
                continue
    return ""


def grants(role, section="edit", allow_only=True, root=None):
    """The patterns one role may act on, from its own front matter."""
    pairs = permissions(read(role, root)).get(section, [])
    return [p for p, d in pairs if (d == "allow") == bool(allow_only)]


def write_grants(role, root=None):
    """Repository paths this profile is allowed to WRITE - i.e. the artifacts it owns.

    Wildcards and tmp paths are dropped: they grant capability, not ownership of a board
    artifact, and treating `/tmp/**` as an owned path would make every role the owner of
    every draft. Source-tree grants (`**/src/main/**`, `**/*spec*`) are dropped for the same
    reason: they are build/test capability, never a board artifact. A role with NO
    board-anchored grant produces nothing the engine can route to."""
    return [g for g in grants(role, "edit", True, root)
            if g not in NON_ARTIFACT and not g.startswith(("/", "~"))
            and g.startswith(BOARD_PREFIX)]


def board_path(name_or_path, root=None):
    """A repository-relative board path for a bare artifact FILE NAME.

    A refusal note quotes `execution-strategy-x.json`, not its directory; the engine knows
    where board artifacts live through `settings.COMPLETE_DIR`, so the two last components
    of that path are used rather than a literal - a test world that redirects the board
    keeps working, which a hardcoded "blackboard/complete/" would not."""
    rel = str(name_or_path).replace("\\", "/")
    if "/" in rel:
        return rel.lstrip("./")
    try:
        import settings
        anchor = Path(str(settings.COMPLETE_DIR)).name
    except Exception:
        anchor = "complete"
    return f"{BOARD_PREFIX.rstrip('/')}/{anchor}/{rel}"


def owner_for(rel_path, root=None):
    """Every role whose edit grants match this repository path.

    A tuple, not a string: EMPTY means the engine saw an artifact nobody may write (so no
    owner can be named - the honest answer is silence, not a guess). More than one is
    NORMAL and lawful: a consumer may hold a narrow amendment right over an artifact whose
    SCHEMA belongs to its producer (the planner may reword sentences inside the strategy,
    `never add, rename or delete a strategy key`), so "may write" is capability, not
    authorship. Use producer_for() when the question is who must fix it."""
    rel = board_path(rel_path, root)
    hits = [role for role in sorted(profiles(root))
            if any(fnmatch.fnmatch(rel, g) for g in write_grants(role, root))]
    return tuple(hits)


# Words that mark a profile sentence as an OUTPUT declaration (the profile states its own
# deliverable; that sentence, not the permission block, is what makes a role the producer).
_OUTPUT_WORDS = ("output", "deliverable", "write", "emit")


def _declares_output(role, token, root=None):
    """True when the role's OWN law names this artifact as something it writes.

    Matched against the body (front matter excluded), because the front matter lists what
    a role MAY touch while the body states what it PRODUCES. A path fragment is looked for
    on a line that also carries an output verb, so a passing mention ("read the
    execution-strategy file") does not claim authorship."""
    if not token:
        return False
    for which in ("opencode", "github"):
        for line in body_of(role, which, root).splitlines():
            low = line.lower()
            if token.lower() in low and any(w in low for w in _OUTPUT_WORDS):
                return True
    return False


def producer_for(rel_path, root=None):
    """The role whose own law says it WRITES this artifact - derived, never tabulated.

    The artifact's file-name stem is the token: a profile that names `execution-strategy-`
    in an output sentence is the producer of `execution-strategy-<slug>.json`. Writers whose
    grants match but whose law never claims the artifact are consumers with an amendment
    right, and they are NOT the party a blocker routes to.

    Falls back to every writer when no profile claims the artifact: a wrong-but-honest
    answer beats a invented one, and the contracts suite asserts the fallback is unused."""
    rel = board_path(rel_path, root)
    writers = owner_for(rel, root)
    if not writers:
        return ()
    stem = re.sub(r"[-_.]?[A-Za-z0-9]*\.json$", "", Path(rel).name) or Path(rel).stem
    claimed = [role for role in writers if _declares_output(role, stem, root)]
    return tuple(claimed or writers)


def unclaimed_artifacts(root=None):
    """Board paths that some profile may write but NO profile claims as its output.

    This is the ownership race / orphan-artifact report the suite pins: an unclaimed
    artifact has no producer, so a blocker naming it can never be routed to anyone."""
    out = {}
    for role in sorted(profiles(root)):
        for g in write_grants(role, root):
            token = re.sub(r"[-_.]?[\*\?].*$", "", Path(g).name)
            if token and not _declares_output(role, token.rstrip("-_."), root):
                out.setdefault(g, []).append(role)
    return out


def body_of(role, which="opencode", root=None):
    entry = profiles(root).get(role) or {}
    path = entry.get(which)
    if not path or not path.is_file():
        return ""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    m = FRONT_RE.match(text)
    return (text[m.end():] if m else text).strip()


def mirror_drift(root=None):
    """Roles whose two profile mirrors no longer carry the SAME law.

    The `.opencode` tree is what the opencode harness reads and `.github` what copilot reads;
    only their front matter may differ (different permission syntax per CLI). If the bodies
    drift, one backend runs a different agent than the other, and a rule the suite proves on
    one side is unenforced on the other - which is exactly the failure mode this repo keeps
    meeting (2026-12-03: `--deny-tool` accepted but not enforced by copilot). Written here as
    data so the suite can assert the invariant for EVERY role, present and future."""
    out = {}
    for role, entry in sorted(profiles(root).items()):
        a, b = body_of(role, "opencode", root), body_of(role, "github", root)
        if not a or not b:
            continue                      # one harness only: no mirror to agree with
        if a != b:
            shared = set(a.split()) & set(b.split())
            out[role] = {"only_opencode": len(set(a.split()) - shared),
                         "only_github": len(set(b.split()) - shared)}
    return out
