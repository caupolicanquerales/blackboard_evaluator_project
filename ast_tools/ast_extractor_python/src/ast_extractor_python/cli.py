from __future__ import annotations

import argparse
import json
import sys
import traceback
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from .errors import ErrorCode, ExtractionException
from .source_engine import extract as extract_source
from .test_engine import extract as extract_test


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ast-extractor-python", add_help=True)
    parser.add_argument("-s", "--src-dir")
    parser.add_argument("-t", "--target-class")
    parser.add_argument("--target-module")
    parser.add_argument("-m", "--target-method")
    parser.add_argument("--test-file")
    parser.add_argument("--target-type")
    parser.add_argument("--verbose", action="store_true")
    return parser


def execute(argv: Sequence[str]) -> tuple[dict[str, Any], int, bool]:
    args = _parser().parse_args(argv)
    source_mode = bool(args.src_dir or args.target_class or args.target_module or args.target_method)
    test_mode = bool(args.test_file or args.target_type)
    if source_mode and test_mode:
        raise ExtractionException(
            ErrorCode.USAGE_ERROR, "source and test extraction modes are mutually exclusive"
        )
    if test_mode:
        if not args.test_file or not args.target_type:
            raise ExtractionException(
                ErrorCode.USAGE_ERROR,
                "--test-file and --target-type are required together",
            )
        return extract_test(Path(args.test_file).resolve(), args.target_type), 0, args.verbose
    target = args.target_class or args.target_module
    if not args.src_dir or not target or not args.target_method:
        raise ExtractionException(
            ErrorCode.USAGE_ERROR,
            "source mode requires --src-dir, --target-class/--target-module, and --target-method",
        )
    return extract_source(
        Path(args.src_dir).resolve(), target, args.target_method
    ), 0, args.verbose


def main(argv: Sequence[str] | None = None) -> int:
    values = list(sys.argv[1:] if argv is None else argv)
    verbose = "--verbose" in values
    try:
        result, code, verbose = execute(values)
    except ExtractionException as error:
        result = {
            "status": "error",
            "errorCode": error.code.value,
            "message": error.message,
        }
        code = error.code.exit_code
        if verbose:
            print(traceback.format_exc(), file=sys.stderr)
    except SystemExit:
        result = {
            "status": "error",
            "errorCode": ErrorCode.USAGE_ERROR.value,
            "message": "invalid command line",
        }
        code = 1
    except Exception as error:  # noqa: BLE001
        result = {
            "status": "error",
            "errorCode": ErrorCode.INTERNAL_ERROR.value,
            "message": f"{type(error).__name__}: {error}",
        }
        code = 1
        if verbose:
            traceback.print_exc(file=sys.stderr)
    if code:
        print(f"ERROR: {result['message']}", file=sys.stderr)
    print(json.dumps(result, separators=(",", ":")))
    return code


if __name__ == "__main__":
    raise SystemExit(main())

