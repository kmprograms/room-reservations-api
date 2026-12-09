"""Dane startowe: sale oraz użytkownicy z tokenami (ADR-002).

Uruchomienie: `uv run python -m rezerwacje.seed`. Skrypt usuwa wszystkie
tabele i tworzy je od nowa, więc kasuje także rezerwacje. Tokeny wypisuje
jeden raz na konsolę. Baza przechowuje tylko ich skróty SHA-256.
"""

import asyncio
import secrets
from typing import Final

from sqlalchemy.ext.asyncio import AsyncEngine

from rezerwacje.auth import hash_token
from rezerwacje.config import Settings
from rezerwacje.db import create_engine, create_session_factory
from rezerwacje.models import Base, Room, User

ROOMS: Final = (("Sala A", 8), ("Sala B", 12), ("Sala C", 4))
"""Sale tworzone przez `seed`: nazwa i pojemność."""

USER_NAMES: Final = ("ala", "bartek")
"""Nazwy użytkowników tworzonych przez `seed`."""

TOKEN_BYTES: Final = 32
"""Liczba losowych bajtów tokenu dla `secrets.token_urlsafe` (ADR-002)."""


async def seed_database(engine: AsyncEngine) -> dict[str, str]:
    """Tworzy schemat od nowa, dodaje sale i użytkowników, zwraca ich tokeny.

    Usunięcie tabel, utworzenie schematu i zapis danych odbywają się w jednej
    transakcji. Błąd w trakcie zostawia bazę w poprzednim stanie.
    """
    tokens = {name: secrets.token_urlsafe(TOKEN_BYTES) for name in USER_NAMES}
    async with create_session_factory(engine)() as session:
        connection = await session.connection()
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
        session.add_all(
            [Room(name=name, capacity=capacity) for name, capacity in ROOMS]
        )
        session.add_all(
            [
                User(name=name, token_hash=hash_token(token))
                for name, token in tokens.items()
            ]
        )
        await session.commit()
    return tokens


async def run_seed(settings: Settings) -> None:
    """Zapisuje dane startowe w bazie z `settings` i wypisuje tokeny na konsolę."""
    engine = create_engine(settings)
    try:
        tokens = await seed_database(engine)
    finally:
        await engine.dispose()

    # Tekst w ASCII, bo przekierowane wyjście na Windows używa kodowania
    # systemowego, a nie UTF-8.
    print("User tokens (the database stores only their SHA-256 hashes):")
    for name, token in tokens.items():
        print(f"{name}: {token}")


if __name__ == "__main__":
    asyncio.run(run_seed(Settings()))
