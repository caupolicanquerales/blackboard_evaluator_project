"""mini_pytest - runs the gauntlet's pytest modules where pytest is not installed.

The suites ARE standard pytest files (fixtures, parametrize, monkeypatch); this
harness exists because the runner images carry no pip. It resolves the fixture
names conftest.py declares (engine_world session-scoped, tmp_path, monkeypatch),
expands _pytest_compat's parametrize marks, enforces the same autouse
section-guard semantics (a recorded failed check() fails the owning test), and -
with GAUNTLET_SHUFFLE=1 (or run_gauntlet.py --shuffle) - runs the MODULES in
random order to prove the split's module independence. Test order INSIDE a
module stays source order: sections carry their incident chain forward, the
same law the monolith had, now bounded by one file each.
"""
import importlib.util
import inspect
import os
import random
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
try:
    import pytest  # noqa: F401
except ImportError:
    import _pytest_compat
    sys.modules["pytest"] = _pytest_compat
from _pytest_compat import Skipped  # noqa: E402

import gauntlet_lib  # noqa: E402

try:
    import pytest  # noqa: F401
except ImportError:
    import _pytest_compat
    sys.modules["pytest"] = _pytest_compat
    import pytest

class MonkeyPatch:
    def __init__(self):
        self._undo = []

    def setattr(self, target, name, value=None, raising=True):
        if isinstance(name, str):
            old = getattr(target, name)
            if raising and old is None and not hasattr(target, name):
                raise AttributeError(name)
            self._undo.append(("attr", target, name, old))
            setattr(target, name, value)
        else:  # monkeypatch.setattr("pkg.mod.attr", value)
            mod, _, attr = name.rpartition(".")
            self.setattr(__import__(mod, fromlist=["_"]), attr, target)

    def delattr(self, target, name, raising=True):
        if hasattr(target, name):
            self._undo.append(("attr", target, name, getattr(target, name)))
            delattr(target, name)
        elif raising:
            raise AttributeError(name)

    def setenv(self, key, value):
        self._undo.append(("env", key, os.environ.get(key)))
        os.environ[key] = value

    def delenv(self, key, raising=True):
        self._undo.append(("env", key, os.environ.get(key)))
        os.environ.pop(key, None)

    def chdir(self, path):
        self._undo.append(("cwd", os.getcwd()))
        os.chdir(str(path))

    def undo(self):
        for entry in reversed(self._undo):
            if entry[0] == "attr":
                _, obj, name, old = entry
                setattr(obj, name, old)
            elif entry[0] == "env":
                _, key, old = entry
                if old is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = old
            else:
                os.chdir(entry[1])
            self._undo = []

def load_module(name):
    """Resolve a suite module: a dotted name inside a test folder package
    (test_plan_gates.test_pg_v) or a flat legacy module (test_x). Package modules
    load through the normal import machinery (parent first) so their relative
    imports (_shapes, _carrier) resolve exactly as pytest would resolve them."""
    dotted = name.replace("/", ".")
    if (HERE / dotted.replace(".", "/")).is_dir():
        # a package folder always outranks a same-named flat module (mid-migration,
        # both exist; the folder is the suite now)
        return importlib.import_module(dotted)
    if "." in dotted:
        parent, _, child = dotted.rpartition(".")
        load_module(parent)                 # registers the package first
        return importlib.import_module(dotted)
    path = HERE / f"{name}.py"
    if path.is_file():
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod
    raise FileNotFoundError(path)

def run(modules, shuffle=False, verbose=True, keyword=None):
    if shuffle:
        modules = modules[:]
        random.shuffle(modules)
    # reuse conftest's single session world (importing conftest boots it); a second
    # gauntlet_lib.boot() here would re-point settings and orphan the first board.
    try:
        import conftest as _conftest
        world = _conftest._WORLD
        _booted_here = False
    except Exception:
        world = gauntlet_lib.boot()
        _conftest = None
        _booted_here = True
    results, errors = [], []
    _module_autouse = [getattr(_conftest, n) for n in dir(_conftest)
                       if getattr(getattr(_conftest, n), "_pyautouse", False)
                       and getattr(getattr(_conftest, n), "_pyfixture", "") == "module"] \
        if _conftest else []
    # mirror conftest's early-boot contract: settings are redirected BEFORE test
    # modules import, so module-level constants resolve against the temp world
    for name in modules:
        if verbose:
            print(f"== {name}")
        mod = load_module(name)
        _mgens = []
        for fx in _module_autouse:
            try:
                g = fx()
                next(g)
                _mgens.append(g)
            except StopIteration:
                pass
            except TypeError:
                pass  # fixture needs args we don't drive at module scope
        tests = []
        for tname, obj in sorted(vars(mod).items(), key=lambda kv: _source_order(mod, kv[0])):
            if tname.startswith("test_") and callable(obj):
                # -k: the isolation probe. A section that only passes in module order is a
                # section with an undeclared dependency, and the only way to see that is to
                # ask the runner for that one section.
                if keyword and keyword not in tname:
                    continue
                cases = getattr(obj, "_pyparam", None)
                if cases:
                    tests += [(f"{tname}[{cid}]", obj, kw) for cid, kw in cases]
                else:
                    tests.append((tname, obj, {}))
        # NOTE: tests run in SOURCE order within a module on purpose - sections hand
        # globals forward (a documented chain like the monolith's). --shuffle proves
        # the modules are independent of EACH OTHER, which is what the split bought.
        for display, fn, kw in tests:
            if getattr(fn, "_pyskip", None):
                results.append((name, display, "SKIP"))
                if verbose:
                    print(f" SKIP {display} ({fn._pyskip})")
                continue
            tmpdir = Path(tempfile.mkdtemp(prefix="gauntlet-test-",
                                           dir="/tmp/opencode" if Path("/tmp/opencode").is_dir() else None))
            mp = MonkeyPatch()
            start = len(world.CHECKS)
            fx_defs = {n: v for n, v in vars(mod).items()
                       if getattr(v, "_pyfixture", None)}
            finalizers = []
            kwargs = dict(kw)

            def resolve(p):
                builtin = {"engine_world": world, "law": world,
                           "tmp_path": tmpdir, "monkeypatch": mp}.get(p)
                if builtin is not None:
                    return builtin
                if p in fx_defs:
                    fn = fx_defs[p]
                    args = {q: resolve(q) for q in inspect.signature(fn).parameters}
                    out = fn(**args)
                    if inspect.isgenerator(out):
                        value = next(out)
                        finalizers.append(out)
                        return value
                    return out
                return None

            for p in inspect.signature(fn).parameters:
                kwargs.setdefault(p, resolve(p))
            try:
                fn(**kwargs)
                bad = world.failures(start)
                if bad:
                    raise AssertionError("failed checks: " + ", ".join(bad)[:400])
                results.append((name, display, "PASS"))
            except Skipped as skip:
                results.append((name, display, "SKIP"))
                if verbose:
                    print(f" SKIP {display} ({skip})")
            except Exception as exc:  # noqa: BLE001 - the runner reports, never swallows
                results.append((name, display, "FAIL"))
                errors.append(f"{name}::{display}: {type(exc).__name__}: {exc}")
                if verbose:
                    print(f" FAIL {name}::{display}: {exc}")
                    if os.environ.get("MINI_TB"):
                        import traceback
                        traceback.print_exc()
            finally:
                for gen in finalizers:
                    try:
                        next(gen, None)
                    except StopIteration:
                        pass
                mp.undo()
                shutil.rmtree(tmpdir, ignore_errors=True)
        for _g in _mgens:
            try:
                next(_g, None)
            except StopIteration:
                pass
    checks = sum(1 for _n, ok in world.CHECKS if ok)
    print(f"\nCHECKS: {checks}/{len(world.CHECKS)}   "
          f"TESTS: {sum(1 for _m, _t, s in results if s == 'PASS')} passed, "
          f"{sum(1 for _m, _t, s in results if s == 'FAIL')} failed, "
          f"{sum(1 for _m, _t, s in results if s == 'SKIP')} skipped")
    for line in errors:
        print("   " + line)
    world.teardown()
    return 1 if errors or checks != len(world.CHECKS) else 0

def _source_order(mod, name):
    fn = getattr(mod, name, None)
    try:
        return (inspect.getsourcelines(fn)[1] if callable(fn) else 0, name)
    except (OSError, TypeError, ValueError):
        return (0, name)

if __name__ == "__main__":
    argv = sys.argv[1:]
    keyword = None
    for flag in ("-k", "--keyword"):
        if flag in argv:
            i = argv.index(flag)
            if i + 1 >= len(argv):
                sys.exit(f"{flag}: needs a substring")
            keyword = argv[i + 1]
            del argv[i:i + 2]
            break
    args = [a.removesuffix(".py") for a in argv]
    non_pytest = {"test_skill_scripts/suite", "test_swarm_watchers/suite",
                  "test_engine_decisions"}

    def _discover(folder=HERE):
        out = []
        for path in sorted(folder.rglob("test_*.py")):
            parts = list(path.relative_to(HERE).with_suffix("").parts)
            if not any(p.startswith("_") for p in parts):
                if "/".join(parts) in non_pytest or "test_engine_decisions" in parts:
                    continue
                out.append(".".join(parts))
        return out

    def _expand(target):
        """a module name, a flat file stem, or a folder (expands to its modules)"""
        slashed = target.replace(".", "/")
        if (HERE / slashed).is_dir():
            return _discover(HERE / slashed)
        return [target]

    mods = []
    for a in args:
        mods.extend(_expand(a))
    if not args:
        mods = _discover()
    # boot BEFORE any module import (module-level constants read redirected settings)
    sys.exit(run(mods, shuffle=bool(os.environ.get("GAUNTLET_SHUFFLE")), keyword=keyword))
