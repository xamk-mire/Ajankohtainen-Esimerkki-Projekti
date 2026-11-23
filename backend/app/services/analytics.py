"""Pure session and measurement analytics. No I/O.

Callers pass lists that are already limited to one user. This module does not
query the database, does not accept a user id, and does not import FastAPI or
SQLAlchemy. Time series and streak functions belong in later tickets.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID

DURATION_UNIT_SLUG = "duration_min"
DISTANCE_UNIT_SLUG = "distance_km"


@dataclass(frozen=True)
class MeasurementRecord:
    """One planned/actual value, identified by a unit slug such as ``duration_min``.

    Several records may share a slug when the unit is logged per set. ``set_index``
    is set in that case and null otherwise. Values stay on the measurement; they
    are not columns on the session.
    """

    unit_slug: str
    planned_value: Decimal | None
    actual_value: Decimal | None
    set_index: int | None = None


@dataclass(frozen=True)
class SessionItemRecord:
    """One exercise line on a session."""

    activity_type_id: UUID
    activity_name: str
    measurements: tuple[MeasurementRecord, ...] = ()


@dataclass(frozen=True)
class SessionRecord:
    """One session already loaded for a single user.

    ``session_at`` is null for an unscheduled session. ``intensity`` is 1–10 or
    null. Callers filter by user before constructing these records.
    """

    session_at: datetime | None
    intensity: int | None
    items: tuple[SessionItemRecord, ...] = ()


@dataclass(frozen=True)
class ActivityTypeBreakdown:
    """One activity type inside a period summary."""

    activity_type_id: UUID
    activity_name: str
    session_count: int
    distance_km: Decimal


@dataclass(frozen=True)
class PeriodSummary:
    """Totals for dated sessions. Suitable for a later JSON response.

    ``average_intensity`` is ``None`` when no included session has an intensity.
    It is not ``0`` in that case. ``by_activity_type`` is empty when nothing
    dated included an exercise.
    """

    session_count: int
    total_duration_min: Decimal
    total_distance_km: Decimal
    average_intensity: Decimal | None
    by_activity_type: tuple[ActivityTypeBreakdown, ...]


def _sum_actual(measurements: tuple[MeasurementRecord, ...], unit_slug: str) -> Decimal:
    total = Decimal(0)
    for measurement in measurements:
        if measurement.unit_slug != unit_slug or measurement.actual_value is None:
            continue
        total += measurement.actual_value
    return total


@dataclass
class _ActivityBucket:
    activity_name: str
    session_indexes: set[int]
    distance_km: Decimal


def summarize_sessions(sessions: list[SessionRecord]) -> PeriodSummary:
    """Summarize sessions that have a non-null ``session_at``.

    Unscheduled sessions are omitted. Duration and distance are sums of
    ``actual_value`` on measurements whose ``unit_slug`` is ``duration_min`` or
    ``distance_km``. A missing actual value adds nothing, so it counts as 0 in
    the total. Planned values are not used.

    ``average_intensity`` is the mean of non-null intensities on the included
    sessions. When that set is empty, including when ``sessions`` itself is
    empty, the average is ``None``.

    Each activity type reports how many included sessions contain it, and the
    summed actual ``distance_km`` on those exercise lines. The same activity
    twice in one session counts as one session.
    """
    dated = [session for session in sessions if session.session_at is not None]
    total_duration = Decimal(0)
    total_distance = Decimal(0)
    intensities: list[int] = []
    buckets: dict[UUID, _ActivityBucket] = {}

    for index, session in enumerate(dated):
        if session.intensity is not None:
            intensities.append(session.intensity)
        for item in session.items:
            total_duration += _sum_actual(item.measurements, DURATION_UNIT_SLUG)
            item_distance = _sum_actual(item.measurements, DISTANCE_UNIT_SLUG)
            total_distance += item_distance
            bucket = buckets.get(item.activity_type_id)
            if bucket is None:
                bucket = _ActivityBucket(
                    activity_name=item.activity_name,
                    session_indexes=set(),
                    distance_km=Decimal(0),
                )
                buckets[item.activity_type_id] = bucket
            bucket.session_indexes.add(index)
            bucket.distance_km += item_distance

    average = (
        Decimal(sum(intensities)) / Decimal(len(intensities)) if intensities else None
    )
    breakdown = tuple(
        ActivityTypeBreakdown(
            activity_type_id=activity_type_id,
            activity_name=bucket.activity_name,
            session_count=len(bucket.session_indexes),
            distance_km=bucket.distance_km,
        )
        for activity_type_id, bucket in sorted(
            buckets.items(),
            key=lambda pair: (pair[1].activity_name.casefold(), str(pair[0])),
        )
    )
    return PeriodSummary(
        session_count=len(dated),
        total_duration_min=total_duration,
        total_distance_km=total_distance,
        average_intensity=average,
        by_activity_type=breakdown,
    )
