import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from app import config
from app import models  # noqa: F401
from app.db import Base, get_engine
from app.migration_support import compare_type


def test_jwt_secret_is_required(monkeypatch):
    config.get_settings.cache_clear()
    monkeypatch.delenv("JWT_SECRET", raising=False)
    with pytest.raises(RuntimeError):
        config.get_settings()
    monkeypatch.setenv("JWT_SECRET", "curta")
    config.get_settings.cache_clear()
    with pytest.raises(RuntimeError):
        config.get_settings()
    config.get_settings.cache_clear()


def test_cookie_secure_default_in_production(monkeypatch):
    config.get_settings.cache_clear()
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("COOKIE_SECURE", raising=False)
    assert config.get_settings().cookie_secure is True
    config.get_settings.cache_clear()


def test_normalize_db_url():
    assert config.normalize_db_url("postgres://u:p@h/db") == "postgresql+psycopg://u:p@h/db"
    assert config.normalize_db_url("postgresql://u:p@h/db") == "postgresql+psycopg://u:p@h/db"


def test_migrations_match_models():
    """A revisão Alembic versionada cria exatamente o esquema dos modelos."""
    with get_engine().connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": compare_type})
        diff = compare_metadata(ctx, Base.metadata)
    assert diff == []
