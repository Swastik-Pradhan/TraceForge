"""Graph storage abstraction supporting Relate by Neo4j (primary) and Neo4j Server (optional)."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from app.core.config import Settings, get_settings


class GraphStorageError(RuntimeError):
    """Raised when the configured graph backend cannot be reached or fails a query."""


SCHEMA_STATEMENTS: tuple[str, ...] = (
    "CREATE CONSTRAINT repo_id_unique IF NOT EXISTS FOR (r:Repository) REQUIRE r.id IS UNIQUE",
    "CREATE CONSTRAINT file_id_unique IF NOT EXISTS FOR (f:File) REQUIRE f.id IS UNIQUE",
    "CREATE CONSTRAINT module_id_unique IF NOT EXISTS FOR (m:Module) REQUIRE m.id IS UNIQUE",
    "CREATE CONSTRAINT class_id_unique IF NOT EXISTS FOR (c:Class) REQUIRE c.id IS UNIQUE",
    "CREATE CONSTRAINT func_id_unique IF NOT EXISTS FOR (fn:Function) REQUIRE fn.id IS UNIQUE",
    "CREATE CONSTRAINT import_id_unique IF NOT EXISTS FOR (i:Import) REQUIRE i.id IS UNIQUE",
    "CREATE CONSTRAINT dep_id_unique IF NOT EXISTS FOR (d:Dependency) REQUIRE d.id IS UNIQUE",
    "CREATE CONSTRAINT test_id_unique IF NOT EXISTS FOR (t:Test) REQUIRE t.id IS UNIQUE",
    "CREATE INDEX file_repo_idx IF NOT EXISTS FOR (f:File) ON (f.repo_id)",
    "CREATE INDEX func_repo_idx IF NOT EXISTS FOR (fn:Function) ON (fn.repo_id)",
    "CREATE INDEX class_repo_idx IF NOT EXISTS FOR (c:Class) ON (c.repo_id)",
    "CREATE INDEX test_repo_idx IF NOT EXISTS FOR (t:Test) ON (t.repo_id)",
    "CREATE INDEX module_repo_idx IF NOT EXISTS FOR (m:Module) ON (m.repo_id)",
    "CREATE INDEX dep_repo_idx IF NOT EXISTS FOR (d:Dependency) ON (d.repo_id)",
)


def extract_node_props(node: Any) -> dict[str, Any]:
    """Normalize a Relate Node, Neo4j Node, or mapping into a plain dict."""
    if isinstance(node, dict):
        return dict(node)
    if hasattr(node, "properties"):
        return dict(node.properties)
    return dict(node)


def extract_node_labels(node: Any) -> list[str]:
    """Extract label names from a Relate Node or Neo4j Node."""
    if hasattr(node, "labels"):
        return list(node.labels)
    return []


@runtime_checkable
class GraphStore(Protocol):
    """Unified Cypher graph backend contract."""

    backend_name: str

    def verify_connectivity(self) -> dict[str, Any]: ...

    def ensure_schema(self) -> None: ...

    def run_read(self, query: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]: ...

    def run_write(self, query: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]: ...

    def run_write_batch(
        self, operations: list[tuple[str, dict[str, Any] | None]]
    ) -> list[list[dict[str, Any]]]: ...

    def close(self) -> None: ...


def get_graph_store(settings: Settings | None = None) -> GraphStore:
    """Return the active GraphStore implementation configured by GRAPH_BACKEND."""
    cfg = settings or get_settings()
    if cfg.graph_backend == "neo4j":
        from app.db.neo4j_client import neo4j_client

        return neo4j_client

    from app.db.relate_client import relate_client

    return relate_client
