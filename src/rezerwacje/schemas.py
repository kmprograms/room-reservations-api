"""Modele Pydantic żądań i odpowiedzi."""

import re
from datetime import UTC, datetime
from typing import Annotated, Final, Self

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    WithJsonSchema,
    model_validator,
)
from pydantic_core import PydanticCustomError

from rezerwacje.domain import InvalidInterval, validate_interval

MAX_ID: Final = 2**63 - 1
"""Największa wartość `INTEGER` w SQLite.

Górna granica identyfikatorów (REQ-17) i parametru `offset` (REQ-12).
"""

DEFAULT_LIMIT: Final = 20
"""Domyślna liczba rezerwacji na stronie listy (REQ-12)."""

MAX_LIMIT: Final = 100
"""Największa liczba rezerwacji na stronie listy (REQ-12)."""

_ISO_8601_DATETIME: Final = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}"
    r"(?::(?P<second>[0-9]{2})(?:\.(?P<fraction>[0-9]+))?)?"
    r"(?:Z|[+-][0-9]{2}:[0-9]{2})?"
)
"""Kształt daty z RFC 3339, czyli profilu ISO 8601 dla API (REQ-04).

Sekundy i ułamek sekundy są opcjonalne. Strefa też jest opcjonalna, żeby
data bez strefy dawała błąd `timezone_aware` z `AwareDatetime`, a nie błąd
kształtu.
"""


def _require_iso_8601_text(value: object) -> str:
    """Przepuszcza do parsera Pydantic tylko tekst w kształcie RFC 3339.

    FastAPI waliduje treść przez `validate_python`, więc `strict=True` odrzuciłby
    każdy tekst. Tryb łagodny przyjmuje z kolei liczbę i tekst `"1800000000"`
    jako znacznik czasu Unix. Ten walidator zamyka obie luki (REQ-04).

    REQ-16 jest sprawdzane tutaj na tekście, bo parser obcina ułamek dłuższy niż
    6 cyfr. Wartość `.0000001` dałaby po parsowaniu pełną minutę.
    """
    if not isinstance(value, str):
        raise PydanticCustomError(
            "datetime_type",
            "Input should be a string in ISO 8601 format",
        )
    match = _ISO_8601_DATETIME.fullmatch(value)
    if match is None:
        raise PydanticCustomError(
            "datetime_parsing",
            "Input should be a datetime in ISO 8601 format, e.g. 2027-01-15T10:00:00Z",
        )
    if match["second"] not in (None, "00") or (match["fraction"] or "").strip("0"):
        raise PydanticCustomError(
            "not_full_minute",
            "Datetime must not contain seconds or fractions of a second",
        )
    return value


def _to_utc(value: datetime) -> datetime:
    """Przelicza datę na UTC (REQ-11).

    Data na krańcu zakresu, np. `9999-12-31T23:00:00-05:00`, wychodzi po
    przeliczeniu poza zakres `datetime` i daje błąd `datetime_out_of_range`
    (REQ-17).
    """
    try:
        return value.astimezone(UTC)
    except OverflowError as exc:
        raise PydanticCustomError(
            "datetime_out_of_range",
            "Datetime cannot be converted to UTC",
        ) from exc


RequestDateTime = Annotated[
    AwareDatetime,
    BeforeValidator(_require_iso_8601_text),
    AfterValidator(_to_utc),
]
"""Data w żądaniu: tekst ISO 8601 ze strefą, pełna minuta, po walidacji w UTC."""


def _format_utc(value: datetime) -> str:
    """Zwraca datę w UTC w formacie `2027-01-15T09:00:00Z`, bez ułamków (REQ-11)."""
    naive_utc = value.astimezone(UTC).replace(tzinfo=None)
    return f"{naive_utc.isoformat(timespec='seconds')}Z"


ResponseDateTime = Annotated[
    datetime,
    PlainSerializer(_format_utc, return_type=str),
    WithJsonSchema(
        {"type": "string", "format": "date-time", "examples": ["2027-01-15T09:00:00Z"]}
    ),
]
"""Data w odpowiedzi: UTC z sufiksem `Z` (REQ-11)."""


class RoomOut(BaseModel):
    """Sala w odpowiedzi API (REQ-02)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    capacity: int


class ReservationCreate(BaseModel):
    """Żądanie utworzenia rezerwacji (REQ-04 do REQ-06, REQ-16, REQ-17).

    Po walidacji `start` i `end` są w UTC. REQ-07 wymaga zegara, więc sprawdza
    go serwis.
    """

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "room_id": 1,
                    "start": "2027-01-15T10:00:00+01:00",
                    "end": "2027-01-15T11:30:00+01:00",
                }
            ]
        },
    )

    room_id: Annotated[int, Field(strict=True, ge=1, le=MAX_ID)]
    start: RequestDateTime
    end: RequestDateTime

    @model_validator(mode="after")
    def check_interval(self) -> Self:
        """Sprawdza przedział regułami z `domain.py`: REQ-05, potem REQ-06.

        Pydantic uruchamia ten walidator tylko wtedy, gdy oba pola są poprawne.
        """
        try:
            validate_interval(self.start, self.end)
        except InvalidInterval as exc:
            raise PydanticCustomError(exc.code, exc.message) from exc
        return self


class ReservationOut(BaseModel):
    """Rezerwacja w odpowiedzi API (REQ-03, REQ-11)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    room_id: int
    start: ResponseDateTime
    end: ResponseDateTime


class ReservationList(BaseModel):
    """Strona listy rezerwacji użytkownika (REQ-12).

    `total` to liczba wszystkich rezerwacji użytkownika, niezależnie od `limit`
    i `offset`.
    """

    items: list[ReservationOut]
    total: int
