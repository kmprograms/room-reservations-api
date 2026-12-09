import pytest

from rezerwacje.config import Settings


def test_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DB_LOCK_TIMEOUT", raising=False)

    settings = Settings()

    assert settings.database_url == "sqlite+aiosqlite:///./rezerwacje.db"
    assert settings.db_lock_timeout == 5.0


def test_settings_read_values_from_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///./inna.db")
    monkeypatch.setenv("DB_LOCK_TIMEOUT", "0.5")

    settings = Settings()

    assert settings.database_url == "sqlite+aiosqlite:///./inna.db"
    assert settings.db_lock_timeout == 0.5
