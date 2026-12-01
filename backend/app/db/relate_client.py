"""Thread-safe, persistent Relate by Neo4j (relate-db) graph store."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any

import relate

from app.core.config import Settings, get_settings
from app.core.logging import logger
from app.db.graph_store import GraphStorageError, SCHEMA_STATEMENTS


_LOCKS_GUARD = threading.Lock()
_PATH_LOCKS: dict[str, threading.RLock] = {}


def _lock_for_path(db_path: str) -> threading.RLock:
    key = db_path if db_path == ":memory:" else str(Path(db_path).resolve())
    with _LOCKS_GUARD:
        lock = _PATH_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _PATH_LOCKS[key] = lock
        return lock


class RelateGraphClient:
    """Embedded persistent Relate graph store honoring Relate thread & single-writer rules.

    Relate connections belong strictly to the thread that opened them, and file-backed
    stores hold an exclusive lock while open for writing. Each operation acquires a
    per-store RLock, opens a connection on the current thread, executes inside an
    explicit transaction (or read cursor), flushes/closes deterministically, and releases
    the lock.
    """

    backend_name: str = "relate"

    def __init__(
        self,
        db_path: str | Path | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        if db_path is not None:
            self._db_path = str(Path(db_path).resolve()) if str(db_path) != ":memory:" else ":memory:"
        else:
            self._db_path = str(self._settings.relate_path)
        self._schema_initialized = False

    @property
    def db_path(self) -> str:
        return self._db_path

    def _prepare_parent_dir(self) -> None:
        if self._db_path != ":memory:":
            Path(self._db_path).parent.mkdir(parents=True, exist_ok=True)

    def _open_connection(self) -> relate.Connection:
        self._prepare_parent_dir()
        return relate.connect(self._db_path)

    def verify_connectivity(self) -> dict[str, Any]:
        """Verify Relate is importable, persistent store opens, and a Cypher query succeeds."""
        lock = _lock_for_path(self._db_path)
        try:
            with lock:
                conn = self._open_connection()
                try:
                    cur = conn.execute("MATCH (n) RETURN count(n) AS node_count")
                    row = cur.single()
                    node_count = int(row["node_count"]) if row else 0
                finally:
                    conn.close()

            path_obj = Path(self._db_path)
            exists_on_disk = self._db_path != ":memory:" and path_obj.exists()
            size_bytes = path_obj.stat().st_size if exists_on_disk else 0

            return {
                "connected": True,
                "engine": "Relate by Neo4j",
                "version": getattr(relate, "__version__", "unknown"),
                "db_path": self._db_path,
                "persistent": self._db_path != ":memory:",
                "exists_on_disk": exists_on_disk,
                "size_bytes": size_bytes,
                "node_count": node_count,
                "error": None,
            }
        except Exception as exc:
            logger.warning("Relate connectivity check failed (%s): %s", self._db_path, exc)
            return {
                "connected": False,
                "engine": "Relate by Neo4j",
                "version": getattr(relate, "__version__", "unknown"),
                "db_path": self._db_path,
                "persistent": self._db_path != ":memory:",
                "exists_on_disk": False,
                "size_bytes": 0,
                "node_count": 0,
                "error": str(exc),
            }

    def ensure_schema(self) -> None:
        """Create uniqueness constraints and repo_id indexes in Relate."""
        if self._schema_initialized:
            return
        lock = _lock_for_path(self._db_path)
        try:
            with lock:
                if self._schema_initialized:
                    return
                conn = self._open_connection()
                try:
                    conn.autocommit = False
                    for stmt in SCHEMA_STATEMENTS:
                        conn.execute(stmt)
                    conn.commit()
                    conn.flush()
                    self._schema_initialized = True
                    logger.info("Relate schema constraints and indexes verified at %s", self._db_path)
                except Exception:
                    try:
                        conn.rollback()
                    except Exception:
                        pass
                    raise
                finally:
                    conn.close()
        except Exception as exc:
            raise GraphStorageError(f"Failed to initialize Relate schema: {exc}") from exc

    def run_read(self, query: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """Execute a read Cypher query on a thread-local Relate connection."""
        lock = _lock_for_path(self._db_path)
        try:
            with lock:
                conn = self._open_connection()
                try:
                    cur = conn.execute(query, params or {})
                    return [dict(record) for record in cur.fetchall()]
                finally:
                    conn.close()
        except Exception as exc:
            raise GraphStorageError(f"Relate read error: {exc}") from exc

    def run_write(self, query: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        """Execute a single write Cypher query atomically and flush to disk."""
        results = self.run_write_batch([(query, params or {})])
        return results[0] if results else []

    def run_write_batch(
        self, operations: list[tuple[str, dict[str, Any] | None]]
    ) -> list[list[dict[str, Any]]]:
        """Execute an ordered batch of write Cypher queries inside one Relate transaction."""
        if not operations:
            return []

        lock = _lock_for_path(self._db_path)
        last_exc: Exception | None = None

        for attempt in range(3):
            try:
                with lock:
                    conn = self._open_connection()
                    outputs: list[list[dict[str, Any]]] = []
                    try:
                        conn.autocommit = False
                        for query, params in operations:
                            cur = conn.execute(query, params or {})
                            rows = [dict(record) for record in cur.fetchall()] if cur.columns else []
                            outputs.append(rows)
                        conn.commit()
                        conn.flush()
                        return outputs
                    except Exception:
                        try:
                            conn.rollback()
                        except Exception:
                            pass
                        raise
                    finally:
                        conn.close()
            except relate.OperationalError as exc:
                last_exc = exc
                if getattr(exc, "retryable", False) or "locked" in str(exc).lower():
                    time.sleep(0.05 * (attempt + 1))
                    continue
                raise GraphStorageError(f"Relate write error: {exc}") from exc
            except Exception as exc:
                raise GraphStorageError(f"Relate write error: {exc}") from exc

        raise GraphStorageError(f"Relate write failed after retries: {last_exc}")

    def close(self) -> None:
        """No long-lived open handles are retained across requests."""
        self._schema_initialized = False


relate_client = RelateGraphClient()
