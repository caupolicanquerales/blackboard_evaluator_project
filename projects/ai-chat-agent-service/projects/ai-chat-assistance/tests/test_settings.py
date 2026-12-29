import pytest
from pydantic import ValidationError

from app.settings import Settings

REQUIRED_NON_TEST_ENV = {
    "APP_PROFILE": "local",
    "DATABASE_URL": "postgresql://localhost/chat_assistance_test",
    "AUTH_JWT_ISSUER": "https://issuer.test",
    "AUTH_JWT_AUDIENCE": "chat-assistance-test",
    "AUTH_JWT_PUBLIC_KEY": "-----BEGIN PUBLIC KEY-----test-----END PUBLIC KEY-----",
}


@pytest.fixture
def non_test_env(monkeypatch):
    for name, value in REQUIRED_NON_TEST_ENV.items():
        monkeypatch.setenv(name, value)
    return monkeypatch


def test_settings_turn_timeout_seconds_loaded_from_profile_equals_30(non_test_env):
    settings = Settings(_env_file=None)

    assert settings.turn_timeout_seconds == 30


@pytest.mark.parametrize(
    "missing_name",
    ["DATABASE_URL", "AUTH_JWT_ISSUER", "AUTH_JWT_AUDIENCE", "AUTH_JWT_PUBLIC_KEY"],
)
def test_settings_non_test_profile_missing_required_key_refuses_to_construct(
    non_test_env, missing_name
):
    non_test_env.delenv(missing_name)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)
