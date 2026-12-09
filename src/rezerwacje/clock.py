"""Źródło bieżącego czasu.

Bieżący czas pochodzi wyłącznie z `Clock`. Endpointy dostają zegar przez
zależność `get_clock`. Testy podmieniają ją na `FakeClock` przez
`app.dependency_overrides`.
"""

from datetime import UTC, datetime
from typing import Final, Protocol


class Clock(Protocol):
    """Źródło bieżącego czasu."""

    def now(self) -> datetime:
        """Zwraca bieżący czas w UTC ze strefą czasową."""
        ...


class SystemClock:
    """Zegar systemowy."""

    def now(self) -> datetime:
        """Zwraca bieżący czas systemowy w UTC ze strefą czasową."""
        return datetime.now(UTC)


_SYSTEM_CLOCK: Final = SystemClock()


async def get_clock() -> Clock:
    """Zależność FastAPI, która zwraca zegar systemowy.

    Funkcja jest asynchroniczna, więc FastAPI wywołuje ją w pętli zdarzeń,
    bez przekazywania do puli wątków.
    """
    return _SYSTEM_CLOCK
