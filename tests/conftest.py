from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine

from rezerwacje.config import Settings
from rezerwacje.db import create_engine, create_schema


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Ustawienia z bazą w pliku tymczasowym.

    ADR-001 wymaga pliku, a nie `:memory:`, bo każde połączenie do `:memory:`
    widzi osobną bazę. Limit blokady jest podany jawnie, żeby zmienna
    `DB_LOCK_TIMEOUT` ze środowiska nie zmieniała wyników testów.
    """
    return Settings(
        database_url=f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}",
        db_lock_timeout=5.0,
    )


@pytest.fixture
async def engine(settings: Settings) -> AsyncIterator[AsyncEngine]:
    """Silnik z utworzonym schematem. Po teście zamyka połączenia (`dispose`)."""
    db_engine = create_engine(settings)
    await create_schema(db_engine)
    yield db_engine
    await db_engine.dispose()
