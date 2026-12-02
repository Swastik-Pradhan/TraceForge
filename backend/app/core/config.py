"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent

DEPRECATED_GEMINI_PREFIXES = ("gemini-2.5-", "gemini-2.0-", "gemini-1.5-")
DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"


class Settings(BaseSettings):
    """Runtime settings for TRACEFORGE backend."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "TRACEFORGE API"
    app_version: str = "1.0.0"

    # Primary Graph Storage Backend ("relate" by default, "neo4j" optional)
    graph_backend: Literal["relate", "neo4j"] = Field(default="relate")
    relate_db_path: str = Field(
        default=str(BACKEND_DIR / "data" / "graphs" / "traceforge.rl")
    )

    # Optional Secondary / Compatibility Neo4j Server
    neo4j_secondary_enabled: bool = Field(default=False)
    neo4j_uri: str = Field(default="bolt://localhost:7687")
    neo4j_user: str = Field(default="neo4j")
    neo4j_password: str = Field(default="traceforge_dev_password")
    neo4j_database: str = Field(default="neo4j")

    # API / Server
    backend_host: str = Field(default="0.0.0.0")
    backend_port: int = Field(default=8000)
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
    )
    cors_origin_regex: str = Field(default="")

    # Public Demo Access & Per-IP Rate Limiting
    # Leave DEMO_ACCESS_TOKEN empty (and DEMO_AUTH_REQUIRED=false) for frictionless local dev.
    demo_access_token: str = Field(default="")
    demo_auth_required: bool = Field(default=False)
    rate_limit_enabled: bool = Field(default=True)
    rate_limit_ingest_per_min: int = Field(default=6, ge=1, le=200)
    rate_limit_mutate_per_min: int = Field(default=20, ge=1, le=500)
    rate_limit_ai_per_min: int = Field(default=20, ge=1, le=500)
    trust_proxy_headers: bool = Field(default=False)

    # Repository Ingestion & Limits
    repos_storage_dir: str = Field(default=str(BACKEND_DIR / "data" / "repos"))
    sample_repos_dir: str = Field(default=str(ROOT_DIR / "sample_repos"))
    max_repo_size_mb: int = Field(default=150, ge=1, le=1000)
    max_files_per_repo: int = Field(default=1500, ge=10, le=10000)
    max_file_bytes: int = Field(default=512_000)
    git_clone_timeout_seconds: int = Field(default=120, ge=10, le=600)

    # AI / LLM Provider (Optional - core graph features work without an API key)
    # Supported providers: none | openai_compatible | gemini
    llm_provider: Literal["none", "openai_compatible", "gemini"] = Field(default="none")
    llm_api_key: str = Field(default="")
    llm_model: str = Field(default="")
    llm_base_url: str = Field(default="https://api.openai.com/v1")
    llm_timeout_seconds: float = Field(default=30.0, ge=5.0, le=120.0)
    llm_max_context_chars: int = Field(default=16000, ge=2000, le=64000)

    @property
    def effective_llm_model(self) -> str:
        raw = self.llm_model.strip()
        if self.llm_provider == "gemini":
            if not raw or raw.startswith(DEPRECATED_GEMINI_PREFIXES):
                return DEFAULT_GEMINI_MODEL
            return raw
        if self.llm_provider == "openai_compatible":
            return raw or DEFAULT_OPENAI_MODEL
        return raw or "none"

    @property
    def demo_auth_enabled(self) -> bool:
        return self.demo_auth_required or bool(self.demo_access_token.strip())

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def repos_path(self) -> Path:
        return Path(self.repos_storage_dir).resolve()

    @property
    def sample_repos_path(self) -> Path:
        return Path(self.sample_repos_dir).resolve()

    @property
    def relate_path(self) -> Path:
        p = Path(self.relate_db_path)
        if not p.is_absolute():
            p = (BACKEND_DIR / p).resolve()
        return p.resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()
