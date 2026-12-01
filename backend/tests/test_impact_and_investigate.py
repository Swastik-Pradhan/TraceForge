"""Unit tests for Impact Analysis and AI Investigator graph-grounding logic."""

from typing import Any

from app.core.config import Settings
from app.services.ai_investigator import investigate_repository
from app.services.impact_analyzer import analyze_change_impact


class FakeNode:
    def __init__(self, props: dict[str, Any], labels: list[str]) -> None:
        self._props = props
        self.labels = labels

    def __iter__(self):
        return iter(self._props.items())

    def keys(self):
        return self._props.keys()

    def __getitem__(self, key: str):
        return self._props[key]


class FakeNeo4jClient:
    """In-memory stub simulating GraphStore Cypher responses for deterministic unit testing."""

    backend_name = "neo4j"

    def run_read(self, query: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        params = params or {}
        if "MATCH (t {id: $component_id" in query:
            return [
                {
                    "t": FakeNode(
                        {
                            "id": "repo::Function::src/tax.py::calculate_tax",
                            "repo_id": "repo",
                            "name": "calculate_tax",
                            "qualified_name": "src/tax.py::calculate_tax",
                            "file_path": "src/tax.py",
                            "start_line": 17,
                            "end_line": 22,
                        },
                        ["Function"],
                    ),
                    "labels": ["Function"],
                    "parent_file_id": "repo::File::src/tax.py",
                    "parent_file_path": "src/tax.py",
                }
            ]

        if "MATCH path = (affected)-[rels:IMPORTS|CALLS|DEPENDS_ON" in query:
            pricing_fn = FakeNode(
                {
                    "id": "repo::Function::src/pricing.py::PricingEngine.calculate_total",
                    "repo_id": "repo",
                    "name": "calculate_total",
                    "class_name": "PricingEngine",
                    "file_path": "src/pricing.py",
                    "start_line": 31,
                },
                ["Function"],
            )
            checkout_fn = FakeNode(
                {
                    "id": "repo::Function::src/checkout_service.py::CheckoutService.process_checkout",
                    "repo_id": "repo",
                    "name": "process_checkout",
                    "class_name": "CheckoutService",
                    "file_path": "src/checkout_service.py",
                    "start_line": 12,
                },
                ["Function"],
            )
            target_fn = FakeNode(
                {
                    "id": "repo::Function::src/tax.py::calculate_tax",
                    "repo_id": "repo",
                    "name": "calculate_tax",
                    "file_path": "src/tax.py",
                    "start_line": 17,
                },
                ["Function"],
            )
            return [
                {
                    "affected": pricing_fn,
                    "lbls": ["Function"],
                    "hops": 1,
                    "rel_types": ["CALLS"],
                    "path_nodes": [pricing_fn, target_fn],
                },
                {
                    "affected": checkout_fn,
                    "lbls": ["Function"],
                    "hops": 2,
                    "rel_types": ["CALLS", "CALLS"],
                    "path_nodes": [checkout_fn, pricing_fn, target_fn],
                },
            ]

        if "MATCH (t:Test {repo_id: $repo_id})-[rel:TESTS]->(target)" in query:
            return [
                {
                    "t": FakeNode(
                        {
                            "id": "repo::Test::tests/test_pricing.py::test_calculate_tax_ca",
                            "name": "test_calculate_tax_ca",
                            "file_path": "tests/test_pricing.py",
                            "framework": "pytest",
                        },
                        ["Test"],
                    ),
                    "target_id": "repo::Function::src/tax.py::calculate_tax",
                    "target_name": "calculate_tax",
                    "reason": "Test case calls calculate_tax",
                }
            ]

        if "AS test_links" in query:
            return [
                {"id": "repo::Function::src/tax.py::calculate_tax", "test_links": 1},
                {"id": "repo::File::src/tax.py", "test_links": 1},
                {"id": "repo::Function::src/pricing.py::PricingEngine.calculate_total", "test_links": 1},
                {"id": "repo::Function::src/checkout_service.py::CheckoutService.process_checkout", "test_links": 0},
            ]

        if "MATCH (r:Repository {id: $repo_id})" in query:
            return [
                {
                    "name": "pulse_commerce",
                    "url": "sample://traceforge/pulse_commerce",
                    "local_path": None,
                    "file_count": 11,
                    "symbol_count": 19,
                    "dependency_count": 12,
                    "test_count": 9,
                }
            ]

        if "AS incoming" in query:
            return [
                {
                    "n": FakeNode(
                        {
                            "id": "repo::Function::src/tax.py::calculate_tax",
                            "name": "calculate_tax",
                            "file_path": "src/tax.py",
                            "start_line": 17,
                        },
                        ["Function"],
                    ),
                    "labels": ["Function"],
                    "incoming": [
                        {
                            "dir": "in",
                            "rel": "CALLS",
                            "other_id": "fn_calc",
                            "other_type": "Function",
                            "other_name": "calculate_total",
                        }
                    ],
                    "outgoing": [],
                }
            ]

        return []


def test_impact_analyzer_separates_direct_indirect_and_coverage_gaps():
    fake_db = FakeNeo4jClient()
    report = analyze_change_impact(
        repo_id="repo",
        component_id="repo::Function::src/tax.py::calculate_tax",
        proposed_change="Change calculate_tax signature to accept TaxContext",
        max_depth=4,
        client=fake_db,  # type: ignore[arg-type]
    )
    assert report is not None
    assert report.metrics["direct_affected"] >= 1
    assert report.metrics["indirect_affected"] == 1
    assert report.metrics["existing_tests"] == 1
    assert any(u.name == "CheckoutService.process_checkout" for u in report.untested_components)
    assert len(report.suggested_tests) >= 1


def test_investigator_falls_back_cleanly_without_api_key():
    fake_db = FakeNeo4jClient()
    res = investigate_repository(
        repo_id="repo",
        question="How is calculate_tax used?",
        client=fake_db,  # type: ignore[arg-type]
        settings=Settings(llm_provider="none", llm_api_key=""),
    )
    assert res.mode == "deterministic_graph_fallback"
    assert "calculate_tax" in res.answer
    assert len(res.evidence) == 1
    assert res.evidence[0].file_path == "src/tax.py"
