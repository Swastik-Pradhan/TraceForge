"""Pydantic v2 request, response, and domain schemas for TRACEFORGE."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator


NodeType = Literal[
    "Repository",
    "File",
    "Module",
    "Class",
    "Function",
    "Import",
    "Dependency",
    "Test",
]

EdgeType = Literal[
    "CONTAINS",
    "IMPORTS",
    "CALLS",
    "INSTANTIATES",
    "DEPENDS_ON",
    "TESTS",
]


class AnalyzeRepoRequest(BaseModel):
    """Request to clone and analyze a public GitHub repository."""

    github_url: str = Field(..., min_length=10, max_length=300)
    branch: str | None = Field(default=None, max_length=120)

    @field_validator("github_url")
    @classmethod
    def strip_url(cls, v: str) -> str:
        return v.strip()

    @field_validator("branch")
    @classmethod
    def strip_branch(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned or None


class RepositorySummary(BaseModel):
    """Repository metadata and Neo4j-backed summary metrics."""

    id: str
    name: str
    owner: str
    url: str
    branch: str
    status: str
    is_sample: bool = False
    analyzed_at: str
    file_count: int = 0
    class_count: int = 0
    function_count: int = 0
    symbol_count: int = 0
    dependency_count: int = 0
    test_count: int = 0
    edge_count: int = 0
    languages: dict[str, int] = Field(default_factory=dict)
    unsupported_files: int = 0
    parse_errors: int = 0
    warnings: list[str] = Field(default_factory=list)


class AnalysisJobStatus(BaseModel):
    """Live progress payload for repository analysis."""

    job_id: str
    repo_id: str
    status: Literal["queued", "cloning", "parsing", "building_graph", "completed", "failed"]
    stage_label: str
    progress: int = Field(ge=0, le=100)
    message: str
    started_at: str
    completed_at: str | None = None
    error: str | None = None
    repository: RepositorySummary | None = None


class GraphNodeDTO(BaseModel):
    """Graph node returned to the frontend explorer."""

    id: str
    label: str
    node_type: str
    properties: dict[str, Any] = Field(default_factory=dict)


class GraphEdgeDTO(BaseModel):
    """Graph relationship returned to the frontend explorer."""

    id: str
    source: str
    target: str
    relationship: str
    properties: dict[str, Any] = Field(default_factory=dict)


class GraphSubgraphResponse(BaseModel):
    """Subgraph payload for React Flow visualization."""

    repo_id: str
    total_nodes_in_repo: int
    total_edges_in_repo: int
    total_matching_nodes: int = 0
    applied_limit: int = 140
    truncated: bool = False
    nodes: list[GraphNodeDTO]
    edges: list[GraphEdgeDTO]


class NodeDetailResponse(BaseModel):
    """Detailed node inspection including neighbors and code excerpt."""

    node: GraphNodeDTO
    incoming: list[dict[str, Any]] = Field(default_factory=list)
    outgoing: list[dict[str, Any]] = Field(default_factory=list)
    code_excerpt: str | None = None
    excerpt_start_line: int | None = None


class ComponentOption(BaseModel):
    """Selectable component (File, Class, Function) for Impact Analysis."""

    id: str
    node_type: Literal["File", "Class", "Function"]
    label: str
    qualified_name: str
    file_path: str
    start_line: int | None = None
    end_line: int | None = None
    language: str | None = None


class ImpactAnalysisRequest(BaseModel):
    """Request to run Neo4j-backed change impact analysis."""

    component_id: str = Field(..., min_length=1, max_length=512)
    proposed_change: str = Field(..., min_length=3, max_length=2000)
    max_depth: int = Field(default=4, ge=1, le=6)


class DependencyPathItem(BaseModel):
    """Concrete traversal path extracted from Neo4j."""

    nodes: list[dict[str, Any]]
    relationships: list[str]
    hop_count: int


class ImpactedItem(BaseModel):
    """A component affected by changing the target component."""

    id: str
    name: str
    node_type: str
    file_path: str
    start_line: int | None = None
    hop_distance: int
    impact_kind: Literal["direct", "indirect"]
    confidence: Literal["confirmed_graph", "heuristic_estimate"]
    relationship_chain: list[str] = Field(default_factory=list)
    evidence_path: list[dict[str, Any]] = Field(default_factory=list)
    reason: str


class TestRecommendationItem(BaseModel):
    """Existing test or recommended test for the impacted components."""

    id: str | None = None
    name: str
    file_path: str
    kind: Literal["existing_test", "suggested_test"]
    framework: str | None = None
    confidence: Literal["confirmed_graph", "heuristic_estimate", "ai_estimate"]
    target_component: str
    reason: str
    path_summary: str | None = None


class UntestedComponentItem(BaseModel):
    """Affected component without identifiable test coverage in the graph."""

    id: str
    name: str
    node_type: str
    file_path: str
    impact_kind: Literal["direct", "indirect"]
    reason: str


class AIChangeAssessment(BaseModel):
    """Structured AI-assisted (or deterministic fallback) change impact synthesis."""

    mode: Literal["llm_grounded", "deterministic_fallback"]
    provider: str
    model: str | None = None
    summary: str
    failure_scenarios: list[str] = Field(default_factory=list)
    prioritized_tests: list[str] = Field(default_factory=list)
    manual_review_areas: list[str] = Field(default_factory=list)
    supporting_evidence: list[str] = Field(default_factory=list)
    notice: str
    limitations: str | None = None


class ImpactAnalysisResponse(BaseModel):
    """Structured Change Impact Analysis report grounded in Relate/Neo4j."""

    repo_id: str
    target_component: ComponentOption
    proposed_change: str
    risk_level: Literal["low", "medium", "high", "critical"]
    risk_explanation: str = ""
    summary: str
    confirmed_notice: str
    estimate_notice: str
    metrics: dict[str, int]
    direct_impacts: list[ImpactedItem]
    indirect_impacts: list[ImpactedItem]
    existing_tests: list[TestRecommendationItem]
    suggested_tests: list[TestRecommendationItem]
    untested_components: list[UntestedComponentItem]
    dependency_paths: list[DependencyPathItem]
    ai_change_assessment: str | None = None
    ai_assessment: AIChangeAssessment | None = None


class ConversationTurnInput(BaseModel):
    """Bounded prior chat turn scoped to the active repository."""

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=2000)


class InvestigateRequest(BaseModel):
    """Natural-language question about an analyzed repository."""

    question: str = Field(..., min_length=2, max_length=2000)
    focus_node_id: str | None = Field(default=None, max_length=512)
    history: list[ConversationTurnInput] = Field(default_factory=list, max_length=12)


class EvidenceReference(BaseModel):
    """Verified graph entity or code excerpt supporting an answer."""

    node_id: str
    node_type: str
    name: str
    file_path: str | None = None
    line: int | None = None
    relationship_summary: str | None = None
    snippet: str | None = None


class InvestigateResponse(BaseModel):
    """Graph-grounded AI investigation response."""

    repo_id: str
    question: str
    answer: str
    mode: Literal["llm_grounded", "deterministic_graph_fallback"]
    provider: str
    model: str | None = None
    evidence: list[EvidenceReference]
    graph_paths: list[str] = Field(default_factory=list)
    limitations: str | None = None
    fallback_reason: str | None = None
    cached: bool = False
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class DeleteRepositoryResponse(BaseModel):
    """Result of deleting a repository graph and its managed disk cache."""

    repo_id: str
    graph_deleted: bool
    disk_deleted: bool
    removed_paths: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class HealthResponse(BaseModel):
    """System health check response."""

    status: Literal["ok", "degraded"]
    app: str
    version: str
    graph_backend: str
    relate: dict[str, Any]
    neo4j: dict[str, Any]
    neo4j_secondary_enabled: bool = False
    llm_configured: bool
    llm_provider: str
    llm_model: str = "none"
    demo_auth_required: bool = False
    rate_limit_enabled: bool = True


class SettingsStatusResponse(BaseModel):
    """Safe, secret-free runtime configuration view."""

    graph_backend: str
    relate_connected: bool
    relate_version: str | None = None
    relate_db_path: str
    relate_persistent: bool = True
    relate_size_bytes: int = 0
    relate_node_count: int = 0
    relate_error: str | None = None
    neo4j_secondary_enabled: bool = False
    neo4j_uri: str
    neo4j_database: str
    neo4j_connected: bool
    neo4j_version: str | None = None
    neo4j_edition: str | None = None
    neo4j_error: str | None = None
    llm_provider: str
    llm_model: str
    llm_api_key_configured: bool
    demo_auth_required: bool = False
    rate_limit_enabled: bool = True
    rate_limit_ingest_per_min: int = 6
    rate_limit_ai_per_min: int = 20
    supported_languages: list[str]
    max_repo_size_mb: int
    max_files_per_repo: int
