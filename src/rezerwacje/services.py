"""Przypadki użycia.

Każda funkcja, która kończy pracę bez błędu, zatwierdza transakcję jawnie
przed zwróceniem wyniku (ADR-003). Zwalnia to blokadę zapisu z `BEGIN
IMMEDIATE` (ADR-001).
"""

from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from rezerwacje import repository
from rezerwacje.models import Room


async def list_rooms(session: AsyncSession) -> Sequence[Room]:
    """Zwraca wszystkie sale posortowane rosnąco po `id` (REQ-02)."""
    rooms = await repository.list_rooms(session)
    await session.commit()
    return rooms
