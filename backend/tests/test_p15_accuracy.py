"""Tests for P1.5 accuracy: instance-method resolution, TS/JS barrels & tsconfig paths, cleanup, and explorer consistency."""

from pathlib import Path

from app.core.config import Settings
from app.db.relate_client import RelateGraphClient
from app.services.git_ingestion import cleanup_repository_storage, stage_sample_repository
from app.services.graph_builder import delete_repository_graph, persist_analysis_to_graph
from app.services.graph_queries import get_graph_subgraph, list_repositories
from app.services.impact_analyzer import analyze_change_impact
from app.services.parser.analyzer import analyze_repository


def _meta(repo_id: str, name: str, root: Path) -> dict[str, str]:
    return {
        "repo_id": repo_id,
        "name": name,
        "owner": "test-org",
        "url": f"https://github.com/test-org/{name}",
        "branch": "main",
        "local_path": str(root),
    }


def test_python_instance_methods_constructor_attrs_and_ambiguity_guard(tmp_path: Path):
    repo_dir = tmp_path / "py_repo"
    (repo_dir / "app").mkdir(parents=True)

    (repo_dir / "app" / "engine.py").write_text(
        """
class PricingEngine:
    def calculate_total(self, x: int) -> int:
        return x * 2
""",
        encoding="utf-8",
    )
    (repo_dir / "app" / "alt.py").write_text(
        """
class AltEngine:
    def calculate_total(self, x: int) -> int:
        return x + 1
""",
        encoding="utf-8",
    )
    (repo_dir / "app" / "service.py").write_text(
        """
from app.engine import PricingEngine
from app.alt import AltEngine

class CheckoutService:
    def __init__(self):
        self.engine = PricingEngine()

    def process(self, amount: int) -> int:
        return self.engine.calculate_total(amount)

def run_clear():
    svc = CheckoutService()
    return svc.process(10)

def run_ambiguous(flag: bool):
    worker = PricingEngine()
    if flag:
        worker = AltEngine()
    return worker.calculate_total(5)
""",
        encoding="utf-8",
    )

    result = analyze_repository(_meta("py_inst", "py_repo", repo_dir))
    call_pairs = {(c.caller_id, c.callee_id) for c in result.resolved_calls}
    inst_pairs = {(i.caller_id, i.class_id) for i in result.resolved_instantiations}

    run_clear_id = "py_inst::Function::app/service.py::run_clear"
    process_id = "py_inst::Function::app/service.py::CheckoutService.process"
    calc_id = "py_inst::Function::app/engine.py::PricingEngine.calculate_total"
    alt_calc_id = "py_inst::Function::app/alt.py::AltEngine.calculate_total"
    run_ambig_id = "py_inst::Function::app/service.py::run_ambiguous"
    checkout_cls_id = "py_inst::Class::app/service.py::CheckoutService"
    engine_cls_id = "py_inst::Class::app/engine.py::PricingEngine"
    init_id = "py_inst::Function::app/service.py::CheckoutService.__init__"

    # Local variable `svc = CheckoutService(); svc.process()` resolved
    assert (run_clear_id, process_id) in call_pairs
    # Constructor `self.engine = PricingEngine(); self.engine.calculate_total()` resolved
    assert (process_id, calc_id) in call_pairs
    # INSTANTIATES relationships emitted
    assert (run_clear_id, checkout_cls_id) in inst_pairs
    assert (init_id, engine_cls_id) in inst_pairs
    # Ambiguous variable reassigned to two different classes must NOT fabricate CALLS edges
    assert (run_ambig_id, calc_id) not in call_pairs
    assert (run_ambig_id, alt_calc_id) not in call_pairs


def test_pulse_commerce_resolves_api_to_checkout_to_pricing_calls(tmp_path: Path):
    meta = stage_sample_repository("pulse_commerce")
    result = analyze_repository(meta, is_sample=True)
    call_pairs = {(c.caller_id, c.callee_id) for c in result.resolved_calls}

    rid = meta["repo_id"]
    api_fn = f"{rid}::Function::src/api_handlers.py::handle_checkout_request"
    checkout_fn = f"{rid}::Function::src/checkout_service.py::CheckoutService.process_checkout"
    pricing_fn = f"{rid}::Function::src/pricing.py::PricingEngine.calculate_total"
    tax_fn = f"{rid}::Function::src/tax.py::calculate_tax"

    assert (api_fn, checkout_fn) in call_pairs
    assert (checkout_fn, pricing_fn) in call_pairs
    assert (pricing_fn, tax_fn) in call_pairs

    # Verify Relate end-to-end impact traversal picks up handle_checkout_request via CALLS chain
    client = RelateGraphClient(db_path=tmp_path / "pulse_p15.rl")
    persist_analysis_to_graph(result, client=client)
    imp = analyze_change_impact(
        repo_id=rid,
        component_id=tax_fn,
        proposed_change="Change calculate_tax signature",
        max_depth=4,
        client=client,
    )
    assert imp is not None
    assert "not a guaranteed runtime failure" in imp.risk_explanation.lower()
    all_affected_names = {i.name for i in [*imp.direct_impacts, *imp.indirect_impacts]}
    assert "handle_checkout_request" in all_affected_names
    assert "CheckoutService.process_checkout" in all_affected_names


def test_js_ts_barrel_reexports_and_tsconfig_paths(tmp_path: Path):
    repo_dir = tmp_path / "ts_repo"
    (repo_dir / "src" / "core").mkdir(parents=True)
    (repo_dir / "src" / "web").mkdir(parents=True)

    (repo_dir / "tsconfig.json").write_text(
        """
{
  // JSONC comment supported
  "compilerOptions": {
    "baseUrl": ".",
    "paths": {
      "@core/*": ["src/core/*"],
    }
  }
}
""",
        encoding="utf-8",
    )
    (repo_dir / "src" / "core" / "math.ts").write_text(
        """
export function addTax(v: number): number {
  return v * 1.1;
}
""",
        encoding="utf-8",
    )
    (repo_dir / "src" / "core" / "client.ts").write_text(
        """
export default class BillingClient {
  compute(amount: number): number {
    return amount + 5;
  }
}
""",
        encoding="utf-8",
    )
    (repo_dir / "src" / "core" / "index.ts").write_text(
        """
export * from "./math";
export { default as BillingClient } from "./client";
""",
        encoding="utf-8",
    )
    (repo_dir / "src" / "web" / "checkout.ts").write_text(
        """
import { addTax, BillingClient } from "@core/index";
import { nonExistentFn } from "external-pkg";

export function runCheckout(x: number): number {
  const client = new BillingClient();
  const base = client.compute(x);
  nonExistentFn();
  return addTax(base);
}
""",
        encoding="utf-8",
    )

    result = analyze_repository(_meta("ts_p15", "ts_repo", repo_dir))
    call_pairs = {(c.caller_id, c.callee_id) for c in result.resolved_calls}
    inst_pairs = {(i.caller_id, i.class_id) for i in result.resolved_instantiations}

    run_id = "ts_p15::Function::src/web/checkout.ts::runCheckout"
    add_tax_id = "ts_p15::Function::src/core/math.ts::addTax"
    compute_id = "ts_p15::Function::src/core/client.ts::BillingClient.compute"
    client_cls_id = "ts_p15::Class::src/core/client.ts::BillingClient"

    # Barrel star re-export + tsconfig @core/* path alias resolved
    assert (run_id, add_tax_id) in call_pairs
    # Default re-export + new BillingClient() + client.compute() resolved
    assert (run_id, client_cls_id) in inst_pairs
    assert (run_id, compute_id) in call_pairs


def test_repository_deletion_cleans_relate_and_disk_preserving_others(tmp_path: Path):
    repos_root = tmp_path / "managed_repos"
    repos_root.mkdir()
    settings = Settings(
        repos_storage_dir=str(repos_root),
        relate_db_path=str(tmp_path / "graphs" / "test.rl"),
    )
    client = RelateGraphClient(db_path=tmp_path / "graphs" / "test.rl", settings=settings)
    client.ensure_schema()

    r1_dir = repos_root / "repo_one"
    r2_dir = repos_root / "repo_two"
    r1_dir.mkdir()
    r2_dir.mkdir()
    (r1_dir / "a.py").write_text("def a():\n    return 1\n", encoding="utf-8")
    (r2_dir / "b.py").write_text("def b():\n    return 2\n", encoding="utf-8")
    temp_marker = repos_root / "repo_one.tmp"
    temp_marker.write_text("temp", encoding="utf-8")

    res1 = analyze_repository(_meta("repo_one", "one", r1_dir), settings=settings)
    res2 = analyze_repository(_meta("repo_two", "two", r2_dir), settings=settings)
    persist_analysis_to_graph(res1, client=client)
    persist_analysis_to_graph(res2, client=client)

    assert len(list_repositories(client=client)) == 2

    delete_repository_graph("repo_one", client=client)
    cleanup = cleanup_repository_storage("repo_one", local_path=str(r1_dir), settings=settings)

    assert cleanup["disk_deleted"] is True
    assert not r1_dir.exists()
    assert not temp_marker.exists()
    # Unrelated repository preserved on both Relate and disk
    assert r2_dir.exists()
    remaining = list_repositories(client=client)
    assert [r.id for r in remaining] == ["repo_two"]

    # Guard against path outside managed storage
    unsafe_cleanup = cleanup_repository_storage("outside", local_path=str(tmp_path), settings=settings)
    assert unsafe_cleanup["disk_deleted"] is False
    assert len(unsafe_cleanup["warnings"]) >= 1  # type: ignore[arg-type]


def test_graph_explorer_pagination_deduplication_and_truncation_fields(tmp_path: Path):
    client = RelateGraphClient(db_path=tmp_path / "explorer.rl")
    meta = stage_sample_repository("pulse_commerce")
    analysis = analyze_repository(meta, is_sample=True)
    persist_analysis_to_graph(analysis, client=client)

    # Small limit triggers explicit truncation metadata
    sub_small = get_graph_subgraph(repo_id=meta["repo_id"], limit=10, client=client)
    assert sub_small.applied_limit == 10
    assert sub_small.truncated is True
    assert len(sub_small.nodes) == 10
    assert sub_small.total_matching_nodes > 10
    assert len({n.id for n in sub_small.nodes}) == len(sub_small.nodes)

    # Large limit is not truncated
    sub_full = get_graph_subgraph(repo_id=meta["repo_id"], limit=200, client=client)
    assert sub_full.truncated is False
    assert len(sub_full.nodes) == sub_full.total_matching_nodes
