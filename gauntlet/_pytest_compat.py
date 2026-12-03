"""_pytest_compat - the minimal pytest surface the gauntlet modules use.

The gauntlet is written as STANDARD pytest (fixtures, tmp_path, monkeypatch,
parametrize, raises). Where the real package is installed, conftest imports it
and this file never runs. Where it is not (the runner images carry no pip),
mini_pytest registers this module as `pytest` so the same test files stay
importable and executable unchanged. Supporting a subset honestly beats a
second test framework: every name and semantic here mirrors pytest.
"""
import contextlib


class _Raises:
    def __init__(self, expected):
        self.expected, self.value = expected, None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is None:
            raise AssertionError(f"DID NOT RAISE {self.expected!r}")
        if not issubclass(exc_type, self.expected):
            return False
        self.value = exc
        return True


class _Mark:
    def parametrize(self, argnames, argvalues, ids=None):
        names = [n.strip() for n in argnames.split(",") if n.strip()]

        def deco(fn):
            cases = []
            for i, value in enumerate(argvalues):
                vals = value if isinstance(value, tuple) else (value,)
                cid = (ids[i] if ids is not None and i < len(ids)
                       else "-".join(str(v) for v in vals)[:120])
                cases.append((cid, dict(zip(names, vals))))
            fn._pyparam = cases
            return fn
        return deco

    def skipif(self, condition, reason=""):
        def deco(fn):
            if condition:
                fn._pyskip = reason or "condition"
            return fn
        return deco

    def skip(self, fn=None, reason=""):
        if fn is None:
            return lambda f: self.skipif(True, reason)(f)
        fn._pyskip = reason or "skip"
        return fn

    def __getattr__(self, name):          # unknown marks are no-op decorators
        def deco(fn):
            return fn
        return deco


mark = _Mark()


class Skipped(Exception):
    """pytest.skip(reason) inside a test body."""


def skip(reason=""):
    raise Skipped(reason)


def fixture(fn=None, scope="function", autouse=False, **kwargs):
    def deco(f):
        f._pyfixture = scope
        f._pyautouse = autouse
        return f
    return deco if fn is None else deco(fn)


def raises(expected):
    return _Raises(expected)


import_error = ImportError
