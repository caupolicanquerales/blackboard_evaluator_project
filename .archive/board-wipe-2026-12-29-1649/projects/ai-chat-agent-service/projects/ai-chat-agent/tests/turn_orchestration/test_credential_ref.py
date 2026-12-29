import pytest
from pydantic import SecretStr

from app.turn_orchestration import resolve_credential


def test_resolve_credential_configured_reference_returns_secret_str():
    secret = resolve_credential("llm.model_credential_ref")

    assert isinstance(secret, SecretStr)


def test_resolve_credential_configured_reference_masks_value_in_repr():
    secret = resolve_credential("tools.backend_credential_ref")

    assert "**********" in str(secret)


def test_resolve_credential_missing_reference_raises():
    with pytest.raises(Exception):
        resolve_credential("credential-reference-that-does-not-exist")


def test_resolve_credential_missing_reference_does_not_echo_reference_value():
    missing = "credential-reference-that-does-not-exist"

    with pytest.raises(Exception) as exc_info:
        resolve_credential(missing)

    assert missing not in str(exc_info.value)
