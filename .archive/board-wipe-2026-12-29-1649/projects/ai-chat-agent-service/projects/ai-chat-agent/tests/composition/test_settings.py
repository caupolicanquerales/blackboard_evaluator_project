import pytest

from app.composition import load_settings


def _get(settings, dotted_path):
    value = settings
    for part in dotted_path.split("."):
        value = getattr(value, part)
    return value


@pytest.mark.parametrize(
    ("dotted_path", "expected"),
    [
        ("turn.max_tool_calls", 5),
        ("turn.timeout_seconds", 30),
        ("turn.max_in_flight_per_session", 1),
        ("memory.context_recent_messages", 12),
        ("memory.context_token_limit", 16000),
        ("migrations.script_location", "migrations"),
        ("migrations.version_locations", ["migrations/versions"]),
        ("observability.log_sink.format", "jsonl"),
    ],
)
def test_load_settings_default_value_reads_tabled_default(
    monkeypatch, dotted_path, expected
):
    monkeypatch.delenv("APP_PROFILE", raising=False)

    settings = load_settings()

    assert _get(settings, dotted_path) == expected


def test_load_settings_app_profile_unset_selects_production_profile(monkeypatch):
    monkeypatch.delenv("APP_PROFILE", raising=False)

    settings = load_settings()

    assert settings.runtime.profile == "production"


def test_load_settings_app_profile_test_selects_test_profile(monkeypatch):
    monkeypatch.setenv("APP_PROFILE", "test")

    settings = load_settings()

    assert settings.runtime.profile == "test"
