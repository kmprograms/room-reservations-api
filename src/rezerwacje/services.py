"""Przypadki użycia.

Każda funkcja, która kończy pracę bez błędu, zatwierdza transakcję jawnie
przed zwróceniem wyniku (ADR-003). Zwalnia to blokadę zapisu z `BEGIN
IMMEDIATE` (ADR-001).
"""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from rezerwacje import repository
from rezerwacje.clock import Clock
from rezerwacje.domain import (
    ReservationConflict,
    ReservationInPast,
    RoomNotFound,
    has_started,
)
from rezerwacje.models import Reservation, Room


async def list_rooms(session: AsyncSession) -> Sequence[Room]:
    """Zwraca wszystkie sale posortowane rosnąco po `id` (REQ-02)."""
    rooms = await repository.list_rooms(session)
    await session.commit()
    return rooms


async def create_reservation(
    session: AsyncSession,
    clock: Clock,
    *,
    user_id: int,
    room_id: int,
    start: datetime,
    end: datetime,
) -> Reservation:
    """Zapisuje rezerwację sali przypisaną do użytkownika (REQ-03).

    Przedział sprawdził już schemat żądania (REQ-04 do REQ-06, REQ-16, REQ-17).
    Serwis sprawdza kolejno REQ-07, REQ-08 i REQ-09. Sprawdzenie kolizji
    i zapis odbywają się w jednej transakcji z `BEGIN IMMEDIATE`, więc
    równoległe żądania nie zapiszą nachodzących rezerwacji (REQ-10, ADR-001).
    Po błędzie transakcję wycofuje zamknięcie sesji w `get_session`.
    """
    if has_started(start, clock.now()):
        raise ReservationInPast
    if not await repository.room_exists(session, room_id):
        raise RoomNotFound
    if await repository.find_conflict(session, room_id, start, end) is not None:
        raise ReservationConflict
    reservation = await repository.add_reservation(
        session,
        room_id=room_id,
        user_id=user_id,
        start=start,
        end=end,
    )
    await session.commit()
    return reservation
