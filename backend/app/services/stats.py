"""Load one user's sessions and call pure analytics. No HTTP here.

Every function takes the authenticated ``User`` and passes ``user.id`` into
the repository. None of them accept a user id from the request.
"""

import csv
import io
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.user import User
from app.models.workout_session import WorkoutSession
from app.repositories.goal import list_goals_for_user
from app.repositories.session import list_dated_sessions_for_user
from app.services.analytics import (
    GoalProgress,
    GoalTarget,
    MeasurementRecord,
    PeriodSummary,
    SeriesPoint,
    SessionItemRecord,
    SessionRecord,
    StreakSummary,
    goal_completion,
    previous_window,
    progress_series,
    session_streaks,
    summarize_sessions,
)
from app.services.sessions import InvalidSessionRangeError


class MissingComparisonBounds(ValueError):
    """Period comparison needs both inclusive bounds so the previous window has a length."""


@dataclass(frozen=True)
class PeriodComparison:
    """Current summary, the previous window of the same length, and their difference.

    Both summaries come from ``summarize_sessions``. ``delta_average_intensity``
    is ``None`` when either window has no intensity.
    """

    current_from: datetime
    current_to: datetime
    previous_from: datetime
    previous_to: datetime
    current: PeriodSummary
    previous: PeriodSummary
    delta_session_count: int
    delta_duration_min: Decimal
    delta_distance_km: Decimal
    delta_average_intensity: Decimal | None


def _decimal(value: Decimal | None) -> Decimal | None:
    if value is None:
        return None
    return Decimal(str(value))


def _session_record(session: WorkoutSession) -> SessionRecord:
    items = tuple(
        SessionItemRecord(
            activity_type_id=item.activity_type_id,
            activity_name=item.activity_type.name,
            measurements=tuple(
                MeasurementRecord(
                    unit_slug=measurement.unit_type.slug,
                    planned_value=_decimal(measurement.planned_value),
                    actual_value=_decimal(measurement.actual_value),
                    set_index=measurement.set_index,
                )
                for measurement in item.measurements
            ),
        )
        for item in session.items
    )
    return SessionRecord(
        session_at=session.session_at,
        intensity=session.intensity,
        items=items,
    )


def _load_records(
    db: Session,
    user: User,
    *,
    starts_at: datetime | None,
    ends_at: datetime | None,
) -> list[SessionRecord]:
    """Dated sessions for the JWT user. Does not take a client-supplied user id."""
    if starts_at is not None and ends_at is not None and starts_at > ends_at:
        raise InvalidSessionRangeError()
    sessions = list_dated_sessions_for_user(
        db,
        user.id,
        starts_at=starts_at,
        ends_at=ends_at,
    )
    return [_session_record(session) for session in sessions]


def summary_for_user(
    db: Session,
    user: User,
    *,
    starts_at: datetime | None,
    ends_at: datetime | None,
) -> PeriodSummary:
    """Summarize the authenticated user's dated sessions in the inclusive range.

    Aggregation is ``summarize_sessions``.
    """
    return summarize_sessions(
        _load_records(db, user, starts_at=starts_at, ends_at=ends_at)
    )


def progress_for_user(
    db: Session,
    user: User,
    *,
    metric: str,
    granularity: str,
    activity_type_id: UUID | None,
    starts_at: datetime | None,
    ends_at: datetime | None,
) -> list[SeriesPoint]:
    """Bucket the authenticated user's dated sessions.

    ``activity_type_id`` is applied inside ``progress_series``, before bucketing.
    ``metric`` is ``sessions``, ``duration_min``, or ``distance_km``.
    """
    return progress_series(
        _load_records(db, user, starts_at=starts_at, ends_at=ends_at),
        metric=metric,
        granularity=granularity,
        activity_type_id=activity_type_id,
    )


def streaks_for_user(db: Session, user: User) -> StreakSummary:
    """All-history day streak for the authenticated user.

    Loads every dated session for that user and calls ``session_streaks``.
    There is no from/to window. ``as_of`` is today's UTC date.
    """
    return session_streaks(
        _load_records(db, user, starts_at=None, ends_at=None),
        as_of=datetime.now(timezone.utc).date(),
    )


def goal_progress_for_user(
    db: Session,
    user: User,
    *,
    starts_at: datetime | None,
    ends_at: datetime | None,
) -> list[GoalProgress]:
    """Completion of the authenticated user's active goals for this range.

    Inactive goals are omitted. Totals come from ``goal_completion``.
    """
    records = _load_records(db, user, starts_at=starts_at, ends_at=ends_at)
    targets = [
        GoalTarget(
            goal_id=goal.id,
            unit_type_id=goal.unit_type_id,
            unit_slug=goal.unit_type.slug,
            activity_type_id=goal.activity_type_id,
            activity_name=None if goal.activity_type is None else goal.activity_type.name,
            target_value=Decimal(str(goal.target_value)),
        )
        for goal in list_goals_for_user(db, user.id, active=True)
    ]
    return goal_completion(records, targets)


def compare_periods_for_user(
    db: Session,
    user: User,
    *,
    starts_at: datetime | None,
    ends_at: datetime | None,
) -> PeriodComparison:
    """Compare the selected window with the window of the same length just before it.

    Each side is ``summary_for_user``, which loads dated sessions for ``user.id``
    and calls ``summarize_sessions``. Unscheduled sessions stay out of both sides.
    """
    if starts_at is None or ends_at is None:
        raise MissingComparisonBounds()
    current = summary_for_user(db, user, starts_at=starts_at, ends_at=ends_at)
    previous_start, previous_end = previous_window(starts_at, ends_at)
    previous = summary_for_user(
        db,
        user,
        starts_at=previous_start,
        ends_at=previous_end,
    )
    intensity_delta = None
    if current.average_intensity is not None and previous.average_intensity is not None:
        intensity_delta = current.average_intensity - previous.average_intensity
    return PeriodComparison(
        current_from=starts_at,
        current_to=ends_at,
        previous_from=previous_start,
        previous_to=previous_end,
        current=current,
        previous=previous,
        delta_session_count=current.session_count - previous.session_count,
        delta_duration_min=current.total_duration_min - previous.total_duration_min,
        delta_distance_km=current.total_distance_km - previous.total_distance_km,
        delta_average_intensity=intensity_delta,
    )


def _csv_cell(value: datetime | Decimal | int | str | None) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    return str(value)


def period_csv_for_user(
    db: Session,
    user: User,
    *,
    starts_at: datetime | None,
    ends_at: datetime | None,
) -> str:
    """CSV of this user's summary and dated measurements for the inclusive range.

    Sessions come from ``list_dated_sessions_for_user``. Totals come from
    ``summarize_sessions``. Unscheduled sessions are omitted. Another user's
    sessions are not loaded.
    """
    if starts_at is not None and ends_at is not None and starts_at > ends_at:
        raise InvalidSessionRangeError()
    sessions = list_dated_sessions_for_user(
        db,
        user.id,
        starts_at=starts_at,
        ends_at=ends_at,
    )
    summary = summarize_sessions([_session_record(session) for session in sessions])
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["metric", "value"])
    writer.writerow(["session_count", summary.session_count])
    writer.writerow(["total_duration_min", _csv_cell(summary.total_duration_min)])
    writer.writerow(["total_distance_km", _csv_cell(summary.total_distance_km)])
    writer.writerow(["average_intensity", _csv_cell(summary.average_intensity)])
    writer.writerow([])
    writer.writerow(
        [
            "session_at",
            "name",
            "status",
            "intensity",
            "activity_name",
            "unit_slug",
            "set_index",
            "planned_value",
            "actual_value",
        ]
    )
    for session in sessions:
        items = sorted(session.items, key=lambda item: item.sort_order)
        if not items:
            writer.writerow(
                [
                    _csv_cell(session.session_at),
                    session.name,
                    session.status,
                    _csv_cell(session.intensity),
                    "",
                    "",
                    "",
                    "",
                    "",
                ]
            )
            continue
        for item in items:
            measurements = item.measurements or [None]
            for measurement in measurements:
                writer.writerow(
                    [
                        _csv_cell(session.session_at),
                        session.name,
                        session.status,
                        _csv_cell(session.intensity),
                        item.activity_type.name,
                        "" if measurement is None else measurement.unit_type.slug,
                        "" if measurement is None else _csv_cell(measurement.set_index),
                        "" if measurement is None else _csv_cell(measurement.planned_value),
                        "" if measurement is None else _csv_cell(measurement.actual_value),
                    ]
                )
    return buffer.getvalue()
