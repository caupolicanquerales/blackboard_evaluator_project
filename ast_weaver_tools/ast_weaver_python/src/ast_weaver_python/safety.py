from __future__ import annotations

import fcntl
import hashlib
import os
import stat
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .errors import WeaveError, target_error


def resolve_target(root: Path, relative: str) -> Path:
    """The absolute target path, jailed under ``root``.

    The target may be a file that does not exist yet: a coder unit that declares a brand-new
    module creates its own file. The jail is still enforced - every existing ancestor is resolved
    through symlinks so a link (or a linked directory) cannot escape ``root`` - but the final
    component is allowed to be absent (that is the whole point of a new unit).
    """
    if Path(relative).is_absolute():
        raise target_error("targetFile must be relative")
    base = root.resolve(strict=True)
    if not base.is_dir():
        raise target_error("root is not a directory")
    candidate = Path(os.path.normpath(str(base / relative)))
    # Resolve the nearest existing ancestor so a symlinked directory component still jails, then
    # re-append the not-yet-existing remainder (a new file, or new parent directories).
    existing = candidate
    while not existing.exists() and existing.parent != existing:
        existing = existing.parent
    remainder = candidate.relative_to(existing)
    target = existing.resolve(strict=True) / remainder
    try:
        target.relative_to(base)
    except ValueError as error:
        raise target_error("targetFile escapes --root") from error
    if target.is_dir():
        raise target_error("targetFile is a directory")
    return target


def read_source(path: Path) -> tuple[str, bool]:
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return "", False                        # a new unit: weave onto an empty module
    try:
        return data.decode("utf-8"), b"\r\n" in data and b"\n" in data
    except UnicodeDecodeError as error:
        raise target_error(f"target is not valid UTF-8: {error}") from error


@contextmanager
def file_lock(path: Path, timeout: float = 60.0) -> Iterator[None]:
    directory = Path(tempfile.gettempdir()) / f"ast-weaver-python-{os.getuid()}"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(directory, 0o700)
    key = hashlib.sha256(str(path.resolve()).encode()).hexdigest()
    lock_path = directory / f"{key}.lock"
    with lock_path.open("a+b") as handle:
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise WeaveError("IO_ERROR", "environment",
                                     f"timed out waiting for file lock: {path}")
                time.sleep(0.05)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def atomic_write(path: Path, text: str) -> None:
    actual = path
    if path.is_symlink():
        actual = path.resolve(strict=True)
    exists = actual.is_file()
    mode = stat.S_IMODE(actual.stat().st_mode) if exists else 0o644
    parent = actual.parent
    parent.mkdir(parents=True, exist_ok=True)      # a new unit may introduce its own package folder
    fd, temporary = tempfile.mkstemp(prefix=f".{actual.name}.", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, actual)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass

