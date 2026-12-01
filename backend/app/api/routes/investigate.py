"""AI-assisted graph-grounded repository investigation route."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from app.core.security import rate_limit_ai, require_demo_auth
from app.models.schemas import InvestigateRequest, InvestigateResponse
from app.services.ai_investigator import investigate_repository
from app.services.graph_queries import get_repository

router = APIRouter(prefix="/api/investigate", tags=["investigate"])


@router.post(
    "/{repo_id}",
    response_model=InvestigateResponse,
    dependencies=[Depends(require_demo_auth), Depends(rate_limit_ai)],
)
def ask_repository_question(
    repo_id: str,
    payload: InvestigateRequest,
) -> InvestigateResponse:
    if not get_repository(repo_id):
        raise HTTPException(status_code=404, detail=f"Repository '{repo_id}' not found.")

    return investigate_repository(
        repo_id=repo_id,
        question=payload.question,
        focus_node_id=payload.focus_node_id,
        history=payload.history,
    )
