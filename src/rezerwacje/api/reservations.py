"""Endpointy rezerwacji (REQ-03 do REQ-11, REQ-16, REQ-17)."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from rezerwacje import services
from rezerwacje.auth import get_current_user
from rezerwacje.clock import Clock, get_clock
from rezerwacje.db import get_session
from rezerwacje.models import User
from rezerwacje.schemas import ReservationCreate, ReservationOut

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
