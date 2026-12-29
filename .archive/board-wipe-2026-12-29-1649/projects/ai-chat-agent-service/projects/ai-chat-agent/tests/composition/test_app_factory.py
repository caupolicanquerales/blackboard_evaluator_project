from fastapi import FastAPI

from app.composition import Settings, create_app, load_settings


def test_create_app_no_arguments_returns_fastapi_instance():
    app = create_app()

    assert isinstance(app, FastAPI)


def test_load_settings_log_sink_format_jsonl_returns_settings_with_jsonl_format():
    settings = load_settings()

    assert isinstance(settings, Settings)
    assert settings.observability.log_sink.format == "jsonl"


def test_load_settings_log_sink_rotation_map_returns_max_bytes_and_backup_count():
    settings = load_settings()

    rotation = settings.observability.log_sink.rotation

    assert "max_bytes" in rotation
    assert "backup_count" in rotation
