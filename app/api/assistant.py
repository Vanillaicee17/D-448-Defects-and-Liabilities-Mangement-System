from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core.auth import get_current_user
from app.db.dependency import get_db
from app.services.query_assistant import AssistantUnavailable, QueryAssistant
from app.services.query_tools import ToolError

router = APIRouter(prefix="/assistant", tags=["Assistant"])


class QueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=3, max_length=500)


@lru_cache(maxsize=1)
def get_assistant() -> QueryAssistant:
    return QueryAssistant()


@router.post("/query")
async def query(
    body: QueryRequest,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
    assistant: QueryAssistant = Depends(get_assistant),
):
    """Ask a question in natural language; it's mapped to one read-only, permission-scoped query."""
    try:
        return await run_in_threadpool(assistant.answer, db, user, body.question)
    except ToolError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    except AssistantUnavailable:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Assistant is unavailable")
