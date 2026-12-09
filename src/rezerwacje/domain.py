"""Czyste reguły domenowe rezerwacji sal.

Moduł nie importuje FastAPI ani SQLAlchemy. Funkcje przyjmują daty ze strefą
czasową. W aplikacji są to zawsze daty w UTC.
"""

from datetime import datetime, timedelta
from typing import Final, Literal, LiteralString

MIN_DURATION: Final = timedelta(minutes=15)
"""Najkrótszy dozwolony czas trwania rezerwacji (REQ-06)."""

MAX_DURATION: Final = timedelta(hours=4)
"""Najdłuższy dozwolony czas trwania rezerwacji (REQ-06)."""

type IntervalErrorCode = Literal["end_not_after_start", "invalid_duration"]
"""Kod błędu przedziału. Trafia do pola `type` w odpowiedzi 422."""


class InvalidInterval(Exception):
    """Przedział od `start` do `end` narusza REQ-05 albo REQ-06."""

    def __init__(self, code: IntervalErrorCode, message: LiteralString) -> None:
        super().__init__(message)
        self.code: IntervalErrorCode = code
        self.message: LiteralString = message


class ReservationInPast(Exception):
    """`start` nie jest późniejszy niż bieżący czas (REQ-07)."""


class RoomNotFound(Exception):
    """Sala o podanym `room_id` nie istnieje (REQ-08)."""


class ReservationNotFound(Exception):
    """Rezerwacja nie istnieje albo należy do innego użytkownika (REQ-14)."""


class ReservationConflict(Exception):
    """Rezerwacja nachodzi na istniejącą rezerwację tej sali (REQ-09, REQ-10)."""


class ReservationAlreadyStarted(Exception):
    """Rezerwacja już się rozpoczęła, więc nie można jej anulować (REQ-15)."""


def validate_interval(start: datetime, end: datetime) -> None:
    """Sprawdza przedział rezerwacji: najpierw REQ-05, potem REQ-06.

    Gdy `end` nie jest późniejszy niż `start`, zgłasza `InvalidInterval` z kodem
    `end_not_after_start`. Czas trwania nie jest wtedy sprawdzany, więc przy
    `end < start` powstaje tylko ten jeden błąd.

    Gdy czas trwania jest krótszy niż `MIN_DURATION` albo dłuższy niż
    `MAX_DURATION`, zgłasza `InvalidInterval` z kodem `invalid_duration`.
    Obie granice są dozwolone.
    """
    if end <= start:
        raise InvalidInterval("end_not_after_start", "End must be after start")
    if not MIN_DURATION <= end - start <= MAX_DURATION:
        raise InvalidInterval(
            "invalid_duration",
            "Duration must be between 15 minutes and 4 hours",
        )


def overlaps(
    a_start: datetime,
    a_end: datetime,
    b_start: datetime,
    b_end: datetime,
) -> bool:
    """Sprawdza, czy dwa przedziały nachodzą na siebie (REQ-09).

    Warunek: `a_start < b_end` oraz `b_start < a_end`. Przedziały stykające się,
    czyli takie, w których koniec jednego równa się początkowi drugiego, nie
    nachodzą na siebie. Wynik nie zależy od kolejności przedziałów.
    """
    return a_start < b_end and b_start < a_end


def has_started(start: datetime, now: datetime) -> bool:
    """Sprawdza, czy rezerwacja już się rozpoczęła (REQ-07, REQ-15).

    Rezerwacja się rozpoczęła, gdy `start` nie jest późniejszy niż `now`.
    """
    return start <= now
