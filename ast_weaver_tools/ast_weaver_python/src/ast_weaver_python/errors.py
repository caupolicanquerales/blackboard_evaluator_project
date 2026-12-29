from dataclasses import dataclass, field


@dataclass
class WeaveError(Exception):
    code: str
    category: str
    message: str
    diagnostics: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        super().__init__(self.message)

    @property
    def exit_code(self) -> int:
        return {
            "PAYLOAD_INVALID": 3,
            "TARGET_INVALID": 4,
            "GATE_FAILED": 5,
            "IO_ERROR": 6,
            "USAGE_ERROR": 1,
            "INTERNAL_ERROR": 1,
        }[self.code]


def payload_error(message: str) -> WeaveError:
    return WeaveError("PAYLOAD_INVALID", "payload", message)


def target_error(message: str) -> WeaveError:
    return WeaveError("TARGET_INVALID", "target", message)


def gate_error(stage: str, diagnostics: list[str]) -> WeaveError:
    category = "semantic" if stage == "semantic" else "payload"
    return WeaveError("GATE_FAILED", category, f"{stage} gate introduced errors", diagnostics)

