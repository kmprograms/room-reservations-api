from pathlib import Path

import httpx
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rezerwacje.config import Settings
from rezerwacje.main import create_app
from rezerwacje.models import Room

LOCK_TIMEOUT = 0.2
"""Skrócony limit oczekiwania na blokadę w sekundach (REQ-18)."""

AUTH_ALI = {"Authorization": "Bearer TOKEN_ALI"}


async def test_req02_rooms_are_sorted_by_id(
    ala: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        # Kolejność dodania różni się od kolejności `id`.
        session.add(Room(id=10, name="Sala D", capacity=6))
        session.add(Room(id=3, name="Sala C", capacity=4))
        await session.commit()

    response = await ala.get("/rooms")

    assert response.status_code == 200
    assert response.json() == [
        {"id": 1, "name": "Sala A", "capacity": 8},
        {"id": 2, "name": "Sala B", "capacity": 12},
        {"id": 3, "name": "Sala C", "capacity": 4},
        {"id": 10, "name": "Sala D", "capacity": 6},
    ]


async def test_req02_no_rooms_returns_empty_list(
    ala: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        await session.execute(delete(Room))
        await session.commit()

    response = await ala.get("/rooms")

    assert response.status_code == 200
    assert response.json() == []


async def test_req18_locked_database_returns_503_with_retry_after(
    settings: Settings,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    impatient_app = create_app(
        Settings(database_url=settings.database_url, db_lock_timeout=LOCK_TIMEOUT)
    )
    transport = httpx.ASGITransport(app=impatient_app)
    try:
        async with (
            session_factory() as holder,
            httpx.AsyncClient(
                transport=transport,
                base_url="http://test",
                headers=AUTH_ALI,
            ) as impatient,
        ):
            # Osobne połączenie trzyma blokadę zapisu z `BEGIN IMMEDIATE`.
            await holder.execute(select(Room))

            response = await impatient.get("/rooms")
    finally:
        await impatient_app.state.engine.dispose()

    assert response.status_code == 503
    assert response.headers["Retry-After"] == "1"
    assert response.json() == {"detail": "Database is busy, retry later"}


async def test_req18_other_operational_error_returns_500(tmp_path: Path) -> None:
    # Baza bez schematu daje `OperationalError` "no such table: users".
    broken_app = create_app(
        Settings(
            database_url=f"sqlite+aiosqlite:///{(tmp_path / 'empty.db').as_posix()}"
        )
    )
    transport = httpx.ASGITransport(app=broken_app, raise_app_exceptions=False)
    try:
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
            headers=AUTH_ALI,
        ) as client:
            response = await client.get("/rooms")
    finally:
        await broken_app.state.engine.dispose()

    assert response.status_code == 500
    assert "Retry-After" not in response.headers
