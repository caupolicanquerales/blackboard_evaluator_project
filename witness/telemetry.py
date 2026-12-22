"""No-op tracing surface used by the board daemons.

Every helper here is inert: `span()` yields `None`, `mark_error()` does nothing,
`task_attributes()` is a pure field projection. Call sites guard on `current is not
None` before touching a span, so an inert tracer is the documented, supported path.

A former optional OpenTelemetry integration was never wired to any entrypoint and was
removed as dead code. Re-introduce a real tracer only with a wiring
call-site, not a dormant half-module.
"""
import contextlib


@contextlib.contextmanager
def span(name, attributes=None):
    """An inert tracing span. Yields None; callers must treat the yielded handle as optional."""
    yield None


def mark_error(current, reason):
    """Record an error on a span. No-op: there is no live tracer to record against."""
    return None


def task_attributes(task):
    """Pure projection of the board fields worth attributing to a span (used by callers to
    build their own context); needs no tracer and stays useful regardless of the shim above."""
    if not isinstance(task, dict):
        return {}
    return {
        "task.id": task.get("id"),
        "task.stage": task.get("stage"),
        "task.kind": task.get("kind"),
        "task.target_agent": task.get("targetAgent"),
        "task.path": task.get("path"),
    }
