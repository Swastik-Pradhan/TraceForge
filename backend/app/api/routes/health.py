"""Health check endpoint verifying live Relate (primary) and optional Neo4j Server connectivity."""

from pathlib import Path

from fastapi import APIRouter

from app.core.config import get_settings
from app.db.neo4j_client import neo4j_client
from app.db.relate_client import relate_client
from app.models.schemas import HealthResponse

router = APIRouter(tags=["health"])


def _safe_db_label(raw_path: object) -> str:
    text = str(raw_path or "traceforge.rl")
    return text if text == ":memory:" else Path(text).name


@router.get("/")
def service_root() -> dict[str, str]:
    """Friendly root endpoint for platform probes and direct browser visits."""
    return {
        "service": "TRACEFORGE API",
        "status": "ok",
        "health": "/api/health",
        "docs": "/docs",
    }


@router.get("/api/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    settings = get_settings()
    relate_status = dict(relate_client.verify_connectivity())
    if "db_path" in relate_status:
        relate_status["db_path"] = _safe_db_label(relate_status["db_path"])

    check_neo4j = settings.graph_backend == "neo4j" or settings.neo4j_secondary_enabled
    if check_neo4j:
        neo4j_status = neo4j_client.verify_connectivity()
    else:
        neo4j_status = {
            "connected": False,
            "uri": settings.neo4j_uri,
            "database": settings.neo4j_database,
            "server": None,
            "version": None,
            "edition": None,
            "error": "Secondary Neo4j Server disabled (Relate primary active).",
        }

    primary_ok = (
        bool(relate_status["connected"])
        if settings.graph_backend == "relate"
        else bool(neo4j_status["connected"])
    )
    llm_configured = settings.llm_provider != "none" and bool(settings.llm_api_key.strip())

    return HealthResponse(
        status="ok" if primary_ok else "degraded",
        app=settings.app_name,
        version=settings.app_version,
        graph_backend=settings.graph_backend,
        relate=relate_status,
        neo4j=neo4j_status,
        neo4j_secondary_enabled=settings.neo4j_secondary_enabled,
        llm_configured=llm_configured,
        llm_provider=settings.llm_provider,
        llm_model=settings.effective_llm_model if llm_configured else "none",
        demo_auth_required=settings.demo_auth_enabled,
        rate_limit_enabled=settings.rate_limit_enabled,
    )
