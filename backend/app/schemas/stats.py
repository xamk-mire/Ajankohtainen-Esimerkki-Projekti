import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class ActivityTypeBreakdownRead(BaseModel):
    """Sessions and actual distance for one exercise in the summary."""

    model_config = ConfigDict(from_attributes=True)

    activity_type_id: uuid.UUID
    activity_name: str
    session_count: int = Field(description="Dated sessions in range that include this exercise.")
    distance_km: Decimal = Field(
        description="Sum of actual distance_km on those exercise lines. Planned values are ignored.",
    )


class StatsSummaryRead(BaseModel):
    """Period summary for the current user. Unscheduled sessions are omitted.

    Duration and distance are sums of actual measurement values for the unit
    slugs ``duration_min`` and ``distance_km``. ``average_intensity`` is null
    when no included session has an intensity.
    """

    model_config = ConfigDict(from_attributes=True)

    session_count: int
    total_duration_min: Decimal
    total_distance_km: Decimal
    average_intensity: Decimal | None
    by_activity_type: list[ActivityTypeBreakdownRead]


class SeriesPointRead(BaseModel):
    """One progress chart point for the current user.

    ``metric`` is ``sessions``, ``duration_min``, or ``distance_km``. Volume
    metrics sum ``actual_value`` for that unit slug. Weeks are ISO weeks
    starting Monday (``2026-W10``). Months are calendar months (``2026-03``).
    """

    model_config = ConfigDict(from_attributes=True)

    period_label: str
    value: Decimal


class StreaksRead(BaseModel):
    """All-history day streak for the current user. Not a from/to window.

    A day counts when at least one dated session falls on that UTC date.
    Unscheduled sessions do not count. Several sessions on one day count once.
    ``current`` is the run that reaches today or yesterday, so today does not
    have to contain a session. ``longest`` is the longest run in that history.
    Both are zero when the user has no dated sessions.
    """

    model_config = ConfigDict(from_attributes=True)

    current: int
    longest: int


class GoalProgressRead(BaseModel):
    """Active goal compared with this period's actual total for its unit.

    ``completion_percent`` is ``actual_total / target_value * 100``. Inactive
    goals are omitted. Another user's goals are not included.
    """

    model_config = ConfigDict(from_attributes=True)

    goal_id: uuid.UUID
    unit_type_id: uuid.UUID
    unit_slug: str
    activity_type_id: uuid.UUID | None
    activity_name: str | None
    target_value: Decimal
    actual_total: Decimal
    completion_percent: Decimal | None


class PeriodComparisonRead(BaseModel):
    """Selected window against the window of the same length immediately before it.

    Both summaries are the current user's dated sessions. Deltas are current
    minus previous. ``delta_average_intensity`` is null when either window has
    no intensity.
    """

    model_config = ConfigDict(from_attributes=True)

    current_from: datetime
    current_to: datetime
    previous_from: datetime
    previous_to: datetime
    current: StatsSummaryRead
    previous: StatsSummaryRead
    delta_session_count: int
    delta_duration_min: Decimal
    delta_distance_km: Decimal
    delta_average_intensity: Decimal | None
