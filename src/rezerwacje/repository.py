"""Zapytania do bazy danych.

Funkcje nie zatwierdzają transakcji. Robi to serwis (ADR-003).
"""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from rezerwacje.models import Room, User


async def get_user_by_token_hash(session: AsyncSession, token_hash: str) -> User | None:
    """Zwraca użytkownika o podanym skrócie tokenu albo `None` (ADR-002)."""
    return await session.scalar(select(User).where(User.token_hash == token_hash))


async def list_rooms(session: AsyncSession) -> Sequence[Room]:
    """Zwraca wszystkie sale posortowane rosnąco po `id` (REQ-02)."""
    result = await session.scalars(select(Room).order_by(Room.id))
    return result.all()
