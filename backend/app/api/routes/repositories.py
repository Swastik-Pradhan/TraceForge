"""Repository ingestion, listing, job polling, and deletion routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from app.core.security import rate_limit_ingest, rate_limit_mutate, require_demo_auth

from app.db.graph_store import get_graph_store
from app.models.schemas import (
    AnalysisJobStatus,
    AnalyzeRepoRequest,
    DeleteRepositoryResponse,
    RepositorySummary,
)
from app.services.analysis_jobs import get_job, list_jobs, start_analysis_job
from app.services.git_ingestion import (
    GitIngestionError,
    cleanup_repository_storage,
    validate_branch_name,
    validate_github_url,
)
from app.services.graph_builder import delete_repository_graph
from app.services.graph_queries import get_repository, list_repositories

router = APIRouter(prefix="/api/repositories", tags=["repositories"])


@router.get("", response_model=list[RepositorySummary])
def get_all_repositories() -> list[RepositorySummary]:
    return list_repositories()


@router.get("/jobs", response_model=list[AnalysisJobStatus])
def get_recent_jobs() -> list[AnalysisJobStatus]:
    return list_jobs(limit=15)


@router.get("/jobs/{job_id}", response_model=AnalysisJobStatus)
def get_analysis_job_status(job_id: str) -> AnalysisJobStatus:
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Job '{job_id}' not found.")
    return job


@router.post(
    "/analyze",
    response_model=AnalysisJobStatus,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_demo_auth), Depends(rate_limit_ingest)],
)
def analyze_github_repository(payload: AnalyzeRepoRequest) -> AnalysisJobStatus:
    try:
        normalized_url, _, _ = validate_github_url(payload.github_url)
        branch = validate_branch_name(payload.branch)
    except GitIngestionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return start_analysis_job(github_url=normalized_url, branch=branch, is_sample=False)


@router.post(
    "/sample",
    response_model=AnalysisJobStatus,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(require_demo_auth), Depends(rate_limit_ingest)],
)
def load_sample_repository() -> AnalysisJobStatus:
    """Ingest the bundled sample repository into Relate for demonstration."""
    return start_analysis_job(is_sample=True, sample_name="pulse_commerce")


@router.get("/{repo_id}", response_model=RepositorySummary)
def get_single_repository(repo_id: str) -> RepositorySummary:
    repo = get_repository(repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository '{repo_id}' not found.")
    return repo


@router.delete(
    "/{repo_id}",
    response_model=DeleteRepositoryResponse,
    dependencies=[Depends(require_demo_auth), Depends(rate_limit_mutate)],
)
def delete_repository(repo_id: str) -> DeleteRepositoryResponse:
    repo = get_repository(repo_id)
    if not repo:
        raise HTTPException(status_code=404, detail=f"Repository '{repo_id}' not found.")

    db = get_graph_store()
    rows = db.run_read(
        "MATCH (r:Repository {id: $repo_id}) RETURN r.local_path AS local_path LIMIT 1",
        {"repo_id": repo_id},
    )
    local_path = rows[0].get("local_path") if rows else None

    delete_repository_graph(repo_id, client=db)
    cleanup = cleanup_repository_storage(repo_id=repo_id, local_path=local_path)

    return DeleteRepositoryResponse(
        repo_id=repo_id,
        graph_deleted=True,
        disk_deleted=bool(cleanup["disk_deleted"]),
        removed_paths=list(cleanup["removed_paths"]),  # type: ignore[arg-type]
        warnings=list(cleanup["warnings"]),  # type: ignore[arg-type]
    )
