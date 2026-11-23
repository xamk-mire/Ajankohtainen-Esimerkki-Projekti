"""Pure analytics tests. No Postgres and no TestClient.

From the repository root:

    pytest backend/tests/test_analytics.py

From ``backend/``:

    pytest tests/test_analytics.py
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import pytest

from app.services.analytics import (
    GoalTarget,
    InvalidProgressSeries,
    MeasurementRecord,
    SessionItemRecord,
    SessionRecord,
    goal_completion,
    previous_window,
    progress_series,
    session_streaks,
    summarize_sessions,
)

RUNNING_ID = UUID("00000000-0000-4000-8000-000000000001")
BENCH_ID = UUID("00000000-0000-4000-8000-000000000002")

# Frozen calendar: 2026-03-02 is a Monday (ISO week 2026-W10).
FEB_28 = datetime(2026, 2, 28, 9, 0, tzinfo=timezone.utc)
MAR_1 = datetime(2026, 3, 1, 9, 0, tzinfo=timezone.utc)
MAR_2 = datetime(2026, 3, 2, 9, 0, tzinfo=timezone.utc)
MAR_9 = datetime(2026, 3, 9, 9, 0, tzinfo=timezone.utc)
AS_OF = date(2026, 3, 10)


def _measurement(
    unit_slug: str,
    planned: str | None,
    actual: str | None,
    set_index: int | None = None,
) -> MeasurementRecord:
    return MeasurementRecord(
        unit_slug,
        Decimal(planned) if planned is not None else None,
        Decimal(actual) if actual is not None else None,
        set_index,
    )


@pytest.fixture
def known_sessions() -> list[SessionRecord]:
    """Dated runs, one per-set bench session, and one unscheduled run."""
    return [
        SessionRecord(
            session_at=None,
            intensity=9,
            items=(
                SessionItemRecord(
                    RUNNING_ID,
                    "Running",
                    (_measurement("duration_min", "10", "99"),),
                ),
            ),
        ),
        SessionRecord(
            session_at=FEB_28,
            intensity=7,
            items=(
                SessionItemRecord(
                    RUNNING_ID,
                    "Running",
                    (
                        _measurement("duration_min", "20", "15"),
                        _measurement("distance_km", "3", "2"),
                    ),
                ),
            ),
        ),
        SessionRecord(
            session_at=MAR_1,
            intensity=4,
            items=(
                SessionItemRecord(
                    RUNNING_ID,
                    "Running",
                    (
                        _measurement("duration_min", "25", "20"),
                        _measurement("distance_km", "4", "3"),
                    ),
                ),
            ),
        ),
        SessionRecord(
            session_at=MAR_2,
            intensity=6,
            items=(
                SessionItemRecord(
                    RUNNING_ID,
                    "Running",
                    (
                        _measurement("duration_min", "40", "30"),
                        _measurement("distance_km", "6", "5"),
                    ),
                ),
                SessionItemRecord(
                    RUNNING_ID,
                    "Running",
                    (_measurement("distance_km", None, "1"),),
                ),
            ),
        ),
        SessionRecord(
            session_at=MAR_2,
            intensity=None,
            items=(
                SessionItemRecord(
                    BENCH_ID,
                    "Bench press",
                    (
                        _measurement("reps", "8", "8", 1),
                        _measurement("weight_kg", "60", "60", 1),
                        _measurement("reps", "6", "6", 2),
                        _measurement("weight_kg", "55", "55", 2),
                    ),
                ),
            ),
        ),
        SessionRecord(
            session_at=MAR_9,
            intensity=8,
            items=(
                SessionItemRecord(
                    RUNNING_ID,
                    "Running",
                    (
                        _measurement("duration_min", "55", "50"),
                        _measurement("distance_km", "10", "8"),
                    ),
                ),
            ),
        ),
    ]


def test_summarize_sessions_empty_list() -> None:
    summary = summarize_sessions([])
    assert summary.session_count == 0
    assert summary.total_duration_min == 0
    assert summary.total_distance_km == 0
    assert summary.average_intensity is None
    assert summary.by_activity_type == ()


def test_summarize_sessions_uses_actuals_on_dated_sessions(
    known_sessions: list[SessionRecord],
) -> None:
    summary = summarize_sessions(known_sessions)
    assert summary.session_count == 5
    assert summary.total_duration_min == Decimal("115")
    assert summary.total_distance_km == Decimal("19")
    assert summary.average_intensity == Decimal("6.25")
    assert [row.activity_name for row in summary.by_activity_type] == [
        "Bench press",
        "Running",
    ]
    bench, running = summary.by_activity_type
    assert bench.activity_type_id == BENCH_ID
    assert bench.session_count == 1
    assert bench.distance_km == 0
    assert running.activity_type_id == RUNNING_ID
    assert running.session_count == 4
    assert running.distance_km == Decimal("19")


def test_progress_series_buckets_weeks_and_months(
    known_sessions: list[SessionRecord],
) -> None:
    assert MAR_2.date().isocalendar().weekday == 1
    assert FEB_28.date().isocalendar()[:2] == MAR_1.date().isocalendar()[:2]
    assert MAR_2.date().isocalendar()[:2] != MAR_1.date().isocalendar()[:2]

    weeks = progress_series(known_sessions, metric="sessions", granularity="week")
    assert [(point.period_label, point.value) for point in weeks] == [
        ("2026-W09", Decimal("2")),
        ("2026-W10", Decimal("2")),
        ("2026-W11", Decimal("1")),
    ]
    distance = progress_series(known_sessions, metric="distance_km", granularity="month")
    assert [(point.period_label, point.value) for point in distance] == [
        ("2026-02", Decimal("2")),
        ("2026-03", Decimal("17")),
    ]


def test_progress_series_filters_activity_before_bucketing(
    known_sessions: list[SessionRecord],
) -> None:
    points = progress_series(
        known_sessions,
        metric="sessions",
        granularity="week",
        activity_type_id=BENCH_ID,
    )
    assert [(point.period_label, point.value) for point in points] == [
        ("2026-W10", Decimal("1")),
    ]


def test_progress_series_empty_list_and_invalid_metric() -> None:
    assert progress_series([], metric="duration_min", granularity="month") == []
    with pytest.raises(InvalidProgressSeries):
        progress_series([], metric="reps", granularity="week")


def test_session_streaks_empty_list() -> None:
    streaks = session_streaks([], as_of=AS_OF)
    assert streaks.current == 0
    assert streaks.longest == 0


def test_session_streaks_known_history(known_sessions: list[SessionRecord]) -> None:
    streaks = session_streaks(known_sessions, as_of=AS_OF)
    assert streaks.current == 1
    assert streaks.longest == 3


def test_goal_completion_uses_actuals_for_the_goal_unit() -> None:
    run_id = UUID("00000000-0000-4000-8000-000000000001")
    lift_id = UUID("00000000-0000-4000-8000-000000000002")
    when = datetime(2026, 3, 2, 9, 0, tzinfo=timezone.utc)
    sessions = [
        SessionRecord(
            session_at=None,
            intensity=None,
            items=(
                SessionItemRecord(
                    run_id,
                    "Running",
                    (MeasurementRecord("distance_km", None, Decimal("99")),),
                ),
            ),
        ),
        SessionRecord(
            session_at=when,
            intensity=5,
            items=(
                SessionItemRecord(
                    run_id,
                    "Running",
                    (MeasurementRecord("distance_km", Decimal("9"), Decimal("10")),),
                ),
                SessionItemRecord(
                    lift_id,
                    "Bench press",
                    (MeasurementRecord("weight_kg", None, Decimal("60"), 1),),
                ),
            ),
        ),
    ]
    rows = goal_completion(
        sessions,
        [
            GoalTarget(UUID(int=1), UUID(int=2), "distance_km", None, None, Decimal("40")),
            GoalTarget(UUID(int=3), UUID(int=4), "weight_kg", lift_id, "Bench press", Decimal("50")),
        ],
    )
    assert rows[0].actual_total == Decimal("10")
    assert rows[0].completion_percent == Decimal("25")
    assert rows[1].actual_total == Decimal("60")
    assert rows[1].completion_percent == Decimal("120")
    assert goal_completion(sessions, []) == []


def test_previous_window_matches_length_and_ends_before_the_range() -> None:
    starts_at = datetime(2026, 3, 9, 0, 0, tzinfo=timezone.utc)
    ends_at = datetime(2026, 3, 15, 23, 59, 59, 999999, tzinfo=timezone.utc)
    previous_start, previous_end = previous_window(starts_at, ends_at)
    assert previous_end - previous_start == ends_at - starts_at
    assert previous_end == starts_at - timedelta(microseconds=1)
    assert previous_start == datetime(2026, 3, 2, 0, 0, tzinfo=timezone.utc)
    with pytest.raises(ValueError):
        previous_window(ends_at, starts_at)
