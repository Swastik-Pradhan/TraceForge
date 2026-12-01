"""Optional Neo4j Server (Bolt) driver preserved for compatibility and secondary sync."""

from __future__ import annotations

from typing import Any

from neo4j import Driver, GraphDatabase
from neo4j.exceptions import AuthError, Neo4jError, ServiceUnavailable

from app.core.config import Settings, get_settings
from app.core.logging import logger
from app.db.graph_store import GraphStorageError, SCHEMA_STATEMENTS


class Neo4jConnectionError(GraphStorageError):
    """Raised when Neo4j cannot be reached or authenticated."""


class Neo4jClient:
    """Thread-safe wrapper around the official Neo4j Python Driver."""

    backend_name: str = "neo4j"

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._driver: Driver | None = None
        self._schema_initialized = False

    def connect(self) -> Driver:
        if self._driver is None:
            self._driver = GraphDatabase.driver(
                self._settings.neo4j_uri,
                auth=(self._settings.neo4j_user, self._settings.neo4j_password),
                max_connection_lifetime=1800,
                connection_timeout=3.0,
            )
        return self._driver

    def close(self) -> None:
        if self._driver is not None:
            self._driver.close()
            self._driver = None
            self._schema_initialized = False

    def verify_connectivity(self) -> dict[str, Any]:
        try:
            driver = self.connect()
            driver.verify_connectivity()
            with driver.session(database=self._settings.neo4j_database) as session:
                record = session.run(
                    "CALL dbms.components() YIELD name, versions, edition RETURN name, versions[0] AS version, edition"
                ).single()
                return {
                    "connected": True,
                    "uri": self._settings.neo4j_uri,
                    "database": self._settings.neo4j_database,
                    "server": record["name"] if record else "Neo4j",
                    "version": record["version"] if record else "unknown",
                    "edition": record["edition"] if record else "unknown",
                    "error": None,
                }
        except (ServiceUnavailable, AuthError, Neo4jError, OSError) as exc:
            logger.warning("Neo4j connectivity check failed: %s", exc)
            return {
                "connected": False,
                "uri": self._settings.neo4j_uri,
                "database": self._settings.neo4j_database,
                "server": None,
                "version": None,
                "edition": None,
                "error": str(exc),
            }

    def ensure_schema(self) -> None:
        if self._schema_initialized:
            return
        driver = self.connect()
        try:
            with driver.session(database=self._settings.neo4j_database) as session:
                for stmt in SCHEMA_STATEMENTS:
                    session.run(stmt).consume()
            self._schema_initialized = True
            logger.info("Neo4j schema constraints and indexes verified.")
        except (ServiceUnavailable, AuthError, Neo4jError, OSError) as exc:
            raise Neo4jConnectionError(f"Failed to initialize Neo4j schema: {exc}") from exc

    def run_read(self, query: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        driver = self.connect()
        try:
            with driver.session(database=self._settings.neo4j_database) as session:
                return session.execute_read(
                    lambda tx: [dict(record) for record in tx.run(query, params or {})]
                )
        except (ServiceUnavailable, AuthError, Neo4jError, OSError) as exc:
            raise Neo4jConnectionError(f"Neo4j read error: {exc}") from exc

    def run_write(self, query: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        driver = self.connect()
        try:
            with driver.session(database=self._settings.neo4j_database) as session:
                return session.execute_write(
                    lambda tx: [dict(record) for record in tx.run(query, params or {})]
                )
        except (ServiceUnavailable, AuthError, Neo4jError, OSError) as exc:
            raise Neo4jConnectionError(f"Neo4j write error: {exc}") from exc

    def run_write_batch(
        self, operations: list[tuple[str, dict[str, Any] | None]]
    ) -> list[list[dict[str, Any]]]:
        if not operations:
            return []
        driver = self.connect()
        try:
            with driver.session(database=self._settings.neo4j_database) as session:
                def _tx(tx):
                    outputs = []
                    for query, params in operations:
                        outputs.append([dict(record) for record in tx.run(query, params or {})])
                    return outputs

                return session.execute_write(_tx)
        except (ServiceUnavailable, AuthError, Neo4jError, OSError) as exc:
            raise Neo4jConnectionError(f"Neo4j batch write error: {exc}") from exc


neo4j_client = Neo4jClient()
