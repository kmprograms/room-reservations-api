import asyncio
from datetime import UTC, datetime
from typing import Final

import httpx
import pytest
from conftest import ALA_ID, BARTEK_ID, FakeClock
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from rezerwacje.models import Reservation

MAX_ID: Final = 2**63 - 1

type ErrorItem = tuple[str, list[str | int]]
"""Pole `type` i `loc` jednego błędu 422."""


def at(hour: int, minute: int = 0) -> str:
    """Zwraca godzinę dnia 2027-01-15 w UTC jako tekst ISO 8601."""
    return f"2027-01-15T{hour:02d}:{minute:02d}:00Z"


def utc(hour: int, minute: int = 0) -> datetime:
    """Zwraca godzinę dnia 2027-01-15 w UTC."""
    return datetime(2027, 1, 15, hour, minute, tzinfo=UTC)


VALID: Final[dict[str, object]] = {"room_id": 2, "start": at(10), "end": at(11)}
"""Poprawna treść żądania. Sala 2 nie ma rezerwacji."""


async def post(client: httpx.AsyncClient, payload: object) -> httpx.Response:
    return await client.post("/reservations", json=payload)


async def reserve(
    client: httpx.AsyncClient,
    start: str,
    end: str,
    room_id: int = 1,
) -> httpx.Response:
    return await post(client, {"room_id": room_id, "start": start, "end": end})


def errors(response: httpx.Response) -> list[ErrorItem]:
    """Zwraca `type` i `loc` błędów z odpowiedzi 422."""
    assert response.status_code == 422
    return [(error["type"], error["loc"]) for error in response.json()["detail"]]


async def stored(
    session_factory: async_sessionmaker[AsyncSession],
) -> list[tuple[int, int, datetime, datetime]]:
    """Zwraca rezerwacje z bazy jako `(room_id, user_id, start, end)`."""
    async with session_factory() as session:
        result = await session.scalars(select(Reservation).order_by(Reservation.id))
        return [(r.room_id, r.user_id, r.start, r.end) for r in result]


EXISTING: Final = (1, ALA_ID, utc(9), utc(10))
"""Rezerwacja z założeń scenariuszy w `WYMAGANIA.md`."""


@pytest.fixture(autouse=True)
async def ala_reservation(session_factory: async_sessionmaker[AsyncSession]) -> int:
    """Założenia z `WYMAGANIA.md`: "ala" ma rezerwację sali 1 od 09:00 do 10:00."""
    room_id, user_id, start, end = EXISTING
    async with session_factory() as session:
        reservation = Reservation(
            room_id=room_id,
            user_id=user_id,
            start=start,
            end=end,
        )
        session.add(reservation)
        await session.commit()
        return reservation.id


# REQ-01: kolejność sprawdzeń


@pytest.mark.parametrize(
    "headers",
    [
        pytest.param({}, id="no-header"),
        pytest.param({"Authorization": "Bearer NIEZNANY"}, id="unknown-token"),
        pytest.param({"Authorization": "Basic TOKEN_ALI"}, id="other-scheme"),
    ],
)
@pytest.mark.parametrize(
    "payload",
    [
        pytest.param(VALID, id="valid-body"),
        pytest.param({}, id="empty-object"),
        pytest.param(
            {"room_id": "x", "start": 1, "end": None, "user_id": 1},
            id="invalid-fields",
        ),
        pytest.param([], id="not-an-object"),
    ],
)
async def test_req01_auth_is_checked_before_body_validation(
    client: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    headers: dict[str, str],
    payload: object,
) -> None:
    response = await client.post("/reservations", json=payload, headers=headers)

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json() == {"detail": "Not authenticated"}
    assert await stored(session_factory) == [EXISTING]


async def test_req01_malformed_json_returns_422_before_auth(
    client: httpx.AsyncClient,
) -> None:
    response = await client.post(
        "/reservations",
        content=b'{"room_id": 1,',
        headers={"Content-Type": "application/json"},
    )

    assert [error_type for error_type, _ in errors(response)] == ["json_invalid"]


# REQ-03: utworzenie rezerwacji


async def test_req03_valid_reservation_is_created(
    ala: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    response = await reserve(ala, at(10), at(11))

    assert response.status_code == 201
    body = response.json()
    assert body == {
        "id": body["id"],
        "room_id": 1,
        "start": "2027-01-15T10:00:00Z",
        "end": "2027-01-15T11:00:00Z",
    }
    assert isinstance(body["id"], int)
    # ADR-003: serwis zatwierdził transakcję, więc wiersz jest w bazie.
    assert await stored(session_factory) == [
        EXISTING,
        (1, ALA_ID, utc(10), utc(11)),
    ]


async def test_req03_same_user_can_overlap_in_other_room(
    ala: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    response = await reserve(ala, at(9, 30), at(10, 30), room_id=2)

    assert response.status_code == 201
    assert await stored(session_factory) == [
        EXISTING,
        (2, ALA_ID, utc(9, 30), utc(10, 30)),
    ]


# REQ-04: format daty


@pytest.mark.parametrize("field", ["start", "end"])
async def test_req04_datetime_without_timezone_is_rejected(
    bartek: httpx.AsyncClient,
    field: str,
) -> None:
    naive = {"start": "2027-01-15T10:00:00", "end": "2027-01-15T11:00:00"}[field]

    response = await post(bartek, VALID | {field: naive})

    assert errors(response) == [("timezone_aware", ["body", field])]


@pytest.mark.parametrize("field", ["start", "end"])
@pytest.mark.parametrize(
    "value",
    [
        pytest.param(1800000000, id="unix-timestamp"),
        pytest.param(1800000000.5, id="float"),
        pytest.param(True, id="bool"),
        pytest.param(None, id="null"),
        pytest.param(["2027-01-15T10:00:00Z"], id="list"),
    ],
)
async def test_req04_number_instead_of_datetime_is_rejected(
    bartek: httpx.AsyncClient,
    field: str,
    value: object,
) -> None:
    response = await post(bartek, VALID | {field: value})

    assert errors(response) == [("datetime_type", ["body", field])]


@pytest.mark.parametrize("field", ["start", "end"])
@pytest.mark.parametrize(
    "value",
    [
        pytest.param("", id="empty"),
        pytest.param("jutro o 10", id="words"),
        pytest.param("1800000000", id="unix-timestamp-as-text"),
        pytest.param("2027-01-15", id="date-only"),
        pytest.param("2027-01-15 10:00:00Z", id="space-separator"),
        pytest.param("2027-01-15t10:00:00z", id="lowercase-t-z"),
        pytest.param("2027-01-15T10:00:00+0100", id="offset-without-colon"),
        pytest.param("2027-01-15T10:00:00+01", id="offset-hours-only"),
        pytest.param("20270115T100000Z", id="basic-format"),
        pytest.param("2027-01-15T10Z", id="hour-only"),
        pytest.param("2027-01-15T10:00:00Z ", id="trailing-space"),
        pytest.param("15.01.2027 10:00 +01:00", id="polish-format"),
    ],
)
async def test_req04_invalid_datetime_text_is_rejected(
    bartek: httpx.AsyncClient,
    field: str,
    value: str,
) -> None:
    response = await post(bartek, VALID | {field: value})

    assert errors(response) == [("datetime_parsing", ["body", field])]


@pytest.mark.parametrize("field", ["start", "end"])
@pytest.mark.parametrize(
    "value",
    [
        pytest.param("2027-13-15T10:00:00Z", id="month-13"),
        pytest.param("2027-02-30T10:00:00Z", id="february-30"),
        pytest.param("2027-01-15T24:00:00Z", id="hour-24"),
        pytest.param("2027-01-15T10:60:00Z", id="minute-60"),
        pytest.param("2027-01-15T10:00:00+24:00", id="offset-24h"),
    ],
)
async def test_req04_impossible_datetime_is_rejected(
    bartek: httpx.AsyncClient,
    field: str,
    value: str,
) -> None:
    response = await post(bartek, VALID | {field: value})

    assert [loc for _, loc in errors(response)] == [["body", field]]


@pytest.mark.parametrize("field", ["room_id", "start", "end"])
async def test_req04_req17_missing_field_is_rejected(
    bartek: httpx.AsyncClient,
    field: str,
) -> None:
    payload = {key: value for key, value in VALID.items() if key != field}

    response = await post(bartek, payload)

    assert errors(response) == [("missing", ["body", field])]


@pytest.mark.parametrize(
    ("start", "end"),
    [
        pytest.param("2027-01-15T10:00Z", "2027-01-15T11:00Z", id="without-seconds"),
        pytest.param(
            "2027-01-15T10:00:00-00:00",
            "2027-01-15T11:00:00+00:00",
            id="zero-offsets",
        ),
        pytest.param(
            "2027-01-15T15:30:00+05:30",
            "2027-01-15T06:00:00-05:00",
            id="half-hour-and-negative-offsets",
        ),
    ],
)
async def test_req04_iso_8601_variants_are_accepted(
    bartek: httpx.AsyncClient,
    start: str,
    end: str,
) -> None:
    response = await reserve(bartek, start, end, room_id=2)

    assert response.status_code == 201
    assert (response.json()["start"], response.json()["end"]) == (at(10), at(11))


# REQ-05: koniec po początku


@pytest.mark.parametrize(
    ("start", "end"),
    [
        pytest.param(at(10), at(10), id="end-equal-to-start"),
        pytest.param(at(10), at(9, 59), id="end-1min-before-start"),
        # Czas trwania 5 h narusza też REQ-06, ale błąd jest tylko jeden.
        pytest.param(at(15), at(10), id="end-5h-before-start"),
    ],
)
async def test_req05_end_not_after_start_is_rejected(
    bartek: httpx.AsyncClient,
    start: str,
    end: str,
) -> None:
    response = await reserve(bartek, start, end, room_id=2)

    assert errors(response) == [("end_not_after_start", ["body"])]


async def test_req05_rules_apply_after_utc_conversion(
    bartek: httpx.AsyncClient,
) -> None:
    # 12:30+01:00 to 11:30Z, czyli koniec przed początkiem.
    response = await reserve(
        bartek,
        "2027-01-15T12:00:00Z",
        "2027-01-15T12:30:00+01:00",
    )

    assert errors(response) == [("end_not_after_start", ["body"])]


# REQ-06: czas trwania


@pytest.mark.parametrize(
    ("end", "expected_status"),
    [
        pytest.param(at(10, 15), 201, id="15min"),
        pytest.param(at(14), 201, id="4h"),
        pytest.param(at(10, 14), 422, id="14min"),
        pytest.param(at(14, 1), 422, id="4h1min"),
    ],
)
async def test_req06_duration_bounds(
    bartek: httpx.AsyncClient,
    end: str,
    expected_status: int,
) -> None:
    response = await reserve(bartek, at(10), end)

    assert response.status_code == expected_status
    if expected_status == 422:
        assert errors(response) == [("invalid_duration", ["body"])]


# REQ-07: start w przyszłości


@pytest.mark.parametrize(
    ("start", "end"),
    [
        pytest.param(at(8), at(9), id="start-equal-to-now"),
        pytest.param(
            "2027-01-15T09:00:00+01:00",
            "2027-01-15T10:00:00+01:00",
            id="start-equal-to-now-other-offset",
        ),
        pytest.param(at(7, 59), at(8, 30), id="start-1min-before-now"),
        pytest.param(
            "2026-01-15T10:00:00Z",
            "2026-01-15T11:00:00Z",
            id="start-year-before-now",
        ),
    ],
)
async def test_req07_start_not_in_future_is_rejected(
    bartek: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    start: str,
    end: str,
) -> None:
    response = await reserve(bartek, start, end)

    assert response.status_code == 422
    detail = response.json()["detail"]
    # ADR-003: ten sam kształt listy co błąd walidacji FastAPI.
    assert len(detail) == 1
    assert detail[0].keys() == {"type", "loc", "msg"}
    assert (detail[0]["type"], detail[0]["loc"]) == ("start_in_past", ["body", "start"])
    assert await stored(session_factory) == [EXISTING]


async def test_req07_start_1min_after_now_is_accepted(
    bartek: httpx.AsyncClient,
    clock: FakeClock,
) -> None:
    clock.current = datetime(2027, 1, 15, 8, 0, 59, 999999, tzinfo=UTC)

    response = await reserve(bartek, at(8, 1), at(9))

    assert response.status_code == 201


async def test_req07_schema_errors_are_reported_before_start_in_past(
    bartek: httpx.AsyncClient,
) -> None:
    # Start w przeszłości i czas trwania 10 min: wygrywa walidacja schematu.
    response = await reserve(bartek, at(7), at(7, 10))

    assert errors(response) == [("invalid_duration", ["body"])]


async def test_req07_is_checked_before_req08(bartek: httpx.AsyncClient) -> None:
    response = await reserve(bartek, at(7), at(8), room_id=999)

    assert errors(response) == [("start_in_past", ["body", "start"])]


# REQ-08: nieistniejąca sala


@pytest.mark.parametrize("room_id", [3, MAX_ID])
async def test_req08_unknown_room_returns_404(
    bartek: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    room_id: int,
) -> None:
    response = await reserve(bartek, at(10), at(11), room_id=room_id)

    assert response.status_code == 404
    assert response.json() == {"detail": "Room not found"}
    assert await stored(session_factory) == [EXISTING]


# REQ-09: kolizje


@pytest.mark.parametrize(
    ("start", "end"),
    [
        pytest.param(at(10), at(11), id="touches-end"),
        pytest.param(at(8, 15), at(9), id="touches-start"),
    ],
)
async def test_req09_touching_reservation_is_accepted(
    bartek: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    start: str,
    end: str,
) -> None:
    response = await reserve(bartek, start, end)

    assert response.status_code == 201
    assert len(await stored(session_factory)) == 2


@pytest.mark.parametrize(
    ("start", "end"),
    [
        pytest.param(at(9, 30), at(10, 30), id="overlaps-end"),
        pytest.param(at(8, 30), at(9, 30), id="overlaps-start"),
        pytest.param(at(9, 15), at(9, 45), id="inside-existing"),
        pytest.param(at(8, 30), at(10, 30), id="contains-existing"),
        pytest.param(at(9), at(10), id="identical"),
    ],
)
async def test_req09_overlapping_reservation_is_rejected(
    bartek: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    start: str,
    end: str,
) -> None:
    response = await reserve(bartek, start, end)

    assert response.status_code == 409
    assert response.json() == {"detail": "Room is already reserved for this time"}
    assert await stored(session_factory) == [EXISTING]


async def test_req09_overlap_with_ongoing_reservation_is_rejected(
    bartek: httpx.AsyncClient,
    clock: FakeClock,
) -> None:
    clock.current = utc(9, 30)

    response = await reserve(bartek, at(9, 45), at(10, 30))

    assert response.status_code == 409


async def test_req09_same_user_cannot_overlap_own_reservation(
    ala: httpx.AsyncClient,
) -> None:
    response = await reserve(ala, at(9, 30), at(10, 30))

    assert response.status_code == 409


# REQ-10: równoległe żądania


async def test_req10_concurrent_identical_requests_create_one_reservation(
    ala: httpx.AsyncClient,
    bartek: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    responses = await asyncio.gather(
        *(reserve(client, at(12), at(13)) for client in [ala, bartek] * 5)
    )

    statuses = sorted(response.status_code for response in responses)
    assert statuses == [201] + [409] * 9
    rows = await stored(session_factory)
    assert len(rows) == 2
    assert rows[1][2:] == (utc(12), utc(13))


async def test_req10_concurrent_partial_overlaps_create_one_reservation(
    ala: httpx.AsyncClient,
    bartek: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Każde dwa przedziały nachodzą na siebie (scenariusz z `WYMAGANIA.md`).
    intervals = [
        (at(12), at(13)),
        (at(11, 30), at(12, 45)),
        (at(12, 15), at(13, 30)),
        (at(12, 20), at(12, 40)),
        (at(11), at(14)),
    ]
    clients = [ala, bartek, ala, bartek, ala]

    responses = await asyncio.gather(
        *(
            reserve(client, start, end)
            for client, (start, end) in zip(clients, intervals, strict=True)
        )
    )

    statuses = sorted(response.status_code for response in responses)
    assert statuses == [201, 409, 409, 409, 409]
    created = next(r.json() for r in responses if r.status_code == 201)
    assert len(await stored(session_factory)) == 2
    assert (created["start"], created["end"]) in intervals


# REQ-11: UTC w odpowiedzi i w bazie


@pytest.mark.parametrize(
    ("room_id", "start", "end", "expected_start", "expected_end"),
    [
        pytest.param(
            1,
            "2027-01-15T11:00:00+01:00",
            "2027-01-15T11:00:00Z",
            at(10),
            at(11),
            id="mixed-offsets",
        ),
        pytest.param(
            2,
            "2027-01-15T10:00:00+01:00",
            "2027-01-15T11:30:00+01:00",
            at(9),
            at(10, 30),
            id="prd-example",
        ),
        pytest.param(
            2,
            "2027-01-16T00:30:00+01:00",
            "2027-01-16T01:30:00+01:00",
            at(23, 30),
            "2027-01-16T00:30:00Z",
            id="previous-day-in-utc",
        ),
    ],
)
async def test_req11_datetimes_are_converted_to_utc_with_z_suffix(
    bartek: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    room_id: int,
    start: str,
    end: str,
    expected_start: str,
    expected_end: str,
) -> None:
    response = await reserve(bartek, start, end, room_id=room_id)

    assert response.status_code == 201
    assert (response.json()["start"], response.json()["end"]) == (
        expected_start,
        expected_end,
    )
    _, _, stored_start, stored_end = (await stored(session_factory))[1]
    assert stored_start == datetime.fromisoformat(expected_start)
    assert stored_end == datetime.fromisoformat(expected_end)


# REQ-16: pełne minuty


@pytest.mark.parametrize("field", ["start", "end"])
@pytest.mark.parametrize(
    "seconds",
    [
        pytest.param(":30", id="seconds"),
        pytest.param(":00.5", id="half-second"),
        pytest.param(":00.000001", id="1us"),
        # Parser obcina ułamek do mikrosekund, więc ta wartość wymaga
        # sprawdzenia na tekście.
        pytest.param(":00.0000001", id="below-1us"),
        pytest.param(":59.999999", id="almost-full-minute"),
    ],
)
async def test_req16_seconds_or_fractions_are_rejected(
    bartek: httpx.AsyncClient,
    field: str,
    seconds: str,
) -> None:
    hour = {"start": 10, "end": 11}[field]
    value = f"2027-01-15T{hour}:00{seconds}Z"

    response = await post(bartek, VALID | {field: value})

    assert errors(response) == [("not_full_minute", ["body", field])]


async def test_req16_zero_seconds_and_fractions_are_accepted(
    bartek: httpx.AsyncClient,
) -> None:
    response = await reserve(
        bartek,
        "2027-01-15T10:00:00.000Z",
        "2027-01-15T11:00:00.0000000+00:00",
        room_id=2,
    )

    assert response.status_code == 201
    assert (response.json()["start"], response.json()["end"]) == (at(10), at(11))


# REQ-17: poprawność treści


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        pytest.param(
            {"user_id": BARTEK_ID},
            ("extra_forbidden", ["body", "user_id"]),
            id="unknown-field",
        ),
        pytest.param({"room_id": "1"}, ("int_type", ["body", "room_id"]), id="text"),
        pytest.param({"room_id": 1.0}, ("int_type", ["body", "room_id"]), id="float"),
        pytest.param({"room_id": True}, ("int_type", ["body", "room_id"]), id="bool"),
        pytest.param({"room_id": None}, ("int_type", ["body", "room_id"]), id="null"),
        pytest.param(
            {"room_id": 0},
            ("greater_than_equal", ["body", "room_id"]),
            id="room-id-0",
        ),
        pytest.param(
            {"room_id": -1},
            ("greater_than_equal", ["body", "room_id"]),
            id="room-id-negative",
        ),
        pytest.param(
            {"room_id": MAX_ID + 1},
            ("less_than_equal", ["body", "room_id"]),
            id="room-id-2-pow-63",
        ),
        pytest.param(
            {"start": "9999-12-31T23:00:00-05:00"},
            ("datetime_out_of_range", ["body", "start"]),
            id="start-after-max-utc",
        ),
        pytest.param(
            {"start": "0001-01-01T00:00:00+01:00"},
            ("datetime_out_of_range", ["body", "start"]),
            id="start-before-min-utc",
        ),
        pytest.param(
            {"start": "9999-12-31T22:00:00Z", "end": "9999-12-31T23:00:00-05:00"},
            ("datetime_out_of_range", ["body", "end"]),
            id="end-after-max-utc",
        ),
    ],
)
async def test_req17_invalid_body_is_rejected(
    bartek: httpx.AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    changes: dict[str, object],
    expected: ErrorItem,
) -> None:
    response = await post(bartek, VALID | changes)

    assert errors(response) == [expected]
    assert await stored(session_factory) == [EXISTING]


@pytest.mark.parametrize("payload", [[], "text", 1, None], ids=str)
async def test_req17_body_must_be_json_object(
    bartek: httpx.AsyncClient,
    payload: object,
) -> None:
    response = await post(bartek, payload)

    assert [loc for _, loc in errors(response)] == [["body"]]
