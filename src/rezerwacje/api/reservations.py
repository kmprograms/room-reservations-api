"""Endpointy rezerwacji (REQ-03 do REQ-17)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from rezerwacje import services
from rezerwacje.auth import get_current_user
from rezerwacje.clock import Clock, get_clock
from rezerwacje.db import get_session
from rezerwacje.models import User
from rezerwacje.schemas import (
    DEFAULT_LIMIT,
    MAX_ID,
    MAX_LIMIT,
    ReservationCreate,
    ReservationList,
    ReservationOut,
)

router = APIRouter(tags=["reservations"], dependencies=[Depends(get_current_user)])
"""Wszystkie endpointy routera wymagają uwierzytelnienia (REQ-01).

Zależności routera FastAPI rozwiązuje przed treścią i parametrami endpointu,
więc 401 poprzedza walidację danych wejściowych. Wyjątek to treść, która nie
jest poprawnym JSON. FastAPI odrzuca ją z kodem 422 przed zależnościami.
Endpoint, który potrzebuje użytkownika, deklaruje tę samą zależność. FastAPI
wywołuje ją raz na żądanie.
"""


@router.post(
    "/reservations",
    status_code=status.HTTP_201_CREATED,
    summary="Create reservation",
)
async def create_reservation(
    body: ReservationCreate,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> ReservationOut:
    """Rezerwuje salę na podany przedział. Daty w odpowiedzi są w UTC."""
    reservation = await services.create_reservation(
        session,
        clock,
        user_id=user.id,
        room_id=body.room_id,
        start=body.start,
        end=body.end,
    )
    return ReservationOut.model_validate(reservation)


@router.get("/reservations", summary="List my reservations")
async def list_reservations(
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0, le=MAX_ID)] = 0,
) -> ReservationList:
    """Zwraca stronę własnych rezerwacji posortowaną po `start`, potem po `id`.

    Lista obejmuje rezerwacje minione, trwające i przyszłe. `total` to liczba
    wszystkich rezerwacji użytkownika. Nieznane parametry zapytania są
    ignorowane.
    """
    page = await services.list_reservations(
        session,
        user_id=user.id,
        limit=limit,
        offset=offset,
    )
    return ReservationList(
        items=[ReservationOut.model_validate(item) for item in page.items],
        total=page.total,
    )


@router.delete(
    "/reservations/{id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Cancel reservation",
)
async def cancel_reservation(
    id: Annotated[int, Path(ge=1, le=MAX_ID)],
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_session)],
    clock: Annotated[Clock, Depends(get_clock)],
) -> None:
    """Anuluje własną rezerwację, która jeszcze się nie rozpoczęła.

    Brak rezerwacji i cudza rezerwacja dają tę samą odpowiedź 404.
    """
    # Argument nazywa się `id`, bo FastAPI łączy go z `{id}` w ścieżce po nazwie.
    await services.cancel_reservation(
        session,
        clock,
        user_id=user.id,
        reservation_id=id,
    )
