from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

from .errors import ErrorCode, ExtractionException


@dataclass(frozen=True)
class ParsedSource:
    path: Path
    source: str
    tree: ast.Module


def parse(path: Path, missing_what: str) -> ParsedSource:
    try:
        raw = path.read_bytes()
    except FileNotFoundError as error:
        raise ExtractionException(
            ErrorCode.TARGET_NOT_FOUND, f"{missing_what} not found: {path}"
        ) from error
    except OSError as error:
        raise ExtractionException(
            ErrorCode.IO_ERROR, f"cannot read {path}: {error}"
        ) from error
    try:
        source = raw.decode("utf-8")
        tree = ast.parse(source, filename=str(path), type_comments=True)
    except (UnicodeDecodeError, SyntaxError) as error:
        raise ExtractionException(
            ErrorCode.SOURCE_UNPARSEABLE,
            f"cannot parse {path} ({type(error).__name__}: {error})",
        ) from error
    return ParsedSource(path, source, tree)

