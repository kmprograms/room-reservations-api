"""Aplikacja FastAPI: fabryka `create_app`, routery i handlery wyjątków.

Uruchomienie: `uv run uvicorn rezerwacje.main:app --reload`.
"""

from collections.abc import AsyncGenerator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from typing import Final

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError

from rezerwacje.api import reservations, rooms
from rezerwacje.config import Settings
from rezerwacje.db import create_engine, create_schema, create_session_factory
from rezerwacje.domain import (
    ReservationAlreadyStarted,
    ReservationConflict,
    ReservationInPast,
    ReservationNotFound,
    RoomNotFound,
)

DATABASE_LOCKED: Final = "database is locked"
"""Komunikat SQLite po przekroczeniu limitu oczekiwania na blokadę (REQ-18)."""

DOMAIN_ERRORS: Final[Mapping[type[Exception], tuple[int, str]]] = {
    RoomNotFound: (status.HTTP_404_NOT_FOUND, "Room not found"),
    ReservationNotFound: (status.HTTP_404_NOT_FOUND, "Reservation not found"),
    ReservationConflict: (
        status.HTTP_409_CONFLICT,
        "Room is already reserved for this time",
    ),
    ReservationAlreadyStarted: (
        status.HTTP_409_CONFLICT,
        "Reservation has already started",
    ),
}
"""Wyjątki domenowe z odpowiedzią `{"detail": "tekst"}`: kod HTTP i tekst.

Tabela komunikatów pochodzi z `PRD.md`, sekcja "Komunikaty błędów".
"""

type ExceptionHandler = Callable[[Request, Exception], Awaitable[JSONResponse]]


def detail_handler(status_code: int, detail: str) -> ExceptionHandler:
    """Tworzy handler, który zwraca `status_code` i `{"detail": detail}`."""

    async def handle(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=status_code, content={"detail": detail})

    return handle


async def handle_reservation_in_past(
    request: Request,
    exc: ReservationInPast,
) -> JSONResponse:
    """Zamienia REQ-07 na 422 w formacie listy jak błąd walidacji (ADR-003)."""
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={
            "detail": [
                {
                    "type": "start_in_past",
                    "loc": ["body", "start"],
                    "msg": "Start must be in the future",
                }
            ]
        },
    )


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
    app.include_router(reservations.router)
    app.exception_handler(OperationalError)(handle_operational_error)
    app.exception_handler(ReservationInPast)(handle_reservation_in_past)
    for exc_class, (status_code, detail) in DOMAIN_ERRORS.items():
        app.exception_handler(exc_class)(detail_handler(status_code, detail))
    return app


app = create_app()
