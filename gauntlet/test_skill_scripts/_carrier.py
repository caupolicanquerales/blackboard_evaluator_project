import importlib.util
import json
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CHECKS = []


def check(name, cond, detail=""):
    CHECKS.append((name, bool(cond)))
    if cond:
        print(" PASS " + name)
        return
    _fr = sys._getframe(1)   # the call site: a red line says where to look
    print(f" FAIL {name} [{Path(_fr.f_code.co_filename).name}:{_fr.f_lineno}]"
          f"  [{detail}]")


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
