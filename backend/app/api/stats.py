from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Security, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.stats import SeriesPointRead, StatsSummaryRead
from app.services.analytics import InvalidProgressSeries
from app.services.sessions import InvalidSessionRangeError
from app.services.stats import progress_for_user, summary_for_user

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
