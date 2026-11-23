"""Load one user's sessions and call pure analytics. No HTTP here."""

from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models.user import User
from app.models.workout_session import WorkoutSession
from app.repositories.session import list_dated_sessions_for_user
from app.services.analytics import (
    MeasurementRecord,
    PeriodSummary,
    SessionItemRecord,
    SessionRecord,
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


def summary_for_user(
    db: Session,
    user: User,
    *,
    starts_at: datetime | None,
    ends_at: datetime | None,
) -> PeriodSummary:
    """Summarize the authenticated user's dated sessions in the inclusive range.

    ``user`` is the JWT user. This function does not take a client-supplied user id.
    Aggregation is ``summarize_sessions``.
    """
    if starts_at is not None and ends_at is not None and starts_at > ends_at:
        raise InvalidSessionRangeError()
    sessions = list_dated_sessions_for_user(
        db,
        user.id,
        starts_at=starts_at,
        ends_at=ends_at,
    )
    return summarize_sessions([_session_record(session) for session in sessions])
