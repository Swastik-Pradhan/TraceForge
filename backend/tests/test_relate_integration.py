"""Real persistent integration tests against Relate by Neo4j (relate-db)."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from app.core.config import Settings
from app.db.relate_client import RelateGraphClient
from app.services.ai_investigator import investigate_repository
from app.services.git_ingestion import stage_sample_repository
from app.services.graph_builder import delete_repository_graph, persist_analysis_to_graph
from app.services.graph_queries import (
    get_graph_subgraph,
    get_node_detail,
    get_repository,
    list_repositories,
    list_selectable_components,
)
from app.services.impact_analyzer import analyze_change_impact
from app.services.parser.analyzer import analyze_repository


def test_relate_import_schema_and_basic_cypher(tmp_path: Path):
    import relate

    assert relate.__version__ == "1.5.0"
    db_file = tmp_path / "basic.rl"
    client = RelateGraphClient(db_path=db_file)

    health = client.verify_connectivity()
    assert health["connected"] is True
    assert health["persistent"] is True
    assert health["version"] == "1.5.0"

    client.ensure_schema()
    client.run_write(
        "CREATE (r:Repository {id: $id, name: $name})",
        {"id": "r1", "name": "test_repo"},
    )
    rows = client.run_read("MATCH (r:Repository {id: $id}) RETURN r.name AS name", {"id": "r1"})
    assert rows == [{"name": "test_repo"}]
    assert db_file.exists()


def test_relate_full_pipeline_and_persistence_across_reopen(tmp_path: Path):
    db_file = tmp_path / "traceforge_persist.rl"
    client1 = RelateGraphClient(db_path=db_file)
    client1.ensure_schema()

    # 1. Parse real sample repository and persist via Relate
    meta = stage_sample_repository("pulse_commerce")
    analysis = analyze_repository(meta, is_sample=True)
    summary = persist_analysis_to_graph(analysis, client=client1)

    assert summary.file_count == 11
    assert summary.symbol_count >= 18
    assert summary.test_count >= 6
    assert summary.edge_count > 50

    # Re-analyze idempotency check: counts must remain identical (no duplicates)
    summary_again = persist_analysis_to_graph(analysis, client=client1)
    assert summary_again.file_count == summary.file_count
    assert summary_again.edge_count == summary.edge_count
    client1.close()

    # 2. Reopen persistent .rl store using a brand new client instance
    client2 = RelateGraphClient(db_path=db_file)
    repos = list_repositories(client=client2)
    assert len(repos) == 1
    repo_id = repos[0].id
    assert get_repository(repo_id, client=client2) is not None

    # 3. Verify all core node labels and relationship types exist in Relate
    label_counts = client2.run_read(
        """
        MATCH (n)
        RETURN labels(n)[0] AS label, count(n) AS cnt
        """
    )
    present_labels = {r["label"] for r in label_counts}
    for expected in ("Repository", "File", "Class", "Function", "Import", "Module", "Dependency", "Test"):
        assert expected in present_labels

    rel_counts = client2.run_read(
        """
        MATCH ()-[r]->()
        RETURN type(r) AS rel, count(r) AS cnt
        """
    )
    present_rels = {r["rel"] for r in rel_counts}
    for expected_rel in ("CONTAINS", "IMPORTS", "CALLS", "DEPENDS_ON", "TESTS"):
        assert expected_rel in present_rels

    # 4. Graph Explorer queries & Node Detail inspection
    subgraph = get_graph_subgraph(repo_id=repo_id, client=client2)
    assert len(subgraph.nodes) > 15
    assert len(subgraph.edges) > 20

    tax_fn = next(
        c for c in list_selectable_components(repo_id, search="calculate_tax", client=client2)
        if c.node_type == "Function"
    )
    detail = get_node_detail(repo_id=repo_id, node_id=tax_fn.id, client=client2)
    assert detail is not None
    assert detail.code_excerpt is not None
    assert "calculate_tax" in detail.code_excerpt
    assert len(detail.incoming) >= 1

    # 5. Multi-hop Impact Analysis directly on Relate
    impact = analyze_change_impact(
        repo_id=repo_id,
        component_id=tax_fn.id,
        proposed_change="Change calculate_tax signature to accept TaxContext",
        max_depth=4,
        client=client2,
    )
    assert impact is not None
    assert impact.metrics["direct_affected"] >= 2
    assert impact.metrics["indirect_affected"] >= 1
    assert impact.metrics["existing_tests"] >= 1
    assert any(p.hop_count >= 2 for p in impact.dependency_paths)

    # 6. AI Investigation grounded in Relate graph context
    inv = investigate_repository(
        repo_id=repo_id,
        question="How is CheckoutService connected to calculate_tax?",
        client=client2,
        settings=Settings(llm_provider="none", llm_api_key=""),
    )
    assert inv.provider == "relate_graph_retrieval"
    assert len(inv.evidence) >= 1
    assert len(inv.graph_paths) >= 1
    assert any(ev.file_path in ("src/tax.py", "src/checkout_service.py", "src/pricing.py") for ev in inv.evidence)

    # 7. Repository deletion removes all nodes for repo_id
    delete_repository_graph(repo_id, client=client2)
    assert list_repositories(client=client2) == []


def test_relate_thread_safety_across_concurrent_readers_and_writers(tmp_path: Path):
    db_file = tmp_path / "concurrent_fastapi.rl"
    client = RelateGraphClient(db_path=db_file)
    client.ensure_schema()

    def task(idx: int) -> int:
        client.run_write(
            "MERGE (n:File {id: $id}) SET n.repo_id = 'r', n.idx = $idx",
            {"id": f"file-{idx}", "idx": idx},
        )
        rows = client.run_read("MATCH (n:File {repo_id: 'r'}) RETURN count(n) AS c")
        return int(rows[0]["c"])

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(task, range(12)))

    assert max(results) == 12
    final_rows = client.run_read("MATCH (n:File {repo_id: 'r'}) RETURN count(n) AS c")
    assert int(final_rows[0]["c"]) == 12
