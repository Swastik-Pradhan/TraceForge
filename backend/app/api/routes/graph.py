"""Knowledge Graph Explorer routes backed by Neo4j Cypher queries."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from app.models.schemas import GraphSubgraphResponse, NodeDetailResponse
from app.services.graph_queries import get_graph_subgraph, get_node_detail, get_repository

router = APIRouter(prefix="/api/graph", tags=["graph"])


@router.get("/{repo_id}", response_model=GraphSubgraphResponse)
def fetch_repository_graph(
    repo_id: str,
    node_types: str | None = Query(default=None, description="Comma-separated node labels"),
    edge_types: str | None = Query(default=None, description="Comma-separated relationship types"),
    search: str | None = Query(default=None, max_length=200),
    focus_node_id: str | None = Query(default=None, max_length=512),
    depth: int = Query(default=1, ge=1, le=3),
    limit: int = Query(default=140, ge=10, le=350),
) -> GraphSubgraphResponse:
    if not get_repository(repo_id):
        raise HTTPException(status_code=404, detail=f"Repository '{repo_id}' not found.")

    parsed_nodes = [n.strip() for n in node_types.split(",") if n.strip()] if node_types else None
    parsed_edges = [e.strip() for e in edge_types.split(",") if e.strip()] if edge_types else None
    return get_graph_subgraph(
        repo_id=repo_id,
        node_types=parsed_nodes,
        edge_types=parsed_edges,
        search=search,
        focus_node_id=focus_node_id,
        depth=depth,
        limit=limit,
    )


@router.get("/{repo_id}/node", response_model=NodeDetailResponse)
def fetch_node_detail(
    repo_id: str,
    node_id: str = Query(..., min_length=1, max_length=512),
) -> NodeDetailResponse:
    if not get_repository(repo_id):
        raise HTTPException(status_code=404, detail=f"Repository '{repo_id}' not found.")

    detail = get_node_detail(repo_id=repo_id, node_id=node_id)
    if not detail:
        raise HTTPException(status_code=404, detail=f"Node '{node_id}' not found.")
    return detail
