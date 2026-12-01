"""Background job orchestration for repository cloning, parsing, and Neo4j graph ingestion."""

from __future__ import annotations

import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from app.core.logging import logger
from app.models.schemas import AnalysisJobStatus
from app.services.git_ingestion import (
    GitIngestionError,
    clone_github_repository,
    stage_sample_repository,
)
from app.services.graph_builder import persist_analysis_to_graph
from app.services.parser.analyzer import analyze_repository


_JOBS_LOCK = threading.Lock()
_JOBS: dict[str, AnalysisJobStatus] = {}
_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="traceforge-ingest")


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _update_job(job_id: str, **updates: object) -> None:
    with _JOBS_LOCK:
        job = _JOBS.get(job_id)
        if not job:
            return
        _JOBS[job_id] = job.model_copy(update=updates)


def get_job(job_id: str) -> AnalysisJobStatus | None:
    with _JOBS_LOCK:
        return _JOBS.get(job_id)


def list_jobs(limit: int = 20) -> list[AnalysisJobStatus]:
    with _JOBS_LOCK:
        items = list(_JOBS.values())
    items.sort(key=lambda j: j.started_at, reverse=True)
    return items[:limit]


def _run_pipeline(
    job_id: str,
    github_url: str | None,
    branch: str | None,
    is_sample: bool,
    sample_name: str,
) -> None:
    try:
        if is_sample:
            _update_job(
                job_id,
                status="cloning",
                stage_label="Staging sample repository",
                progress=20,
                message=f"Loading bundled sample repository '{sample_name}'...",
            )
            repo_meta = stage_sample_repository(sample_name=sample_name)
        else:
            _update_job(
                job_id,
                status="cloning",
                stage_label="Cloning repository",
                progress=20,
                message=f"Shallow-cloning {github_url}...",
            )
            repo_meta = clone_github_repository(github_url=github_url or "", branch=branch)

        _update_job(
            job_id,
            repo_id=repo_meta["repo_id"],
            status="parsing",
            stage_label="Parsing source code",
            progress=50,
            message="Extracting Python AST and JS/TS Tree-sitter symbols, imports, calls, and tests...",
        )
        analysis = analyze_repository(repo_meta=repo_meta, is_sample=is_sample)

        _update_job(
            job_id,
            status="building_graph",
            stage_label="Persisting Relate knowledge graph",
            progress=80,
            message=f"Writing {len(analysis.files)} files and resolved relationships to graph store...",
        )
        summary = persist_analysis_to_graph(analysis)

        _update_job(
            job_id,
            status="completed",
            stage_label="Completed",
            progress=100,
            message=(
                f"Analyzed {summary.file_count} files, {summary.symbol_count} symbols, "
                f"{summary.dependency_count} dependencies, and {summary.test_count} tests."
            ),
            completed_at=_now_iso(),
            repository=summary,
        )
    except (GitIngestionError, Exception) as exc:
        logger.exception("Analysis job %s failed: %s", job_id, exc)
        _update_job(
            job_id,
            status="failed",
            stage_label="Failed",
            progress=100,
            message="Repository analysis failed.",
            completed_at=_now_iso(),
            error=str(exc),
        )


def start_analysis_job(
    github_url: str | None = None,
    branch: str | None = None,
    is_sample: bool = False,
    sample_name: str = "pulse_commerce",
) -> AnalysisJobStatus:
    """Queue a repository analysis job and return its initial status."""
    job_id = f"job_{uuid.uuid4().hex[:10]}"
    initial = AnalysisJobStatus(
        job_id=job_id,
        repo_id="pending",
        status="queued",
        stage_label="Queued",
        progress=5,
        message="Analysis job queued...",
        started_at=_now_iso(),
    )
    with _JOBS_LOCK:
        _JOBS[job_id] = initial

    _EXECUTOR.submit(_run_pipeline, job_id, github_url, branch, is_sample, sample_name)
    return initial
