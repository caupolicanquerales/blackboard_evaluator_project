from dataclasses import dataclass
from enum import Enum


class ErrorCode(str, Enum):
    USAGE_ERROR = "USAGE_ERROR"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    TARGET_NOT_FOUND = "TARGET_NOT_FOUND"
    METHOD_NOT_FOUND = "METHOD_NOT_FOUND"
    SOURCE_UNPARSEABLE = "SOURCE_UNPARSEABLE"
    IO_ERROR = "IO_ERROR"

    @property
    def exit_code(self) -> int:
        return {
            ErrorCode.TARGET_NOT_FOUND: 2,
            ErrorCode.METHOD_NOT_FOUND: 3,
            ErrorCode.SOURCE_UNPARSEABLE: 4,
            ErrorCode.IO_ERROR: 6,
        }.get(self, 1)


@dataclass
class ExtractionException(Exception):
    code: ErrorCode
    message: str

    def __post_init__(self) -> None:
        super().__init__(self.message)

