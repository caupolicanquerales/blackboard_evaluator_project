from app.chat_history.infrastructure import create_history_sessionmaker
from app.composition import load_settings


def _engine_of(sessionmaker):
    return sessionmaker.kw["bind"]


def test_create_history_sessionmaker_pool_size_equals_pool_max_size_setting():
    settings = load_settings()

    sessionmaker = create_history_sessionmaker(settings)

    engine = _engine_of(sessionmaker)
    assert engine.pool.size() == settings.persistence.pool_max_size


def test_create_history_sessionmaker_pool_size_plus_max_overflow_never_exceeds_pool_max_size():
    settings = load_settings()

    sessionmaker = create_history_sessionmaker(settings)

    engine = _engine_of(sessionmaker)
    assert engine.pool.size() + engine.pool._max_overflow <= settings.persistence.pool_max_size


def test_create_history_sessionmaker_engine_url_equals_database_url_setting():
    settings = load_settings()

    sessionmaker = create_history_sessionmaker(settings)

    engine = _engine_of(sessionmaker)
    assert engine.url.render_as_string(hide_password=False) == settings.persistence.database_url
