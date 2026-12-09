import asyncio
import hashlib
import re
import time
from datetime import UTC, datetime, timedelta, timezone
from typing import Literal

import pytest
from sqlalchemy import Connection, func, inspect, select, text
from sqlalchemy.exc import IntegrityError, OperationalError, StatementError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from rezerwacje.config import Settings
from rezerwacje.db import create_engine, create_session_factory
from rezerwacje.models import Reservation, Room, User
from rezerwacje.seed import run_seed

CET = timezone(timedelta(hours=1))

LOCK_TIMEOUT = 0.2
"""Skrócony limit oczekiwania na blokadę w sekundach (REQ-18)."""

BLOCKED_CHECK_DELAY = 0.3
"""Czas, po którym zablokowana sesja nadal musi czekać."""


def at(hour: int, minute: int = 0) -> datetime:
    """Zwraca godzinę dnia 2027-01-15 w UTC."""
    return datetime(2027, 1, 15, hour, minute, tzinfo=UTC)


async def add_room_and_user(session: AsyncSession) -> tuple[int, int]:
    """Dodaje salę i użytkownika. Zwraca ich `id`."""
    room = Room(name="Sala A", capacity=8)
    user = User(name="ala", token_hash=hashlib.sha256(b"TOKEN_ALI").hexdigest())
    session.add_all([room, user])
    await session.flush()
    return room.id, user.id


def reservation_index_columns(connection: Connection) -> set[tuple[str | None, ...]]:
    """Zwraca kolumny wszystkich indeksów tabeli `reservations`."""
    indexes = inspect(connection).get_indexes("reservations")
    return {tuple(index["column_names"]) for index in indexes}


async def test_req11_datetime_is_stored_in_utc_and_read_as_aware(
    engine: AsyncEngine,
) -> None:
    session_factory = create_session_factory(engine)
    async with session_factory() as session:
        room_id, user_id = await add_room_and_user(session)
        reservation = Reservation(
            room_id=room_id,
            user_id=user_id,
            start=datetime(2027, 1, 15, 10, 0, tzinfo=CET),
            end=datetime(2027, 1, 15, 11, 30, tzinfo=CET),
        )
        session.add(reservation)
        await session.commit()
        reservation_id = reservation.id

    async with engine.connect() as connection:
        result = await connection.execute(text('SELECT start, "end" FROM reservations'))
        raw_start, raw_end = result.one()

    # Porównanie z datą bez strefy wykrywa też przesunięcie zapisane w tekście.
    assert datetime.fromisoformat(raw_start) == datetime(2027, 1, 15, 9, 0)
    assert datetime.fromisoformat(raw_end) == datetime(2027, 1, 15, 10, 30)

    async with session_factory() as session:
        stored = await session.get_one(Reservation, reservation_id)

    assert stored.start == at(9)
    assert stored.start.tzinfo is UTC
    assert stored.end == at(10, 30)
    assert stored.end.tzinfo is UTC


async def test_req11_naive_datetime_is_rejected_on_write(engine: AsyncEngine) -> None:
    async with create_session_factory(engine)() as session:
        room_id, user_id = await add_room_and_user(session)
        session.add(
            Reservation(
                room_id=room_id,
                user_id=user_id,
                start=datetime(2027, 1, 15, 9, 0),
                end=at(10),
            )
        )

        with pytest.raises(StatementError, match="timezone-aware"):
            await session.flush()


async def test_req10_transaction_takes_write_lock_at_begin(engine: AsyncEngine) -> None:
    session_factory = create_session_factory(engine)
    async with session_factory() as first, session_factory() as second:
        # Pierwsza sesja tylko czyta, a mimo to trzyma blokadę zapisu.
        await first.execute(select(Room))

        second_read = asyncio.create_task(
            second.scalar(select(func.count()).select_from(Room))
        )
        await asyncio.sleep(BLOCKED_CHECK_DELAY)
        assert not second_read.done()

        first.add(Room(name="Sala A", capacity=8))
        await first.commit()

        # Druga sesja rusza po zatwierdzeniu i widzi zapis pierwszej.
        assert await asyncio.wait_for(second_read, timeout=2) == 1


async def test_req18_lock_wait_over_timeout_raises_operational_error(
    settings: Settings,
    engine: AsyncEngine,
) -> None:
    impatient_engine = create_engine(
        Settings(database_url=settings.database_url, db_lock_timeout=LOCK_TIMEOUT)
    )
    try:
        async with (
            create_session_factory(engine)() as holder,
            create_session_factory(impatient_engine)() as waiter,
        ):
            await holder.execute(select(Room))

            started = time.perf_counter()
            with pytest.raises(OperationalError, match="database is locked"):
                await waiter.execute(select(Room))
            waited = time.perf_counter() - started

            # Domyślny limit to 5 s. Krótszy czas oczekiwania potwierdza,
            # że silnik używa limitu z `Settings`.
            assert LOCK_TIMEOUT / 2 <= waited < 2.0
    finally:
        await impatient_engine.dispose()


@pytest.mark.parametrize("missing", ["room_id", "user_id"])
async def test_foreign_keys_are_enforced(
    engine: AsyncEngine,
    missing: Literal["room_id", "user_id"],
) -> None:
    async with create_session_factory(engine)() as session:
        room_id, user_id = await add_room_and_user(session)
        keys = {"room_id": room_id, "user_id": user_id, missing: 999}
        session.add(Reservation(**keys, start=at(9), end=at(10)))

        with pytest.raises(IntegrityError, match="FOREIGN KEY constraint failed"):
            await session.flush()


@pytest.mark.parametrize(
    "end",
    [
        pytest.param(at(9), id="end-equal-to-start"),
        pytest.param(at(8), id="end-before-start"),
    ],
)
async def test_check_end_after_start_is_enforced(
    engine: AsyncEngine,
    end: datetime,
) -> None:
    async with create_session_factory(engine)() as session:
        room_id, user_id = await add_room_and_user(session)
        session.add(Reservation(room_id=room_id, user_id=user_id, start=at(9), end=end))

        with pytest.raises(IntegrityError, match="CHECK constraint failed"):
            await session.flush()


async def test_reservation_indexes_exist(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        index_columns = await connection.run_sync(reservation_index_columns)

    assert index_columns == {("room_id", "start"), ("user_id", "start")}


async def test_seed_creates_rooms_and_users_with_hashed_tokens(
    settings: Settings,
    engine: AsyncEngine,
    capsys: pytest.CaptureFixture[str],
) -> None:
    session_factory = create_session_factory(engine)
    async with session_factory() as session:
        session.add(Room(name="Stara sala", capacity=1))
        await session.commit()

    await run_seed(settings)

    output = capsys.readouterr().out
    tokens = dict(re.findall(r"^(ala|bartek): (\S+)$", output, re.MULTILINE))
    assert tokens.keys() == {"ala", "bartek"}
    assert tokens["ala"] != tokens["bartek"]
    # `secrets.token_urlsafe(32)` daje co najmniej 43 znaki.
    assert all(len(token) >= 43 for token in tokens.values())

    async with session_factory() as session:
        rooms = (await session.scalars(select(Room).order_by(Room.id))).all()
        users = (await session.scalars(select(User).order_by(User.id))).all()

    # `seed` usunął "Stara sala" i utworzył sale od id 1.
    assert [(room.id, room.name, room.capacity) for room in rooms] == [
        (1, "Sala A", 8),
        (2, "Sala B", 12),
        (3, "Sala C", 4),
    ]
    assert [user.name for user in users] == ["ala", "bartek"]
    assert {user.name: user.token_hash for user in users} == {
        name: hashlib.sha256(token.encode()).hexdigest()
        for name, token in tokens.items()
    }
