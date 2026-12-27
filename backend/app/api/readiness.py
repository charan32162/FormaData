from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.repository import schema_ready
from app.db.session import request_session
from app.schemas import Readiness

router = APIRouter()


@router.get("/api/ready", responses={503: {"description": "Configured database unavailable or outdated"}})
def ready(session: Annotated[Session | None, Depends(request_session)]) -> Readiness:
    if session is None:
        return Readiness(database="disabled")
    try:
        if schema_ready(session):
            return Readiness(database="ready")
    except SQLAlchemyError:
        # Do not include connection details or underlying SQL in HTTP errors.
        raise HTTPException(status_code=503, detail="Database unavailable.") from None
    raise HTTPException(status_code=503, detail="Database migration required.")
