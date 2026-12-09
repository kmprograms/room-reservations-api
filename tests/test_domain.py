from datetime import UTC, datetime, timedelta, timezone

import pytest

from rezerwacje.domain import (
    IntervalErrorCode,
    InvalidInterval,
    has_started,
    overlaps,
    validate_interval,
)

NOW = datetime(2027, 1, 15, 8, 0, tzinfo=UTC)


def at(hour: int, minute: int = 0) -> datetime:
    """Zwraca godzinę dnia 2027-01-15 w UTC."""
    return datetime(2027, 1, 15, hour, minute, tzinfo=UTC)


def interval_error_code(start: datetime, end: datetime) -> IntervalErrorCode | None:
    """Zwraca kod z `InvalidInterval` albo `None` dla poprawnego przedziału."""
    try:
        validate_interval(start, end)
    except InvalidInterval as exc:
        return exc.code
    return None


def test_req05_end_equal_to_start_is_invalid() -> None:
    assert interval_error_code(at(10), at(10)) == "end_not_after_start"


@pytest.mark.parametrize(
    "end",
    [
        pytest.param(at(9, 59), id="1min-before-start"),
        pytest.param(at(5), id="5h-before-start"),
    ],
)
def test_req05_end_before_start_reports_only_end_not_after_start(
    end: datetime,
) -> None:
    assert interval_error_code(at(10), end) == "end_not_after_start"


@pytest.mark.parametrize(
    ("end", "expected"),
    [
        pytest.param(at(10, 15), None, id="15min-valid"),
        pytest.param(at(14), None, id="4h-valid"),
        pytest.param(at(10, 14), "invalid_duration", id="14min-invalid"),
        pytest.param(at(14, 1), "invalid_duration", id="4h1min-invalid"),
    ],
)
def test_req06_duration_bounds(
    end: datetime,
    expected: IntervalErrorCode | None,
) -> None:
    assert interval_error_code(at(10), end) == expected


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        pytest.param(at(10), at(11), False, id="touches-end"),
        pytest.param(at(8), at(9), False, id="touches-start"),
        pytest.param(at(8, 30), at(9, 30), True, id="overlaps-start"),
        pytest.param(at(9, 30), at(10, 30), True, id="overlaps-end"),
        pytest.param(at(9, 15), at(9, 45), True, id="inside-existing"),
        pytest.param(at(8, 30), at(10, 30), True, id="contains-existing"),
        pytest.param(at(9), at(10), True, id="identical"),
        pytest.param(at(11), at(12), False, id="disjoint-after"),
        pytest.param(at(7), at(8), False, id="disjoint-before"),
    ],
)
def test_req09_overlap_rules(start: datetime, end: datetime, expected: bool) -> None:
    existing_start, existing_end = at(9), at(10)

    assert overlaps(existing_start, existing_end, start, end) is expected
    assert overlaps(start, end, existing_start, existing_end) is expected


@pytest.mark.parametrize(
    "start",
    [
        pytest.param(NOW, id="same-offset"),
        pytest.param(
            NOW.astimezone(timezone(timedelta(hours=1))),
            id="other-offset",
        ),
    ],
)
def test_req07_start_equal_to_now_has_started(start: datetime) -> None:
    assert has_started(start, NOW) is True


@pytest.mark.parametrize(
    "earlier_by",
    [
        pytest.param(timedelta(microseconds=1), id="1us"),
        pytest.param(timedelta(hours=1), id="1h"),
    ],
)
def test_req15_start_before_now_has_started(earlier_by: timedelta) -> None:
    assert has_started(NOW - earlier_by, NOW) is True


@pytest.mark.parametrize(
    "later_by",
    [
        pytest.param(timedelta(microseconds=1), id="1us"),
        pytest.param(timedelta(hours=1), id="1h"),
    ],
)
def test_req07_req15_start_after_now_has_not_started(later_by: timedelta) -> None:
    assert has_started(NOW + later_by, NOW) is False
