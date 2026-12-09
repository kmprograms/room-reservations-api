"""Zapytania do bazy danych.

Funkcje nie zatwierdzają transakcji. Robi to serwis (ADR-003).
"""

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from rezerwacje.models import Reservation, Room, User


async def get_user_by_token_hash(session: AsyncSession, token_hash: str) -> User | None:
    """Zwraca użytkownika o podanym skrócie tokenu albo `None` (ADR-002)."""
    return await session.scalar(select(User).where(User.token_hash == token_hash))


async def list_rooms(session: AsyncSession) -> Sequence[Room]:
    """Zwraca wszystkie sale posortowane rosnąco po `id` (REQ-02)."""
    result = await session.scalars(select(Room).order_by(Room.id))
    return result.all()


async def room_exists(session: AsyncSession, room_id: int) -> bool:
    """Sprawdza, czy istnieje sala o podanym `id` (REQ-08)."""
    return await session.get(Room, room_id) is not None


async def find_conflict(
    session: AsyncSession,
    room_id: int,
    start: datetime,
    end: datetime,
) -> Reservation | None:
    """Zwraca rezerwację sali nachodzącą na przedział albo `None` (REQ-09).

    Warunek jest ten sam co w `domain.overlaps`: `istniejąca.start < end` oraz
    `start < istniejąca.end`. Rezerwacje stykające się nie nachodzą na siebie.
    Zapytanie korzysta z indeksu `(room_id, start)`. Wywołane w tej samej
    transakcji co `add_reservation` chroni przed wyścigiem (REQ-10, ADR-001).
    """
    return await session.scalar(
        select(Reservation)
        .where(
            Reservation.room_id == room_id,
            Reservation.start < end,
            Reservation.end > start,
        )
        .limit(1)
    )


async def add_reservation(
    session: AsyncSession,
    *,
    room_id: int,
    user_id: int,
    start: datetime,
    end: datetime,
) -> Reservation:
    """Dodaje rezerwację i wysyła ją do bazy (`flush`), żeby nadać jej `id`."""
    reservation = Reservation(room_id=room_id, user_id=user_id, start=start, end=end)
    session.add(reservation)
    await session.flush()
    return reservation


async def list_user_reservations(
    session: AsyncSession,
    user_id: int,
    *,
    limit: int,
    offset: int,
) -> Sequence[Reservation]:
    """Zwraca stronę rezerwacji użytkownika (REQ-12).

    Sortowanie: `start` rosnąco, a przy równym `start` `id` rosnąco. Zapytanie
    korzysta z indeksu `(user_id, start)`.
    """
    result = await session.scalars(
        select(Reservation)
        .where(Reservation.user_id == user_id)
        .order_by(Reservation.start, Reservation.id)
        .limit(limit)
        .offset(offset)
    )
    return result.all()


async def count_user_reservations(session: AsyncSession, user_id: int) -> int:
    """Zwraca liczbę wszystkich rezerwacji użytkownika (REQ-12)."""
    result = await session.execute(
        select(func.count())
        .select_from(Reservation)
        .where(Reservation.user_id == user_id)
    )
    return result.scalar_one()


async def get_reservation(
    session: AsyncSession,
    reservation_id: int,
) -> Reservation | None:
    """Zwraca rezerwację o podanym `id` albo `None`, bez względu na właściciela."""
    return await session.get(Reservation, reservation_id)


async def delete_reservation(session: AsyncSession, reservation: Reservation) -> None:
    """Oznacza rezerwację do usunięcia. Usuwa ją z bazy `commit` w serwisie."""
    await session.delete(reservation)
