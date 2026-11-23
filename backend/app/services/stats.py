"""Load one user's sessions and call pure analytics. No HTTP here.

Every function takes the authenticated ``User`` and passes ``user.id`` into
the repository. None of them accept a user id from the request.
"""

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
    progress_series,
    session_streaks,
    summarize_sessions,
)
from app.services.sessions import InvalidSessionRangeError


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
