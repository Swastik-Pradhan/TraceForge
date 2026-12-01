"""Settings & diagnostics endpoint (never exposes secrets)."""

from pathlib import Path

from fastapi import APIRouter

from app.core.config import get_settings
from app.db.neo4j_client import neo4j_client
from app.db.relate_client import relate_client
from app.models.schemas import SettingsStatusResponse

router = APIRouter(prefix="/api", tags=["settings"])


@router.get("/settings", response_model=SettingsStatusResponse)
def get_settings_status() -> SettingsStatusResponse:
    settings = get_settings()
    relate_info = relate_client.verify_connectivity()

    check_neo4j = settings.graph_backend == "neo4j" or settings.neo4j_secondary_enabled
    if check_neo4j:
        neo4j_info = neo4j_client.verify_connectivity()
    else:
        neo4j_info = {
            "connected": False,
            "version": None,
            "edition": None,
            "error": None,
        }

    raw_db = str(relate_info.get("db_path", settings.relate_path))
    safe_db = raw_db if raw_db == ":memory:" else Path(raw_db).name

    return SettingsStatusResponse(
        graph_backend=settings.graph_backend,
        relate_connected=bool(relate_info["connected"]),
        relate_version=relate_info.get("version"),
        relate_db_path=safe_db,
        relate_persistent=bool(relate_info.get("persistent", True)),
        relate_size_bytes=int(relate_info.get("size_bytes", 0)),
        relate_node_count=int(relate_info.get("node_count", 0)),
        relate_error=relate_info.get("error"),
        neo4j_secondary_enabled=settings.neo4j_secondary_enabled,
        neo4j_uri=settings.neo4j_uri,
        neo4j_database=settings.neo4j_database,
        neo4j_connected=bool(neo4j_info["connected"]),
        neo4j_version=neo4j_info.get("version"),
        neo4j_edition=neo4j_info.get("edition"),
        neo4j_error=neo4j_info.get("error"),
        llm_provider=settings.llm_provider,
        llm_model=settings.effective_llm_model,
        llm_api_key_configured=bool(settings.llm_api_key.strip()),
        demo_auth_required=settings.demo_auth_enabled,
        rate_limit_enabled=settings.rate_limit_enabled,
        rate_limit_ingest_per_min=settings.rate_limit_ingest_per_min,
        rate_limit_ai_per_min=settings.rate_limit_ai_per_min,
        supported_languages=["Python (.py)", "JavaScript (.js, .jsx, .mjs)", "TypeScript (.ts, .tsx)"],
        max_repo_size_mb=settings.max_repo_size_mb,
        max_files_per_repo=settings.max_files_per_repo,
    )
