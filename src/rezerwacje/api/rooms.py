"""Endpoint listy sal (REQ-02)."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from rezerwacje import services
from rezerwacje.auth import get_current_user
from rezerwacje.db import get_session
from rezerwacje.schemas import RoomOut

router = APIRouter(tags=["rooms"], dependencies=[Depends(get_current_user)])
"""Wszystkie endpointy routera wymagają uwierzytelnienia (REQ-01).

Zależności routera FastAPI rozwiązuje przed parametrami endpointu, więc 401
poprzedza walidację danych wejściowych.
"""


@router.get("/rooms", summary="List rooms")
async def list_rooms(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[RoomOut]:
    """Zwraca wszystkie sale posortowane rosnąco po `id`, bez stronicowania."""
    rooms = await services.list_rooms(session)
    return [RoomOut.model_validate(room) for room in rooms]
