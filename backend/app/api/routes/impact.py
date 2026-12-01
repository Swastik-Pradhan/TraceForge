"""Change Impact Analysis and component selection routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import rate_limit_ai, require_demo_auth
from app.models.schemas import ComponentOption, ImpactAnalysisRequest, ImpactAnalysisResponse
from app.services.graph_queries import get_repository, list_selectable_components
from app.services.impact_analyzer import analyze_change_impact

router = APIRouter(prefix="/api/impact", tags=["impact"])


@router.get("/{repo_id}/components", response_model=list[ComponentOption])
def fetch_impact_components(
    repo_id: str,
    search: str | None = Query(default=None, max_length=200),
) -> list[ComponentOption]:
    if not get_repository(repo_id):
        raise HTTPException(status_code=404, detail=f"Repository '{repo_id}' not found.")
    return list_selectable_components(repo_id=repo_id, search=search)


@router.post(
    "/{repo_id}/analyze",
    response_model=ImpactAnalysisResponse,
    dependencies=[Depends(require_demo_auth), Depends(rate_limit_ai)],
)
def run_impact_analysis(
    repo_id: str,
    payload: ImpactAnalysisRequest,
) -> ImpactAnalysisResponse:
    if not get_repository(repo_id):
        raise HTTPException(status_code=404, detail=f"Repository '{repo_id}' not found.")

    report = analyze_change_impact(
        repo_id=repo_id,
        component_id=payload.component_id,
        proposed_change=payload.proposed_change,
        max_depth=payload.max_depth,
    )
    if not report:
        raise HTTPException(
            status_code=404,
            detail=f"Target component '{payload.component_id}' not found in repository '{repo_id}'.",
        )
    return report
