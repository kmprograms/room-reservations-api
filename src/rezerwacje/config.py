"""Ustawienia aplikacji odczytywane ze zmiennych środowiskowych."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Konfiguracja aplikacji.

    Nazwy zmiennych środowiskowych odpowiadają nazwom pól zapisanym wielkimi
    literami: `DATABASE_URL` i `DB_LOCK_TIMEOUT`.
    """

    database_url: str = "sqlite+aiosqlite:///./rezerwacje.db"
    """Adres bazy danych dla SQLAlchemy w trybie async."""

    db_lock_timeout: float = 5.0
    """Limit oczekiwania na blokadę bazy w sekundach (ADR-001, ADR-003, REQ-18)."""
