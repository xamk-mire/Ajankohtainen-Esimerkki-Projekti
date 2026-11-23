from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, Security, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.stats import (
    GoalProgressRead,
    PeriodComparisonRead,
    SeriesPointRead,
    StatsSummaryRead,
    StreaksRead,
)
from app.services.analytics import InvalidProgressSeries
from app.services.sessions import InvalidSessionRangeError
from app.services.stats import (
    compare_periods_for_user,
    goal_progress_for_user,
    period_csv_for_user,
    progress_for_user,
    streaks_for_user,
    summary_for_user,
)

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("/summary", response_model=StatsSummaryRead)
def read_summary(
    session_from: Annotated[
        datetime | None,
        Query(
            alias="from",
            description="Inclusive lower bound on session_at. Unscheduled sessions are excluded.",
        ),
    ] = None,
    session_to: Annotated[
        datetime | None,
        Query(
            alias="to",
            description="Inclusive upper bound on session_at. Unscheduled sessions are excluded.",
        ),
    ] = None,
    db: Session = Depends(get_db),
    current_user: User = Security(get_current_user),
) -> StatsSummaryRead:
    try:
        summary = summary_for_user(
            db,
            current_user,
            starts_at=session_from,
            ends_at=session_to,
        )
    except InvalidSessionRangeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="from must not be after to",
        ) from None
    return StatsSummaryRead.model_validate(summary, from_attributes=True)


@router.get("/progress", response_model=list[SeriesPointRead])
def read_progress(
    metric: Annotated[
        Literal["sessions", "duration_min", "distance_km"],
        Query(
            description=(
                "sessions counts dated sessions. duration_min and distance_km "
                "sum actual values for those unit slugs. Planned values are ignored."
            ),
        ),
    ],
    granularity: Annotated[
        Literal["week", "month"],
        Query(description="week is an ISO week starting Monday. month is a calendar month."),
    ],
    activity_type_id: Annotated[
        UUID | None,
        Query(description="Count only exercise lines with this activity type. Applied before bucketing."),
    ] = None,
    session_from: Annotated[
        datetime | None,
        Query(
            alias="from",
            description="Inclusive lower bound on session_at. Unscheduled sessions are excluded.",
        ),
    ] = None,
    session_to: Annotated[
        datetime | None,
        Query(
            alias="to",
            description="Inclusive upper bound on session_at. Unscheduled sessions are excluded.",
        ),
    ] = None,
    db: Session = Depends(get_db),
    current_user: User = Security(get_current_user),
) -> list[SeriesPointRead]:
    try:
        points = progress_for_user(
            db,
            current_user,
            metric=metric,
            granularity=granularity,
            activity_type_id=activity_type_id,
            starts_at=session_from,
            ends_at=session_to,
        )
    except InvalidSessionRangeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="from must not be after to",
        ) from None
    except InvalidProgressSeries as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from None
    return [SeriesPointRead.model_validate(point, from_attributes=True) for point in points]


@router.get("/streaks", response_model=StreaksRead)
def read_streaks(
    db: Session = Depends(get_db),
    current_user: User = Security(get_current_user),
) -> StreaksRead:
    """All-history day streak for the current user.

    There is no from/to window. The numbers come from ``session_streaks``:
    consecutive UTC dates with at least one dated session. Today does not have
    to contain a session. Unscheduled sessions do not count.
    """
    return StreaksRead.model_validate(
        streaks_for_user(db, current_user),
        from_attributes=True,
    )


@router.get("/goal-progress", response_model=list[GoalProgressRead])
def read_goal_progress(
    session_from: Annotated[
        datetime | None,
        Query(
            alias="from",
            description="Inclusive lower bound on session_at. Unscheduled sessions are excluded.",
        ),
    ] = None,
    session_to: Annotated[
        datetime | None,
        Query(
            alias="to",
            description="Inclusive upper bound on session_at. Unscheduled sessions are excluded.",
        ),
    ] = None,
    db: Session = Depends(get_db),
    current_user: User = Security(get_current_user),
) -> list[GoalProgressRead]:
    """Active goals for the current user, as a percent of this period's actuals.

    The percent is the period total for the goal's unit slug divided by
    ``target_value``. Inactive goals are omitted. There is no ``user_id`` query.
    """
    try:
        rows = goal_progress_for_user(
            db,
            current_user,
            starts_at=session_from,
            ends_at=session_to,
        )
    except InvalidSessionRangeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="from must not be after to",
        ) from None
    return [GoalProgressRead.model_validate(row, from_attributes=True) for row in rows]


@router.get("/compare", response_model=PeriodComparisonRead)
def read_comparison(
    session_from: Annotated[
        datetime,
        Query(
            alias="from",
            description="Inclusive start of the selected window. The previous window has this same length.",
        ),
    ],
    session_to: Annotated[
        datetime,
        Query(
            alias="to",
            description="Inclusive end of the selected window. The previous window ends immediately before from.",
        ),
    ],
    db: Session = Depends(get_db),
    current_user: User = Security(get_current_user),
) -> PeriodComparisonRead:
    """Current window versus the previous window of the same length.

    Both sides call the summary for the signed-in user. There is no ``user_id``
    query. Unscheduled sessions are omitted.
    """
    try:
        comparison = compare_periods_for_user(
            db,
            current_user,
            starts_at=session_from,
            ends_at=session_to,
        )
    except InvalidSessionRangeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="from must not be after to",
        ) from None
    return PeriodComparisonRead.model_validate(comparison, from_attributes=True)


def _export_filename(starts_at: datetime | None, ends_at: datetime | None) -> str:
    if starts_at is None and ends_at is None:
        return "sessions.csv"

    def stamp(value: datetime | None) -> str:
        if value is None:
            return "open"
        aware = value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
        return aware.astimezone(timezone.utc).date().isoformat()

    return f"sessions-{stamp(starts_at)}-to-{stamp(ends_at)}.csv"


@router.get("/export")
def export_period(
    session_from: Annotated[
        datetime | None,
        Query(
            alias="from",
            description="Inclusive lower bound on session_at. Unscheduled sessions are excluded.",
        ),
    ] = None,
    session_to: Annotated[
        datetime | None,
        Query(
            alias="to",
            description="Inclusive upper bound on session_at. Unscheduled sessions are excluded.",
        ),
    ] = None,
    db: Session = Depends(get_db),
    current_user: User = Security(get_current_user),
) -> Response:
    """Download this user's summary and measurements for the selected period.

    The file is the same dated slice as the summary. There is no ``user_id`` query.
    """
    try:
        body = period_csv_for_user(
            db,
            current_user,
            starts_at=session_from,
            ends_at=session_to,
        )
    except InvalidSessionRangeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="from must not be after to",
        ) from None
    filename = _export_filename(session_from, session_to)
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
