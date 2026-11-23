import uuid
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
