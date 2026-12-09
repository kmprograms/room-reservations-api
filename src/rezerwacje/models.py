"""Modele SQLAlchemy: `User`, `Room` i `Reservation`.

Tabele, klucze obce, indeksy i ograniczenie `CHECK` opisuje `ARCHITEKTURA.md`.
Daty zapisuje typ `UTCDateTime` (ADR-001, REQ-11).
"""

from datetime import UTC, datetime

from sqlalchemy import CheckConstraint, DateTime, Dialect, ForeignKey, Index, String
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator[datetime]):
    """Data i czas w UTC dla SQLite, które nie przechowuje strefy czasowej.

    Przy zapisie wartość jest przeliczana na UTC i trafia do bazy bez strefy.
    Przy odczycie dostaje `tzinfo=UTC`. Data bez strefy przy zapisie daje
    `ValueError`, bo nie wiadomo, w jakiej strefie ją podano.
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(
        self,
        value: datetime | None,
        dialect: Dialect,
    ) -> datetime | None:
        """Przelicza datę na UTC i usuwa strefę przed zapisem."""
        if value is None:
            return None
        if value.utcoffset() is None:
            raise ValueError("UTCDateTime requires a timezone-aware datetime")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(
        self,
        value: datetime | None,
        dialect: Dialect,
    ) -> datetime | None:
        """Dodaje `tzinfo=UTC` do daty odczytanej z bazy."""
        if value is None:
            return None
        return value.replace(tzinfo=UTC)


class Base(DeclarativeBase):
    """Klasa bazowa modeli."""


class User(Base):
    """Użytkownik. Baza przechowuje wyłącznie skrót SHA-256 tokenu (ADR-002)."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)


class Room(Base):
    """Sala konferencyjna."""

    __tablename__ = "rooms"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String)
    capacity: Mapped[int]


class Reservation(Base):
    """Rezerwacja sali od `start` do `end`, obie daty w UTC.

    Indeks `(room_id, start)` służy sprawdzaniu kolizji (REQ-09), a indeks
    `(user_id, start)` liście rezerwacji użytkownika (REQ-12). `CHECK` jest
    dodatkowym zabezpieczeniem reguły REQ-05 na poziomie bazy.
    """

    __tablename__ = "reservations"
    __table_args__ = (
        CheckConstraint('"end" > "start"', name="ck_reservations_end_after_start"),
        Index("ix_reservations_room_id_start", "room_id", "start"),
        Index("ix_reservations_user_id_start", "user_id", "start"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    start: Mapped[datetime] = mapped_column(UTCDateTime)
    end: Mapped[datetime] = mapped_column(UTCDateTime)
