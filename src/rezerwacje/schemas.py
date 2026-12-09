"""Modele Pydantic żądań i odpowiedzi."""

from pydantic import BaseModel, ConfigDict


class RoomOut(BaseModel):
    """Sala w odpowiedzi API (REQ-02)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    capacity: int
