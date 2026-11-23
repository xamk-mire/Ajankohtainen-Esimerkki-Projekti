"""Pure session and measurement analytics. No I/O.

Callers pass lists that are already limited to one user. This module does not
query the database, does not accept a user id, and does not import FastAPI or
SQLAlchemy. Callers choose the history they pass in.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

DURATION_UNIT_SLUG = "duration_min"
DISTANCE_UNIT_SLUG = "distance_km"
SERIES_METRICS = ("sessions", DURATION_UNIT_SLUG, DISTANCE_UNIT_SLUG)
SERIES_GRANULARITIES = ("week", "month")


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


def previous_window(starts_at: datetime, ends_at: datetime) -> tuple[datetime, datetime]:
    """Same inclusive length, ending immediately before ``starts_at``.

    The previous end is one microsecond before ``starts_at``, so a session at
    the current bound stays in the current window only. Both bounds keep their
    timezone. ``ends_at`` before ``starts_at`` raises ``ValueError``.
    """
    if ends_at < starts_at:
        raise ValueError("from must not be after to")
    span = ends_at - starts_at
    previous_end = starts_at - timedelta(microseconds=1)
    return previous_end - span, previous_end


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


@dataclass(frozen=True)
class GoalTarget:
    """One active goal already limited to a single user.

    ``unit_slug`` is the catalog slug for ``unit_type_id``. ``activity_type_id``
    is null when the target covers every exercise.
    """

    goal_id: UUID
    unit_type_id: UUID
    unit_slug: str
    activity_type_id: UUID | None
    activity_name: str | None
    target_value: Decimal


@dataclass(frozen=True)
class GoalProgress:
    """Actual total for a goal's unit divided by its target.

    ``completion_percent`` is ``actual_total / target_value * 100``. It is
    ``None`` when ``target_value`` is 0. It may be greater than 100.
    """

    goal_id: UUID
    unit_type_id: UUID
    unit_slug: str
    activity_type_id: UUID | None
    activity_name: str | None
    target_value: Decimal
    actual_total: Decimal
    completion_percent: Decimal | None


def _actual_for_goal(sessions: list[SessionRecord], goal: GoalTarget) -> Decimal:
    total = Decimal(0)
    for session in sessions:
        if session.session_at is None:
            continue
        for item in session.items:
            if goal.activity_type_id is not None and item.activity_type_id != goal.activity_type_id:
                continue
            total += _sum_actual(item.measurements, goal.unit_slug)
    return total


def goal_completion(
    sessions: list[SessionRecord],
    goals: list[GoalTarget],
) -> list[GoalProgress]:
    """Compare dated-session actuals with goal targets.

    The caller passes one user's sessions and that user's active goals.
    Totals use ``actual_value`` for the goal's unit slug. Planned values are
    not used. A goal with an activity type counts only that exercise.
    Sessions with a null ``session_at`` are omitted. This function does not
    query the database.
    """
    progress: list[GoalProgress] = []
    for goal in goals:
        actual = _actual_for_goal(sessions, goal)
        percent = None if goal.target_value == 0 else (actual / goal.target_value) * Decimal(100)
        progress.append(
            GoalProgress(
                goal_id=goal.goal_id,
                unit_type_id=goal.unit_type_id,
                unit_slug=goal.unit_slug,
                activity_type_id=goal.activity_type_id,
                activity_name=goal.activity_name,
                target_value=goal.target_value,
                actual_total=actual,
                completion_percent=percent,
            )
        )
    return progress


class InvalidProgressSeries(ValueError):
    """``metric`` or ``granularity`` is outside the documented set."""


@dataclass(frozen=True)
class SeriesPoint:
    """One chart point. ``value`` is a session count or a measurement total."""

    period_label: str
    value: Decimal


def _utc_date(session_at: datetime) -> date:
    if session_at.tzinfo is None:
        return session_at.date()
    return session_at.astimezone(timezone.utc).date()


def _period_label(day: date, granularity: str) -> str:
    """Label a UTC calendar day.

    Weeks are ISO weeks, which start on Monday. The label uses the ISO year,
    so a week that crosses 1 January stays one bucket: ``2026-W10``. Months
    are calendar months: ``2026-03``.
    """
    if granularity == "week":
        iso = day.isocalendar()
        return f"{iso.year}-W{iso.week:02d}"
    return f"{day.year:04d}-{day.month:02d}"


def progress_series(
    sessions: list[SessionRecord],
    *,
    metric: str,
    granularity: str,
    activity_type_id: UUID | None = None,
) -> list[SeriesPoint]:
    """Bucket dated sessions by ISO week or calendar month.

    ``metric`` is ``sessions``, ``duration_min``, or ``distance_km``. Volume
    metrics sum ``actual_value`` for that unit slug. Planned values are not
    used. A ``sessions`` point is a whole-number count stored as ``Decimal``.

    Sessions with a null ``session_at`` are skipped. A naive ``session_at`` is
    treated as UTC. Only periods that contain at least one included session
    are returned; an empty input returns ``[]``.

    ``activity_type_id``, when set, is applied before bucketing. A session
    counts, and only its matching exercise lines contribute volume, when one
    of its items uses that activity type.
    """
    if metric not in SERIES_METRICS:
        allowed = ", ".join(SERIES_METRICS)
        raise InvalidProgressSeries(f"metric must be one of: {allowed}")
    if granularity not in SERIES_GRANULARITIES:
        allowed = ", ".join(SERIES_GRANULARITIES)
        raise InvalidProgressSeries(f"granularity must be one of: {allowed}")

    totals: dict[str, Decimal] = {}
    for session in sessions:
        if session.session_at is None:
            continue
        items = session.items
        if activity_type_id is not None:
            items = tuple(
                item for item in items if item.activity_type_id == activity_type_id
            )
            if not items:
                continue
        label = _period_label(_utc_date(session.session_at), granularity)
        if metric == "sessions":
            contribution = Decimal(1)
        else:
            contribution = sum(
                (_sum_actual(item.measurements, metric) for item in items),
                Decimal(0),
            )
        totals[label] = totals.get(label, Decimal(0)) + contribution

    return [
        SeriesPoint(period_label=label, value=totals[label]) for label in sorted(totals)
    ]


@dataclass(frozen=True)
class StreakSummary:
    """Day streak counts. ``current`` and ``longest`` are zero when nothing qualifies."""

    current: int
    longest: int


def session_streaks(sessions: list[SessionRecord], *, as_of: date) -> StreakSummary:
    """Count consecutive calendar days that contain at least one session.

    This is a day streak, not a week streak. The whole list is the history:
    there is no shorter window inside this function. A session with a null
    ``session_at`` does not count. Several sessions on one UTC date count as
    one active day. A naive ``session_at`` is treated as UTC.

    ``as_of`` is the caller's today. Today does not have to contain a session.
    The current streak is the run of active days that reaches ``as_of`` or the
    day before it. If the latest active day is older than yesterday, ``current``
    is 0. Days after ``as_of`` do not extend the current streak.

    ``longest`` is the longest run of consecutive active days in the list,
    including days after ``as_of``. An empty or all-unscheduled list returns
    zeros.
    """
    active = {
        _utc_date(session.session_at)
        for session in sessions
        if session.session_at is not None
    }
    if not active:
        return StreakSummary(current=0, longest=0)

    ordered = sorted(active)
    longest = 1
    run = 1
    for previous, current_day in zip(ordered, ordered[1:], strict=False):
        if current_day == previous + timedelta(days=1):
            run += 1
            longest = max(longest, run)
        else:
            run = 1

    current = 0
    day = as_of if as_of in active else as_of - timedelta(days=1)
    if day in active:
        while day in active:
            current += 1
            day -= timedelta(days=1)
    return StreakSummary(current=current, longest=longest)
