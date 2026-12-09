"""Aplikacja FastAPI: fabryka `create_app`, routery i handlery wyjątków.

Uruchomienie: `uv run uvicorn rezerwacje.main:app --reload`.
"""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Final

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from rezerwacje.api import rooms
from rezerwacje.config import Settings
from rezerwacje.db import create_engine, create_schema, create_session_factory

DATABASE_LOCKED: Final = "database is locked"
"""Komunikat SQLite po przekroczeniu limitu oczekiwania na blokadę (REQ-18)."""


async def handle_operational_error(
    request: Request,
    exc: OperationalError,
) -> JSONResponse:
    """Zamienia przekroczenie limitu blokady bazy na 503 (REQ-18, ADR-003).

    Inne błędy `OperationalError` są zgłaszane dalej i dają 500.
    """
    if DATABASE_LOCKED not in str(exc.orig):
        raise exc
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": "Database is busy, retry later"},
        headers={"Retry-After": "1"},
    )


def create_app(settings: Settings | None = None) -> FastAPI:
    """Tworzy aplikację z własnym silnikiem i fabryką sesji w `app.state`.

    Lifespan tworzy brakujące tabele przy starcie i zamyka silnik przy
    zatrzymaniu. `ASGITransport` w testach nie uruchamia lifespan, więc
    schemat i `dispose` obsługują tam fixture.
    """
    if settings is None:
        settings = Settings()
    engine = create_engine(settings)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        await create_schema(engine)
        try:
            yield
        finally:
            await engine.dispose()

    app = FastAPI(title="API rezerwacji sal", lifespan=lifespan)
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)
    app.include_router(rooms.router)
    app.exception_handler(OperationalError)(handle_operational_error)
    return app


app = create_app()
