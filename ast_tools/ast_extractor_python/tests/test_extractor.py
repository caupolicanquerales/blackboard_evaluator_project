from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from ast_extractor_python.cli import main


def _write(root: Path, relative: str, text: str) -> Path:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_existing_source_extracts_fastapi_class_and_overloads(tmp_path: Path) -> None:
    src = tmp_path / "src"
    _write(
        src,
        "app/services/tax.py",
        '''from typing import overload
from fastapi import APIRouter

router = APIRouter()

class TaxCalculator:
    currency: str = "USD"

    def __init__(self, provider):
        self.provider = provider

    @overload
    def calculate(self, amount: int) -> int: ...

    @router.post("/tax")
    async def calculate(self, amount: float = 1.0) -> dict[str, float]:
        return {"tax": amount}
''',
    )
    result, code = _capture(
        "-s", str(src), "-t", "app.services.tax.TaxCalculator",
        "-m", "calculate",
    )
    assert code == 0
    assert result["status"] == "ok"
    assert result["overloadCount"] == 2
    assert "currency: str = \"USD\"" in result["fields"]
    assert "self.provider = provider" in result["fields"]
    assert result["overloads"][1]["modifiers"] == "async"
    assert '@router.post("/tax")' in result["overloads"][1]["decorators"]
    assert result["overloads"][1]["parameters"][0] == {
        "type": "float", "name": "amount", "default": "1.0",
        "kind": "positional", "varArgs": False,
    }
    assert result["method"] == "calculate(amount: float = 1.0)"
    assert "return {\"tax\": amount}" in result["methodSource"]
    assert "def calculate(self, amount: int)" not in result["methodSource"]


def test_pydantic_config_and_validators_are_preserved(tmp_path: Path) -> None:
    src = tmp_path / "src"
    _write(
        src,
        "app/models.py",
        '''from pydantic import BaseModel, ConfigDict, field_validator, model_validator

class Item(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str

    class Config:
        frozen = True

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        return value.strip()

    @model_validator(mode="after")
    def validate_item(self) -> "Item":
        return self
''',
    )
    result, code = _capture(
        "-s", str(src), "-t", "app.models.Item", "-m", "clean_name",
    )
    assert code == 0
    assert '@field_validator("name")' in result["methodSource"]
    assert "return value.strip()" in result["methodSource"]
    assert 'model_config = ConfigDict(extra="forbid")' in result["fields"]
    assert "class Config:" in result["fields"] and "frozen = True" in result["fields"]

    model_result, model_code = _capture(
        "-s", str(src), "-t", "app.models.Item", "-m", "validate_item",
    )
    assert model_code == 0
    assert '@model_validator(mode="after")' in model_result["methodSource"]


def test_existing_module_level_route_is_supported(tmp_path: Path) -> None:
    src = tmp_path / "src"
    _write(
        src,
        "app/api/routes.py",
        '''from fastapi import APIRouter
router = APIRouter()

@router.post("/sessions")
async def create_session(user: str) -> dict[str, str]:
    return {"user": user}
''',
    )
    result, code = _capture(
        "--src-dir", str(src), "--target-module", "app.api.routes",
        "--target-method", "create_session",
    )
    assert code == 0
    assert result["class"] == "app.api.routes"
    assert result["method"] == "create_session(user: str)"
    assert result["overloads"][0]["modifiers"] == "async"


def test_greenfield_contract_reads_ast_not_comments_or_strings(tmp_path: Path) -> None:
    test_file = _write(
        tmp_path,
        "tests/test_channel.py",
        '''from unittest.mock import Mock

def test_channel(calculator: TaxCalculator):
    # TaxCalculator(999)
    note = "TaxCalculator.ghost(1)"
    calculator = TaxCalculator(provider, "USD")
    other = TaxCalculator()
    value: int = calculator.calculate(amount)
    label = TaxCalculator.zero_rate("USD")
    calculator.open.return_value = expected
    calculator.open()
    calculator.flush.assert_called_once_with()
''',
    )
    result, code = _capture("--test-file", str(test_file), "--target-type", "TaxCalculator")
    assert code == 0
    assert result["constructors"] == [["provider", '"USD"'], []]
    assert [item["method"] for item in result["static_calls"]] == ["zero_rate"]
    assert [item["method"] for item in result["calls"]] == ["calculate", "open"]
    assert result["calls"][0]["returns"] == "int"
    assert result["calls"][1]["stubbed_to"] == "expected"
    assert result["verified"] == ["flush"]
    assert all("ghost" not in value for value in result["usage_lines"])
    assert any(
        line == "calculator = TaxCalculator(provider, \"USD\")"
        for line in result["usage_lines"]
    )


def test_test_with_no_target_usage_exits_two(tmp_path: Path) -> None:
    test_file = _write(tmp_path, "test_plain.py", "def test_plain():\n    assert 1 == 1\n")
    result, code = _capture("--test-file", str(test_file), "--target-type", "Missing")
    assert code == 2
    assert result["errorCode"] == "TARGET_NOT_FOUND"


def test_source_failure_exit_codes(tmp_path: Path) -> None:
    src = tmp_path / "src"
    _write(src, "app/service.py", "class Service:\n    def run(self):\n        return 1\n")
    _write(src, "app/broken.py", "class Broken:\n    def nope(\n")

    _, missing = _capture("-s", str(src), "-t", "app.missing.Type", "-m", "run")
    _, method = _capture("-s", str(src), "-t", "app.service.Service", "-m", "nope")
    _, syntax = _capture("-s", str(src), "-t", "app.broken.Broken", "-m", "nope")
    assert (missing, method, syntax) == (2, 3, 4)


def test_usage_and_verbose_traceback_contract(tmp_path: Path, capsys) -> None:
    assert main([]) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out)["errorCode"] == "USAGE_ERROR"
    assert "Traceback" not in captured.err

    broken = tmp_path / "broken.py"
    broken.write_bytes(b"\xff")
    assert main(["--test-file", str(broken), "--target-type", "X", "--verbose"]) == 4
    captured = capsys.readouterr()
    assert "Traceback" in captured.err


def _capture(*args: str) -> tuple[dict, int]:
    completed = subprocess.run(
        [sys.executable, "-m", "ast_extractor_python.cli", *args],
        capture_output=True,
        text=True,
        check=False,
    )
    return json.loads(completed.stdout), completed.returncode
