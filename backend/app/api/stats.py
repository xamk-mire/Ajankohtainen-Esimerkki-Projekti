from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Security, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.stats import StatsSummaryRead
from app.services.sessions import InvalidSessionRangeError
from app.services.stats import summary_for_user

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
