"""Cypher queries for repositories, graph explorer, search, and node inspection via GraphStore."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.db.graph_store import (
    GraphStore,
    extract_node_labels,
    extract_node_props,
    get_graph_store,
)
from app.models.schemas import (
    ComponentOption,
    GraphEdgeDTO,
    GraphNodeDTO,
    GraphSubgraphResponse,
    NodeDetailResponse,
    RepositorySummary,
)
from app.services.graph_builder import record_to_repository_summary


DEFAULT_EXPLORER_TYPES = ["File", "Class", "Function", "Test", "Dependency"]
ALL_NODE_TYPES = {"Repository", "File", "Module", "Class", "Function", "Import", "Dependency", "Test"}
ALL_EDGE_TYPES = {"CONTAINS", "IMPORTS", "CALLS", "INSTANTIATES", "DEPENDS_ON", "TESTS"}


def _node_label(node: Any) -> str:
    labels = extract_node_labels(node)
    for preferred in ("Repository", "File", "Class", "Function", "Test", "Module", "Dependency", "Import"):
        if preferred in labels:
            return preferred
    return labels[0] if labels else "Unknown"


def _node_display_name(node_type: str, props: dict[str, Any]) -> str:
    if node_type == "File":
        return props.get("path") or props.get("name") or props["id"]
    if node_type == "Import":
        return props.get("module_name") or props.get("raw_statement") or props["id"]
    return props.get("name") or props.get("path") or props["id"]


def list_repositories(client: GraphStore | None = None) -> list[RepositorySummary]:
    db = client or get_graph_store()
    rows = db.run_read(
        """
        MATCH (r:Repository)
        RETURN r
        ORDER BY r.analyzed_at DESC
        """
    )
    return [record_to_repository_summary(extract_node_props(row["r"])) for row in rows]


def get_repository(repo_id: str, client: GraphStore | None = None) -> RepositorySummary | None:
    db = client or get_graph_store()
    rows = db.run_read(
        """
        MATCH (r:Repository {id: $repo_id})
        RETURN r
        LIMIT 1
        """,
        {"repo_id": repo_id},
    )
    if not rows:
        return None
    return record_to_repository_summary(extract_node_props(rows[0]["r"]))


def get_graph_subgraph(
    repo_id: str,
    node_types: list[str] | None = None,
    edge_types: list[str] | None = None,
    search: str | None = None,
    focus_node_id: str | None = None,
    depth: int = 1,
    limit: int = 140,
    client: GraphStore | None = None,
) -> GraphSubgraphResponse:
    """Retrieve a filtered subgraph from Relate/Neo4j for interactive React Flow visualization."""
    db = client or get_graph_store()

    allowed_nodes = [t for t in (node_types or DEFAULT_EXPLORER_TYPES) if t in ALL_NODE_TYPES]
    if not allowed_nodes:
        allowed_nodes = DEFAULT_EXPLORER_TYPES
    allowed_edges = [e for e in (edge_types or list(ALL_EDGE_TYPES)) if e in ALL_EDGE_TYPES]
    if not allowed_edges:
        allowed_edges = list(ALL_EDGE_TYPES)

    counts_row = db.run_read(
        """
        MATCH (n {repo_id: $repo_id})
        WITH count(n) AS child_nodes
        OPTIONAL MATCH (a {repo_id: $repo_id})-[r]->(b {repo_id: $repo_id})
        RETURN child_nodes, count(r) AS total_edges
        """,
        {"repo_id": repo_id},
    )
    total_nodes = int(counts_row[0]["child_nodes"]) if counts_row else 0
    total_edges = int(counts_row[0]["total_edges"]) if counts_row else 0

    search_term = (search or "").strip().lower()

    if focus_node_id:
        safe_depth = max(1, min(3, depth))
        node_records = db.run_read(
            f"""
            MATCH (center {{id: $focus_id}})
            OPTIONAL MATCH (center)-[*1..{safe_depth}]-(nbr)
            WHERE nbr.repo_id = $repo_id
              AND any(lbl IN labels(nbr) WHERE lbl IN $allowed_nodes)
            WITH collect(DISTINCT center) + collect(DISTINCT nbr) AS raw_nodes
            UNWIND raw_nodes AS n
            WITH DISTINCT n
            WHERE n IS NOT NULL
            RETURN n
            LIMIT $limit
            """,
            {
                "focus_id": focus_node_id,
                "repo_id": repo_id,
                "allowed_nodes": allowed_nodes,
                "limit": limit,
            },
        )
        total_matching = len(node_records)
    else:
        match_count_row = db.run_read(
            """
            MATCH (n {repo_id: $repo_id})
            WHERE any(lbl IN labels(n) WHERE lbl IN $allowed_nodes)
              AND (
                $search = ''
                OR toLower(coalesce(n.name, '')) CONTAINS $search
                OR toLower(coalesce(n.path, '')) CONTAINS $search
                OR toLower(coalesce(n.qualified_name, '')) CONTAINS $search
              )
            RETURN count(n) AS cnt
            """,
            {
                "repo_id": repo_id,
                "allowed_nodes": allowed_nodes,
                "search": search_term,
            },
        )
        total_matching = int(match_count_row[0]["cnt"]) if match_count_row else 0

        node_records = db.run_read(
            """
            MATCH (n {repo_id: $repo_id})
            WHERE any(lbl IN labels(n) WHERE lbl IN $allowed_nodes)
              AND (
                $search = ''
                OR toLower(coalesce(n.name, '')) CONTAINS $search
                OR toLower(coalesce(n.path, '')) CONTAINS $search
                OR toLower(coalesce(n.qualified_name, '')) CONTAINS $search
              )
            WITH n,
                 CASE
                   WHEN 'File' IN labels(n) THEN 1
                   WHEN 'Class' IN labels(n) THEN 2
                   WHEN 'Function' IN labels(n) THEN 3
                   WHEN 'Test' IN labels(n) THEN 4
                   WHEN 'Dependency' IN labels(n) THEN 5
                   ELSE 6
                 END AS priority
            ORDER BY priority ASC, coalesce(n.path, n.name, n.id) ASC
            RETURN n
            LIMIT $limit
            """,
            {
                "repo_id": repo_id,
                "allowed_nodes": allowed_nodes,
                "search": search_term,
                "limit": limit,
            },
        )

    nodes: list[GraphNodeDTO] = []
    node_ids: list[str] = []
    seen_node_ids: set[str] = set()
    for rec in node_records:
        raw_node = rec["n"]
        props = extract_node_props(raw_node)
        nid = props["id"]
        if nid in seen_node_ids:
            continue
        seen_node_ids.add(nid)
        ntype = _node_label(raw_node)
        node_ids.append(nid)
        nodes.append(
            GraphNodeDTO(
                id=nid,
                label=_node_display_name(ntype, props),
                node_type=ntype,
                properties=props,
            )
        )

    edges: list[GraphEdgeDTO] = []
    if node_ids:
        edge_records = db.run_read(
            """
            MATCH (a)-[r]->(b)
            WHERE a.id IN $node_ids
              AND b.id IN $node_ids
              AND type(r) IN $allowed_edges
            RETURN a.id AS source, b.id AS target, type(r) AS rel, properties(r) AS props
            LIMIT 600
            """,
            {"node_ids": node_ids, "allowed_edges": allowed_edges},
        )
        for idx, rec in enumerate(edge_records):
            edges.append(
                GraphEdgeDTO(
                    id=f"{rec['source']}->{rec['rel']}->{rec['target']}#{idx}",
                    source=rec["source"],
                    target=rec["target"],
                    relationship=rec["rel"],
                    properties=dict(rec["props"] or {}),
                )
            )

    return GraphSubgraphResponse(
        repo_id=repo_id,
        total_nodes_in_repo=total_nodes,
        total_edges_in_repo=total_edges,
        total_matching_nodes=total_matching,
        applied_limit=limit,
        truncated=total_matching > len(nodes) or len(nodes) >= limit,
        nodes=nodes,
        edges=edges,
    )


def get_node_detail(
    repo_id: str,
    node_id: str,
    client: GraphStore | None = None,
) -> NodeDetailResponse | None:
    """Inspect a single node, its incoming/outgoing relationships, and optional source excerpt."""
    db = client or get_graph_store()
    rows = db.run_read(
        """
        MATCH (n {id: $node_id})
        WHERE n.repo_id = $repo_id OR (n:Repository AND n.id = $repo_id)
        OPTIONAL MATCH (r:Repository {id: $repo_id})
        RETURN n, r.local_path AS repo_local_path
        LIMIT 1
        """,
        {"repo_id": repo_id, "node_id": node_id},
    )
    if not rows:
        return None

    raw_node = rows[0]["n"]
    repo_local_path = rows[0].get("repo_local_path")
    props = extract_node_props(raw_node)
    ntype = _node_label(raw_node)

    incoming_rows = db.run_read(
        """
        MATCH (src)-[rel]->(n {id: $node_id})
        RETURN src.id AS id, labels(src) AS labels,
               coalesce(src.path, src.name, src.module_name, src.id) AS label,
               type(rel) AS relationship, properties(rel) AS rel_props
        LIMIT 80
        """,
        {"node_id": node_id},
    )
    outgoing_rows = db.run_read(
        """
        MATCH (n {id: $node_id})-[rel]->(dst)
        RETURN dst.id AS id, labels(dst) AS labels,
               coalesce(dst.path, dst.name, dst.module_name, dst.id) AS label,
               type(rel) AS relationship, properties(rel) AS rel_props
        LIMIT 80
        """,
        {"node_id": node_id},
    )

    incoming = [
        {
            "id": r["id"],
            "node_type": r["labels"][0] if r["labels"] else "Node",
            "label": r["label"],
            "relationship": r["relationship"],
            "properties": dict(r["rel_props"] or {}),
        }
        for r in incoming_rows
    ]
    outgoing = [
        {
            "id": r["id"],
            "node_type": r["labels"][0] if r["labels"] else "Node",
            "label": r["label"],
            "relationship": r["relationship"],
            "properties": dict(r["rel_props"] or {}),
        }
        for r in outgoing_rows
    ]

    code_excerpt, start_line = _read_code_excerpt(repo_local_path, ntype, props)

    return NodeDetailResponse(
        node=GraphNodeDTO(
            id=props["id"],
            label=_node_display_name(ntype, props),
            node_type=ntype,
            properties=props,
        ),
        incoming=incoming,
        outgoing=outgoing,
        code_excerpt=code_excerpt,
        excerpt_start_line=start_line,
    )


def _read_code_excerpt(
    repo_local_path: str | None,
    node_type: str,
    props: dict[str, Any],
    max_lines: int = 45,
) -> tuple[str | None, int | None]:
    if not repo_local_path:
        return None, None
    rel_file = props.get("path") if node_type == "File" else props.get("file_path")
    if not rel_file:
        return None, None

    base = Path(repo_local_path).resolve()
    target = (base / rel_file).resolve()
    try:
        target.relative_to(base)
    except ValueError:
        return None, None
    if not target.exists() or not target.is_file():
        return None, None

    try:
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return None, None

    start = int(props.get("start_line") or props.get("line") or 1)
    end = int(props.get("end_line") or min(len(lines), start + max_lines - 1))
    start = max(1, start)
    end = min(len(lines), max(start, min(end, start + max_lines - 1)))
    excerpt = "\n".join(lines[start - 1 : end])
    return excerpt, start


def list_selectable_components(
    repo_id: str,
    search: str | None = None,
    client: GraphStore | None = None,
) -> list[ComponentOption]:
    """List Files, Classes, and Functions for Impact Analysis selection."""
    db = client or get_graph_store()
    term = (search or "").strip().lower()
    rows = db.run_read(
        """
        MATCH (n {repo_id: $repo_id})
        WHERE (n:File OR n:Class OR n:Function)
          AND coalesce(n.is_test, false) = false
          AND (
            $search = ''
            OR toLower(coalesce(n.name, '')) CONTAINS $search
            OR toLower(coalesce(n.path, '')) CONTAINS $search
            OR toLower(coalesce(n.qualified_name, '')) CONTAINS $search
          )
        RETURN n, labels(n) AS labels
        ORDER BY
          CASE
            WHEN 'File' IN labels(n) THEN 1
            WHEN 'Class' IN labels(n) THEN 2
            ELSE 3
          END,
          coalesce(n.path, n.file_path, '') ASC,
          coalesce(n.start_line, 0) ASC
        LIMIT 350
        """,
        {"repo_id": repo_id, "search": term},
    )

    options: list[ComponentOption] = []
    for r in rows:
        props = extract_node_props(r["n"])
        labels = r["labels"]
        ntype = "File" if "File" in labels else ("Class" if "Class" in labels else "Function")
        if ntype == "File":
            label = props.get("path", props["name"])
            qname = props.get("path", label)
            fpath = props.get("path", "")
        else:
            label = (
                f"{props['class_name']}.{props['name']}"
                if props.get("class_name")
                else props.get("name", props["id"])
            )
            qname = props.get("qualified_name", label)
            fpath = props.get("file_path", "")

        options.append(
            ComponentOption(
                id=props["id"],
                node_type=ntype,  # type: ignore[arg-type]
                label=label,
                qualified_name=qname,
                file_path=fpath,
                start_line=props.get("start_line"),
                end_line=props.get("end_line"),
                language=props.get("language"),
            )
        )
    return options
