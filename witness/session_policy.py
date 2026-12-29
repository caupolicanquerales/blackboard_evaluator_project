"""Runtime session policy: the command allowlist and per-command caps the profiles only SAY.

`--allow-all-tools` makes every profile rule advisory on the Copilot backend, and the
total-call kill ceiling cannot tell a scoped test run from a forbidden build. This module
reads the session's own tool-call stream (`tool.execution_start`: toolName + arguments) and
decides, per call, whether the stage agent may do it. A violation kills the session at once
(the engine's scope guards then undo whatever the call managed to change). Stdlib only;
language-neutral - the tables name the engine's own tools, not toolchains.
"""
import json
import re
import shlex

import settings

SHELL_TOOLS = ("bash", "shell", "powershell")
WRITE_TOOLS = ("create", "edit", "write", "str_replace", "apply_patch", "str_replace_editor")

# `cd` is navigation, not capability: every `&&`/`;`/pipe segment is judged on its own, so a
# chained build (`cd x && ./mvnw test`) still dies at the build segment - while refusing the
# bare `cd` itself kills a session for doing nothing the law forbids, and one kill cascades
# every dependsOn descendant of the unit into error/.
_READ_ONLY = r"(ls|cat|cd|find|grep|head|tail|wc|sort|uniq|pwd|echo|test|stat)"
_TOOL_PY = r"python3?\s+\S*{script}\S*"

# regexes a shell SEGMENT must fully match, per agent
_SHELL_ALLOW = {
    settings.STAGE_AGENTS[1]: [rf"{_READ_ONLY}(\s.*)?", _TOOL_PY.format(script="run-test-tool.py") + r"(\s.*)?",
                               _TOOL_PY.format(script="write-red-phase.py") + r"(\s.*)?"],
    settings.STAGE_AGENTS[2]: [rf"{_READ_ONLY}(\s.*)?", _TOOL_PY.format(script="write-coder-changes.py") + r"(\s.*)?"],
    settings.STAGE_AGENTS[3]: [rf"{_READ_ONLY}(\s.*)?", _TOOL_PY.format(script="run-test-tool.py") + r"(\s.*)?",
                               _TOOL_PY.format(script="write-evaluate-results.py") + r"(\s.*)?"],
}

# (pattern, max calls PER UNIT of the session) - the profiles' "max 2 runs" made enforceable
_CAPS = {
    settings.STAGE_AGENTS[1]: [("run-test-tool.py", 2), ("write-red-phase.py", 2)],
    settings.STAGE_AGENTS[2]: [("write-coder-changes.py", 3)],
    settings.STAGE_AGENTS[3]: [("run-test-tool.py", 3), ("write-evaluate-results.py", 2)],
}

_FORBIDDEN_SYNTAX = re.compile(r"\$\(|`|<\(|\s>>?\s*[~/.\w]")
_REDIRECT = re.compile(r"\d?>{1,2}\s*([^\s;|&]+)")
_MKDIR = re.compile(r"mkdir\s+(?:-p\s+)?(\S.*)$")

# A segment that EXECUTES nothing the law governs must never be the reason a session dies, for
# the reason the module already spelt out for `cd`: refusing something that does nothing forbidden
# kills a session, and one kill cascades every dependsOn descendant of the unit into error/. Two
# such shapes recur when an agent drives the sanctioned carrier through a long path:
#   * a bare assignment `NAME=value` (the value is data, not a command; `$(` was already refused by
#     _FORBIDDEN_SYNTAX, and an assignment followed by a command is not a bare assignment);
#   * a file-mutating verb (tee/rm/touch) whose EVERY path argument sits inside the scope the agent
#     may already write - the same single write law that blanks a permitted `>` target or mkdir.
#     Such a segment's only capability is one the write-tool law already grants, so refusing it is
#     the documented `cd` mistake: it kills a session for nothing and cascades its whole subtree.
#     A delete/write reaching any OTHER path (production, a peer) is not capability-free and stands
#     refused - the teeth are exactly the write-scope predicate, never a name list.
_ASSIGN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=(?:'[^']*'|\"[^\"]*\"|[^\s;&|]*)$")
_FILE_WRITERS = ("tee", "rm", "touch")


def _writer_segment_targets(segment):
    """Path arguments of a leading file-mutating verb, or None when the segment is not one."""
    try:
        toks = shlex.split(segment)
    except ValueError:
        return None
    if not toks:
        return None
    head = toks[0].replace("\\", "/").rsplit("/", 1)[-1].lower()
    if head not in _FILE_WRITERS:
        return None
    return [t for t in toks[1:] if not t.startswith("-")]


def _segment_is_capability_free(agent, segment):
    if _ASSIGN.match(segment):
        return True
    targets = _writer_segment_targets(segment)
    if targets and all(_write_allowed(agent, target) for target in targets):
        return True
    return False


def _segments(command):
    """Split a shell command into its top-level segments on ||, &&, ; , | and newline.

    The split is QUOTE-AWARE: a metacharacter inside single or double quotes is part of an
    argument, not a boundary. A naive character split turns a lawful read-only command whose
    quoted pattern contains a pipe (a grep alternation `grep -E 'a|b'`, a sed range) into two
    segments, the second of which is the tail of the quoted text - it matches no allowlist
    entry, so the session is killed for doing nothing the law forbids, and the quarantine
    cascades every dependsOn descendant of the unit into error/. Splitting only OUTSIDE quotes
    keeps the teeth the comment above demands: an unquoted `cd x && ./mvnw test` still dies at
    the build segment.
    """
    cleaned = command.replace("2>&1", " ").replace("2>/dev/null", " ").replace(">/dev/null", " ")
    segments, buf, quote = [], [], None
    i, n = 0, len(cleaned)
    while i < n:
        c = cleaned[i]
        if quote:
            # a backslash escapes only inside double quotes (POSIX single quotes are literal)
            if c == "\\" and quote == '"' and i + 1 < n:
                buf.append(c); buf.append(cleaned[i + 1]); i += 2; continue
            buf.append(c)
            if c == quote:
                quote = None
            i += 1
            continue
        if c in "\"'":
            quote = c; buf.append(c); i += 1; continue
        if cleaned.startswith("&&", i) or cleaned.startswith("||", i):
            segments.append("".join(buf)); buf = []; i += 2; continue
        if c in ";|\n":
            segments.append("".join(buf)); buf = []; i += 1; continue
        buf.append(c); i += 1
    segments.append("".join(buf))
    return [s.strip() for s in segments if s.strip()]


def _allowed_targets(agent, command):
    """Blank out every redirection whose TARGET the agent may write: the shell-write law is
    one predicate with the write-tool law (`_write_allowed`), so a session is never killed
    for reaching a lawful path through `>` / `mkdir` while the same path via the write tool
    is allowed. Redirects to any other target survive and are refused below."""
    def _drop(m):
        target = m.group(1).strip("'\"")
        return " " if _write_allowed(agent, target) else m.group(0)
    out = _REDIRECT.sub(_drop, command)
    def _drop_dir(m):
        paths = m.group(1).split()
        return (" " if paths and all(_write_allowed(agent, p) for p in paths) else m.group(0))
    return _MKDIR.sub(_drop_dir, out)


def _write_allowed(agent, path):
    p = str(path or "").replace("\\", "/")
    if p.startswith("/tmp/"):
        return True
    import red_guard
    if agent == settings.STAGE_AGENTS[1]:
        return red_guard.is_test_path(p)
    if agent == settings.STAGE_AGENTS[2]:
        return "/blackboard/coder-changes/" in p or p.startswith("blackboard/coder-changes/")
    if agent == settings.STAGE_AGENTS[3]:
        import test_gate
        if "/blackboard/evaluate-results/" in p or p.startswith("blackboard/evaluate-results/"):
            return True
        suffix = "." + p.rsplit(".", 1)[-1] if "." in p.rsplit("/", 1)[-1] else ""
        return suffix in test_gate.SOURCE_SUFFIXES and not red_guard.is_test_path(p)
    return True


class SessionPolicy:
    """Stateful per-session checker; `observe(event)` returns a violation reason or None."""

    def __init__(self, agent, units=1):
        self.agent = agent
        self.units = max(1, int(units or 1))
        self.used = {}

    def observe(self, event):
        if not isinstance(event, dict) or not str(event.get("type", "")).startswith("tool.execution_start"):
            return None
        data = event.get("data") or {}
        tool = str(data.get("toolName") or "").lower()
        args = data.get("arguments") or {}
        if tool in SHELL_TOOLS:
            return self._shell(str(args.get("command") or ""))
        if tool in WRITE_TOOLS:
            path = args.get("path") or args.get("file_path") or ""
            if path and not _write_allowed(self.agent, path):
                return f"{self.agent} may not write {path}"
        return None

    def _shell(self, command):
        allow = _SHELL_ALLOW.get(self.agent)
        if allow is None:
            return None
        command = _allowed_targets(self.agent, command)
        if _FORBIDDEN_SYNTAX.search(command):
            return f"shell redirection/substitution is not allowed: {command[:120]}"
        for segment in _segments(command):
            if _segment_is_capability_free(self.agent, segment):
                continue
            if not any(re.fullmatch(rx, segment) for rx in allow):
                return f"command outside the {self.agent} allowlist: {segment[:120]}"
        for pattern, per_unit in _CAPS.get(self.agent, ()):
            if pattern in command:
                self.used[pattern] = self.used.get(pattern, 0) + 1
                if self.used[pattern] > per_unit * self.units:
                    return (f"{pattern} called {self.used[pattern]}x, cap is {per_unit} per unit "
                            f"({per_unit * self.units} this session)")
        return None


def for_agent(agent, units=1):
    """A SessionPolicy for the stage agents, None for every other role (their profiles stand)."""
    return SessionPolicy(agent, units) if agent in _SHELL_ALLOW else None


def check_line(policy, line):
    """Reason for one raw stream line, or None."""
    if policy is None:
        return None
    try:
        return policy.observe(json.loads(line))
    except (ValueError, TypeError):
        return None
