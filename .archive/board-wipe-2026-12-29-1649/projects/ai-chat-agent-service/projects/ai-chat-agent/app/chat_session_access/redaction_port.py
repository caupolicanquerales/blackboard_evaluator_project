from collections.abc import Mapping
from typing import Protocol
class RedactionPort(Protocol):
    def redact(fields: Mapping[str, object]) -> dict[str, object]:
        return dict(fields)