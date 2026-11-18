"""Pure session and measurement analytics. No I/O.

Callers pass lists that are already limited to one user. This module does not
query the database, does not accept a user id, and does not import FastAPI or
SQLAlchemy. Summary, time series, and streak functions belong in later tickets.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from uuid import UUID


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
