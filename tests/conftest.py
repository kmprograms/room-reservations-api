from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Final

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from rezerwacje.auth import hash_token
from rezerwacje.clock import Clock, get_clock
from rezerwacje.config import Settings
from rezerwacje.db import create_engine, create_schema
from rezerwacje.main import create_app
from rezerwacje.models import Room, User

NOW: Final = datetime(2027, 1, 15, 8, 0, tzinfo=UTC)
"""Bieżący czas w scenariuszach z `WYMAGANIA.md`."""

TOKEN_ALI: Final = "TOKEN_ALI"
TOKEN_BARTKA: Final = "TOKEN_BARTKA"
ALA_ID: Final = 1
BARTEK_ID: Final = 2


class FakeClock:
    """Zegar o czasie ustawianym przez test."""

    def __init__(self, now: datetime) -> None:
        self.current = now

    def now(self) -> datetime:
        return self.current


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


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock(NOW)


@pytest.fixture
async def app(settings: Settings, clock: FakeClock) -> AsyncIterator[FastAPI]:
    """Aplikacja z bazą w `tmp_path`, danymi startowymi i `FakeClock`.

    Dane: "Sala A" (id 1), "Sala B" (id 2), użytkownicy "ala" (id 1)
    i "bartek" (id 2).
    `ASGITransport` nie uruchamia lifespan, więc schemat i `dispose` są tutaj.
    """
    application = create_app(settings)
    db_engine: AsyncEngine = application.state.engine
    await create_schema(db_engine)
    session_factory: async_sessionmaker[AsyncSession] = (
        application.state.session_factory
    )
    async with session_factory() as session:
        session.add_all(
            [
                Room(id=1, name="Sala A", capacity=8),
                Room(id=2, name="Sala B", capacity=12),
                User(id=ALA_ID, name="ala", token_hash=hash_token(TOKEN_ALI)),
                User(
                    id=BARTEK_ID,
                    name="bartek",
                    token_hash=hash_token(TOKEN_BARTKA),
                ),
            ]
        )
        await session.commit()

    async def fake_clock() -> Clock:
        return clock

    application.dependency_overrides[get_clock] = fake_clock
    try:
        yield application
    finally:
        await db_engine.dispose()


@pytest.fixture
def session_factory(app: FastAPI) -> async_sessionmaker[AsyncSession]:
    """Fabryka sesji aplikacji do przygotowania i sprawdzania stanu bazy."""
    return app.state.session_factory


def make_client(app: FastAPI, token: str | None = None) -> httpx.AsyncClient:
    """Tworzy klienta aplikacji, z tokenem Bearer albo bez nagłówka `Authorization`."""
    headers = {"Authorization": f"Bearer {token}"} if token is not None else {}
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://test",
        headers=headers,
    )


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """Klient bez nagłówka `Authorization`."""
    async with make_client(app) as c:
        yield c


@pytest.fixture
async def ala(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """Klient uwierzytelniony tokenem użytkownika "ala"."""
    async with make_client(app, TOKEN_ALI) as c:
        yield c


@pytest.fixture
async def bartek(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """Klient uwierzytelniony tokenem użytkownika "bartek"."""
    async with make_client(app, TOKEN_BARTKA) as c:
        yield c
