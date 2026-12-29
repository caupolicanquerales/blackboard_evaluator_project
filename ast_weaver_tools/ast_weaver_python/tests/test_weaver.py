from __future__ import annotations

import json
from pathlib import Path

from ast_weaver_python.cli import execute
from ast_weaver_python.errors import WeaveError
from ast_weaver_python.safety import resolve_target


def _run(tmp_path: Path, source: str, payload: dict) -> tuple[dict, int, Path]:
    target = tmp_path / payload["targetFile"]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source, encoding="utf-8")
    request = tmp_path / "payload.json"
    request.write_text(json.dumps(payload), encoding="utf-8")
    result, code = execute(["--root", str(tmp_path), "--changes-json", str(request)])
    return result, code, target


def _run_new(tmp_path: Path, payload: dict) -> tuple[dict, int, Path]:
    """Weave a unit whose target file - and its parent package directories - do not exist yet."""
    target = tmp_path / payload["targetFile"]
    assert not target.parent.exists() or not target.exists()
    request = tmp_path / "payload.json"
    request.write_text(json.dumps(payload), encoding="utf-8")
    result, code = execute(["--root", str(tmp_path), "--changes-json", str(request)])
    return result, code, target



def test_adds_fastapi_route_without_reformatting_siblings(tmp_path: Path) -> None:
    source = '''"""routes"""
from fastapi import APIRouter

router = APIRouter()

# keep this comment and spacing
@router.get("/ping")
async def ping() -> dict[str, str]:
    return {"status": "ok"}
'''
    payload = {
        "targetFile": "routes.py",
        "export": "__module__",
        "imports": ["from fastapi import Depends"],
        "operations": [{"op": "ADD", "text":
            '@router.post("/sessions")\nasync def create_session(session: str = Depends()) -> str:\n'
            '    return session\n'}],
    }
    result, code, target = _run(tmp_path, source, payload)
    assert code == 0 and result["status"] == "applied"
    text = target.read_text()
    assert '# keep this comment and spacing\n@router.get' in text
    assert '@router.post("/sessions")' in text
    assert text.count("from fastapi import") == 1
    assert "from fastapi import APIRouter, Depends" in text
    result, code = execute(["--root", str(tmp_path), "--changes-json",
                            str(tmp_path / "payload.json")])
    assert (result["status"], code) == ("no_op", 2)


def test_pydantic_fields_and_validators_are_patchable(tmp_path: Path) -> None:
    source = '''from pydantic import BaseModel, field_validator

class ChatSessionCreate(BaseModel):
    """Request."""
    prompt: str
    limit: int = 10

    @field_validator("prompt")
    @classmethod
    def valid_prompt(cls, value: str) -> str:
        return value.strip()
'''
    payload = {
        "targetFile": "models.py",
        "export": "ChatSessionCreate",
        "operations": [
            {"op": "PATCH", "text": "limit: int = 12\n"},
            {"op": "ADD", "text": "language: str = \"en\"\n"},
            {"op": "RENAME", "target": "prompt: str", "to": "content"},
            {"op": "REMOVE", "target": "language: str"},
        ],
    }
    _, code, target = _run(tmp_path, source, payload)
    text = target.read_text()
    assert code == 0
    assert "limit: int = 12" in text
    assert "content: str" in text
    assert "language:" not in text
    assert '@field_validator("prompt")' in text


def test_patch_preserves_async_and_existing_body_for_placeholder(tmp_path: Path) -> None:
    source = '''async def fetch(value: int) -> int:
    # important
    return value + 1
'''
    payload = {
        "targetFile": "service.py", "export": "",
        "members": ["async def fetch(value: int) -> int:\n    ...\n"],
    }
    _, code, target = _run(tmp_path, source, payload)
    text = target.read_text()
    assert code == 2  # function is semantically unchanged
    assert text.startswith("async def fetch")
    assert "# important" in text


def test_invalid_payload_refuses_empty_stub(tmp_path: Path) -> None:
    result, code, target = _run(tmp_path, "x = 1\n", {
        "targetFile": "bad.py", "export": "",
        "operations": [{"op": "ADD", "text": "..."}],
    })
    assert (result["errorCode"], code) == ("PAYLOAD_INVALID", 3)
    assert target.read_text() == "x = 1\n"


def test_syntax_gate_failure_writes_no_bytes(tmp_path: Path) -> None:
    source = "x = 1\n"
    _result, code, target = _run(tmp_path, source, {
        "targetFile": "bad.py", "export": "",
        "operations": [{"op": "ADD", "text": "def broken(:\n    pass\n"}],
    })
    assert code == 3
    assert target.read_text() == source


def test_path_jail_rejects_symlink_escape(tmp_path: Path) -> None:
    root = tmp_path / "root"
    root.mkdir()
    outside = tmp_path / "outside.py"
    outside.write_text("x = 1\n")
    (root / "link.py").symlink_to(outside)
    try:
        resolve_target(root, "link.py")
    except WeaveError as error:
        assert error.code == "TARGET_INVALID"
    else:
        raise AssertionError("escaped symlink was accepted")


def test_crlf_and_permissions_are_preserved(tmp_path: Path) -> None:
    source = "x = 1\r\n"
    target = tmp_path / "app.py"
    target.write_bytes(source.encode())
    target.chmod(0o640)
    request = tmp_path / "payload.json"
    request.write_text(json.dumps({
        "targetFile": "app.py", "export": "",
        "operations": [{"op": "ADD", "text": "def added() -> int:\n    return 1\n"}],
    }))
    _, code = execute(["--root", str(tmp_path), "--changes-json", str(request)])
    data = target.read_bytes()
    assert code == 0
    assert b"\r\n" in data and b"\n" not in data.replace(b"\r\n", b"")
    assert target.stat().st_mode & 0o777 == 0o640


def test_new_file_creates_parent_directories_and_unit_method(tmp_path: Path) -> None:
    # Mirrors the real T2-020 payload: a class the coder implements, in a package that does not exist.
    payload = {
        "targetFile": "app/agent_turn_orchestration/application/turn_cancellation.py",
        "export": "TurnCancellation", "kind": "class",
        "method": "cancel", "signature": "def cancel(self, session_id: str) -> bool",
        "returns": "bool",
        "members": [
            "def __init__(self) -> None:\n    self._tasks: dict[str, asyncio.Task[None]] = {}",
            "def register(self, session_id: str, task: asyncio.Task[None]) -> None:\n    self._tasks[session_id] = task",
        ],
        "body": "task = self._tasks.pop(session_id, None)\nif task is None:\n    return False\nreturn True",
        "imports": ["asyncio"],
    }
    result, code, target = _run_new(tmp_path, payload)
    assert code == 0 and result["status"] == "applied", result
    assert target.is_file() and target.parent.is_dir()
    text = target.read_text()
    assert "import asyncio" in text
    assert "class TurnCancellation:" in text
    assert "def __init__(self)" in text
    assert "def cancel(self, session_id: str) -> bool:" in text
    assert "task = self._tasks.pop(session_id, None)" in text
    assert "pass" not in text.split("class TurnCancellation:", 1)[1]  # placeholder stripped


def test_dataclass_payload_materializes_decorated_class_and_method(tmp_path: Path) -> None:
    # Mirrors T2-033: a frozen dataclass with fields as members and a self method.
    payload = {
        "targetFile": "app/agent_turn_orchestration/application/prompt_contract.py",
        "export": "PromptContract", "kind": "class",
        "annotations": ["dataclass(frozen=True)"],
        "method": "render", "signature": "def render(self, inputs: dict[str, str]) -> str",
        "returns": "str",
        "members": ["version: str", "template: str"],
        "body": "return self.template.format(**inputs)",
        "imports": ["from dataclasses import dataclass"],
    }
    result, code, target = _run_new(tmp_path, payload)
    assert code == 0 and result["status"] == "applied", result
    text = target.read_text()
    assert "@dataclass(frozen=True)" in text
    assert "class PromptContract:" in text
    assert "version: str" in text
    assert "    def render(self, inputs: dict[str, str]) -> str:" in text
    assert text.index("@dataclass(frozen=True)") < text.index("class PromptContract:")


def test_module_level_factory_added_alongside_class(tmp_path: Path) -> None:
    # A class export plus a module-level function (no self): both must land in the new file.
    payload = {
        "targetFile": "app/settings.py", "export": "AppSettings", "kind": "class",
        "members": ["debug: bool = False"],
        "method": "get_settings", "signature": "def get_settings() -> AppSettings",
        "returns": "AppSettings", "body": "return AppSettings()",
    }
    result, code, target = _run_new(tmp_path, payload)
    assert code == 0 and result["status"] == "applied", result
    text = target.read_text()
    assert "class AppSettings:" in text
    assert "debug: bool = False" in text
    assert "\ndef get_settings() -> AppSettings:" in text
    assert "    return AppSettings()" in text


def test_new_file_weave_is_idempotent(tmp_path: Path) -> None:
    payload = {
        "targetFile": "app/x/domain/thing.py", "export": "Thing", "kind": "class",
        "method": "name", "signature": "def name(self) -> str", "returns": "str",
        "members": [], "body": "return 'thing'",
    }
    first, code, target = _run_new(tmp_path, payload)
    assert code == 0 and first["status"] == "applied"
    text = target.read_text()
    again = tmp_path / "payload2.json"
    again.write_text(json.dumps(payload), encoding="utf-8")
    result, code = execute(["--root", str(tmp_path), "--changes-json", str(again)])
    assert code == 2 and result["status"] == "no_op", result
    assert target.read_text() == text


def test_resolve_target_allows_absent_file_keeps_jail(tmp_path: Path) -> None:
    root = tmp_path / "proj"
    (root / "app").mkdir(parents=True)
    # an absent file under a new directory resolves without raising
    resolved = resolve_target(root, "app/pkg/new_module.py")
    assert str(resolved).endswith("app/pkg/new_module.py")
    # an absolute path is still rejected
    try:
        resolve_target(root, "/etc/passwd")
    except WeaveError as error:
        assert error.code == "TARGET_INVALID"
    else:
        raise AssertionError("absolute path accepted")


def test_protocol_port_class_gets_base_and_selfless_method(tmp_path: Path) -> None:
    # Mirrors T2-010: a Protocol port whose method omits `self` yet lives inside the class,
    # with `extends` folded into the base so the Protocol import stays used.
    payload = {
        "targetFile": "app/chat_session_access/redaction_port.py", "export": "RedactionPort",
        "kind": "class", "extends": "Protocol", "method": "redact",
        "signature": "def redact(fields: Mapping[str, object]) -> dict[str, object]",
        "returns": "dict[str, object]", "body": "return dict(fields)",
        "imports": ["from collections.abc import Mapping", "from typing import Protocol"],
    }
    result, code, target = _run_new(tmp_path, payload)
    assert code == 0 and result["status"] == "applied", result
    text = target.read_text()
    assert "class RedactionPort(Protocol):" in text
    assert "    def redact(fields: Mapping[str, object]) -> dict[str, object]:" in text
    assert "from typing import Protocol" in text and "from collections.abc import Mapping" in text


def test_interface_kind_materializes_protocol(tmp_path: Path) -> None:
    payload = {
        "targetFile": "app/x/audit_port.py", "export": "AuditPort", "kind": "interface",
        "extends": "Protocol", "method": "append",
        "signature": "async def append(actor: str) -> None", "returns": "None",
        "body": "...", "imports": ["from typing import Protocol"],
    }
    result, code, target = _run_new(tmp_path, payload)
    assert code == 0 and result["status"] == "applied", result
    text = target.read_text()
    assert "class AuditPort(Protocol):" in text and "async def append(actor: str) -> None:" in text

