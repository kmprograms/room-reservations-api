"""Silnik bazy, fabryka sesji, schemat i sesja na żądanie (ADR-001, ADR-003).

Moduł nie ma globalnego silnika. Aplikacja tworzy silnik i fabrykę sesji
w `create_app` i przechowuje je w `app.state`. Testy tworzą własny silnik
z bazą w pliku w `tmp_path`.
"""

from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy import Connection, event
from sqlalchemy.dialects.sqlite.aiosqlite import AsyncAdapt_aiosqlite_connection
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import ConnectionPoolEntry

from rezerwacje.config import Settings
from rezerwacje.models import Base


def create_engine(settings: Settings) -> AsyncEngine:
    """Tworzy silnik SQLite, w którym każda transakcja zaczyna się od `BEGIN IMMEDIATE`.

    `timeout` to limit oczekiwania na blokadę bazy w sekundach. Po jego
    przekroczeniu sterownik zgłasza `OperationalError` z komunikatem
    "database is locked" (REQ-18, ADR-003).
    """
    engine = create_async_engine(
        settings.database_url,
        connect_args={"timeout": settings.db_lock_timeout},
    )
    event.listen(engine.sync_engine, "connect", _on_connect)
    event.listen(engine.sync_engine, "begin", _on_begin)
    return engine


def _on_connect(
    dbapi_connection: AsyncAdapt_aiosqlite_connection,
    connection_record: ConnectionPoolEntry,
) -> None:
    """Przejmuje sterowanie transakcjami i włącza klucze obce.

    `isolation_level = None` wyłącza `BEGIN` wysyłany przez sterownik.
    Transakcję otwiera wtedy wyłącznie `_on_begin`. `PRAGMA foreign_keys`
    nie działa wewnątrz transakcji, więc jest ustawiane od razu po połączeniu.
    """
    dbapi_connection.isolation_level = None
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


def _on_begin(connection: Connection) -> None:
    """Otwiera transakcję z blokadą zapisu (ADR-001).

    Druga transakcja czeka na zakończenie pierwszej, także gdy tylko czyta.
    Sprawdzenie kolizji i zapis rezerwacji nie mogą się więc przeplatać
    z innym żądaniem (REQ-10).
    """
    connection.exec_driver_sql("BEGIN IMMEDIATE")


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Tworzy fabrykę sesji.

    `expire_on_commit=False` pozwala czytać atrybuty obiektów po `commit`
    bez ponownego zapytania, które w trybie async wymagałoby `await`.
    """
    return async_sessionmaker(engine, expire_on_commit=False)


async def create_schema(engine: AsyncEngine) -> None:
    """Tworzy brakujące tabele i indeksy. Istniejące dane zostają bez zmian."""
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """Zależność FastAPI: jedna `AsyncSession` na żądanie (ADR-003).

    FastAPI zapamiętuje wynik zależności w obrębie żądania, więc
    `get_current_user` i endpoint dostają tę samą sesję i pracują w jednej
    transakcji `BEGIN IMMEDIATE` (ADR-001). Zatwierdza ją serwis przez jawne
    `commit()`. Wyjście z `async with` tylko zamyka sesję, co wycofuje
    niezatwierdzone zmiany i zwalnia blokadę zapisu.
    """
    session_factory: async_sessionmaker[AsyncSession] = (
        request.app.state.session_factory
    )
    async with session_factory() as session:
        yield session
