"""Tests for P2: Configurable LLM providers, Relate graph grounding, fallback resilience, and AI change assessment."""

import json
import os
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.core.config import Settings
from app.db.relate_client import RelateGraphClient
from app.models.schemas import ConversationTurnInput
from app.services.ai_investigator import (
    GeminiProvider,
    OpenAICompatibleProvider,
    _is_sensitive_path,
    clear_investigation_cache,
    generate_ai_change_assessment,
    investigate_repository,
)
from app.services.git_ingestion import stage_sample_repository
from app.services.graph_builder import persist_analysis_to_graph
from app.services.impact_analyzer import analyze_change_impact
from app.services.parser.analyzer import analyze_repository


class _MockResponse:
    def __init__(self, status_code: int, json_body: Any = None, raw_exc: Exception | None = None) -> None:
        self.status_code = status_code
        self._json_body = json_body
        self._raw_exc = raw_exc
        self.request = httpx.Request("POST", "https://mock.provider.local")

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            resp = httpx.Response(self.status_code, request=self.request)
            raise httpx.HTTPStatusError(f"HTTP {self.status_code}", request=self.request, response=resp)

    def json(self) -> Any:
        if self._raw_exc is not None:
            raise self._raw_exc
        return self._json_body


def _seed_pulse_in_relate(tmp_path: Path) -> tuple[RelateGraphClient, str]:
    db_path = tmp_path / "p2_relate.rl"
    client = RelateGraphClient(db_path=db_path)
    meta = stage_sample_repository("pulse_commerce")
    analysis = analyze_repository(meta, is_sample=True)
    summary = persist_analysis_to_graph(analysis, client=client)
    return client, summary.id


def test_config_upgrades_deprecated_gemini_model_names():
    s1 = Settings(llm_provider="gemini", llm_model="gemini-2.5-flash", llm_api_key="dummy")
    assert s1.effective_llm_model == "gemini-3.8-flash"
    s2 = Settings(llm_provider="gemini", llm_model="", llm_api_key="dummy")
    assert s2.effective_llm_model == "gemini-3.8-flash"
    s3 = Settings(llm_provider="gemini", llm_model="gemini-3.5-flash-lite", llm_api_key="dummy")
    assert s3.effective_llm_model == "gemini-3.5-flash-lite"


def test_sensitive_file_guard_blocks_secrets():
    assert _is_sensitive_path(".env") is True
    assert _is_sensitive_path("config/.env.production") is True
    assert _is_sensitive_path("certs/private_key.pem") is True
    assert _is_sensitive_path("app/secrets.py") is True
    assert _is_sensitive_path("src/pricing.py") is False


def test_gemini_provider_grounded_investigation_and_caching(monkeypatch, tmp_path: Path):
    clear_investigation_cache()
    client, repo_id = _seed_pulse_in_relate(tmp_path)
    captured_calls: list[dict[str, Any]] = []

    def fake_post(self, url, headers=None, json=None, **_kwargs):
        captured_calls.append({"url": url, "headers": headers, "json": json})
        return _MockResponse(
            200,
            {
                "id": "int_123",
                "status": "completed",
                "steps": [
                    {
                        "type": "model_output",
                        "content": [
                            {
                                "type": "text",
                                "text": "Based on Relate evidence, `PricingEngine.calculate_total` in `src/pricing.py` calls `calculate_tax` in `src/tax.py`.",
                            }
                        ],
                    }
                ],
            },
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    settings = Settings(llm_provider="gemini", llm_api_key="sk-test-secret-key", llm_model="")

    res = investigate_repository(
        repo_id=repo_id,
        question="How is PricingEngine connected to calculate_tax?",
        history=[ConversationTurnInput(role="user", content="Explain pulse_commerce")],
        client=client,
        settings=settings,
    )

    assert res.mode == "llm_grounded"
    assert res.provider == "gemini"
    assert res.model == "gemini-3.8-flash"
    assert res.cached is False
    assert "src/pricing.py" in res.answer
    assert len(res.evidence) >= 1
    assert len(res.graph_paths) >= 1
    assert len(captured_calls) == 1
    assert captured_calls[0]["url"] == "https://generativelanguage.googleapis.com/v1beta/interactions"
    assert captured_calls[0]["headers"]["x-goog-api-key"] == "sk-test-secret-key"
    assert "<repository_evidence>" in captured_calls[0]["json"]["input"]

    # Second identical call hits version-matched cache without another HTTP call
    res_cached = investigate_repository(
        repo_id=repo_id,
        question="How is PricingEngine connected to calculate_tax?",
        history=[ConversationTurnInput(role="user", content="Explain pulse_commerce")],
        client=client,
        settings=settings,
    )
    assert res_cached.cached is True
    assert len(captured_calls) == 1


def test_openai_compatible_provider_forwards_history(monkeypatch, tmp_path: Path):
    clear_investigation_cache()
    client, repo_id = _seed_pulse_in_relate(tmp_path)
    captured_payloads: list[dict[str, Any]] = []

    def fake_post(self, url, headers=None, json=None, **_kwargs):
        captured_payloads.append({"url": url, "headers": headers, "json": json})
        return _MockResponse(
            200,
            {"choices": [{"message": {"content": "Verified via `src/tax.py` and `tests/test_pricing.py`."}}]},
        )

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    settings = Settings(
        llm_provider="openai_compatible",
        llm_api_key="oa-secret-123",
        llm_model="gpt-4o-mini",
        llm_base_url="https://api.openai.com/v1",
    )

    res = investigate_repository(
        repo_id=repo_id,
        question="Which tests cover tax?",
        history=[
            ConversationTurnInput(role="user", content="Tell me about pricing"),
            ConversationTurnInput(role="assistant", content="Pricing uses calculate_tax."),
        ],
        client=client,
        settings=settings,
    )
    assert res.mode == "llm_grounded"
    assert res.provider == "openai_compatible"
    assert res.model == "gpt-4o-mini"
    msgs = captured_payloads[0]["json"]["messages"]
    assert msgs[0]["role"] == "system"
    assert msgs[1]["content"] == "Tell me about pricing"
    assert msgs[2]["role"] == "assistant"
    assert "<repository_evidence>" in msgs[3]["content"]


@pytest.mark.parametrize(
    "scenario,mock_fn",
    [
        ("invalid_key_401", lambda *a, **kw: _MockResponse(401, {"error": "invalid"})),
        ("rate_limit_429", lambda *a, **kw: _MockResponse(429, {"error": "rate limit"})),
        ("malformed_json", lambda *a, **kw: _MockResponse(200, {"unexpected": "shape"})),
        ("timeout", lambda *a, **kw: (_ for _ in ()).throw(httpx.ReadTimeout("timed out"))),
    ],
)
def test_provider_failures_fallback_safely_without_leaking_key(
    monkeypatch, tmp_path: Path, scenario: str, mock_fn
):
    clear_investigation_cache()
    client, repo_id = _seed_pulse_in_relate(tmp_path)
    monkeypatch.setattr(httpx.Client, "post", mock_fn)

    secret_key = "super-secret-do-not-leak-999"
    settings = Settings(llm_provider="gemini", llm_api_key=secret_key, llm_model="gemini-3.8-flash")

    res = investigate_repository(
        repo_id=repo_id,
        question="How does calculate_tax work?",
        client=client,
        settings=settings,
    )
    assert res.mode == "deterministic_graph_fallback"
    assert res.provider == "relate_graph_retrieval"
    assert res.fallback_reason is not None
    assert secret_key not in res.fallback_reason
    assert secret_key not in res.answer
    assert len(res.evidence) >= 1


def test_missing_api_key_uses_deterministic_fallback_and_handles_architecture_question(tmp_path: Path):
    clear_investigation_cache()
    client, repo_id = _seed_pulse_in_relate(tmp_path)
    settings = Settings(llm_provider="gemini", llm_api_key="", llm_model="gemini-3.8-flash")

    res = investigate_repository(
        repo_id=repo_id,
        question="Explain the architecture of this repository and components without tests",
        client=client,
        settings=settings,
    )
    assert res.mode == "deterministic_graph_fallback"
    assert len(res.evidence) >= 3
    assert len(res.graph_paths) >= 1
    assert "analytics.py" in res.answer


def test_ai_change_assessment_with_llm_and_deterministic_fallback(monkeypatch, tmp_path: Path):
    client, repo_id = _seed_pulse_in_relate(tmp_path)
    tax_id = f"{repo_id}::Function::src/tax.py::calculate_tax"

    # 1. Deterministic fallback when no LLM is configured
    report_base = analyze_change_impact(
        repo_id=repo_id,
        component_id=tax_id,
        proposed_change="Change calculate_tax signature to accept TaxContext",
        max_depth=4,
        client=client,
        include_ai_assessment=False,
    )
    assert report_base is not None

    fallback_assess = generate_ai_change_assessment(
        report_base,
        settings=Settings(llm_provider="none", llm_api_key=""),
    )
    assert fallback_assess.mode == "deterministic_fallback"
    assert len(fallback_assess.failure_scenarios) >= 1
    assert len(fallback_assess.prioritized_tests) >= 1

    # 2. Mocked live LLM synthesis grounded in Relate impact report
    def fake_post(self, url, headers=None, json=None, **_kwargs):
        payload = {
            "summary": "Changing calculate_tax may affect PricingEngine.calculate_total and CheckoutService.",
            "failure_scenarios": ["Callers passing positional Decimal subtotal could fail if TaxContext is required."],
            "prioritized_tests": ["Run tests/test_pricing.py::test_calculate_tax_ca first."],
            "manual_review_areas": ["Inspect src/pricing.py and src/analytics.py"],
            "supporting_evidence": ["src/pricing.py -> src/tax.py"],
        }
        return _MockResponse(
            200,
            {"steps": [{"type": "model_output", "content": [{"type": "text", "text": json_mod.dumps(payload)}]}]},
        )

    import json as json_mod
    monkeypatch.setattr(httpx.Client, "post", fake_post)
    llm_settings = Settings(llm_provider="gemini", llm_api_key="valid-mock-key", llm_model="gemini-3.8-flash")
    llm_assess = generate_ai_change_assessment(report_base, settings=llm_settings)
    assert llm_assess.mode == "llm_grounded"
    assert llm_assess.provider == "gemini"
    assert llm_assess.model == "gemini-3.8-flash"
    assert "PricingEngine.calculate_total" in llm_assess.summary
    assert "not guaranteed failures" in llm_assess.notice.lower()


def test_repo_switching_scopes_investigation_results_cleanly(tmp_path: Path):
    clear_investigation_cache()
    db_path = tmp_path / "multi_repo.rl"
    client = RelateGraphClient(db_path=db_path)

    r1_dir = tmp_path / "repo_alpha"
    r2_dir = tmp_path / "repo_beta"
    r1_dir.mkdir()
    r2_dir.mkdir()
    (r1_dir / "alpha_auth.py").write_text("def verify_jwt():\n    return True\n", encoding="utf-8")
    (r2_dir / "beta_billing.py").write_text("def charge_card():\n    return True\n", encoding="utf-8")

    a1 = analyze_repository({"repo_id": "alpha", "name": "alpha", "owner": "o", "url": "https://github.com/o/a", "branch": "main", "local_path": str(r1_dir)})
    a2 = analyze_repository({"repo_id": "beta", "name": "beta", "owner": "o", "url": "https://github.com/o/b", "branch": "main", "local_path": str(r2_dir)})
    persist_analysis_to_graph(a1, client=client)
    persist_analysis_to_graph(a2, client=client)

    res_a = investigate_repository("alpha", "How does verify_jwt work?", client=client, settings=Settings(llm_provider="none"))
    res_b = investigate_repository("beta", "How does verify_jwt work?", client=client, settings=Settings(llm_provider="none"))

    assert any("alpha_auth.py" in (e.file_path or "") for e in res_a.evidence)
    assert not any("alpha_auth.py" in (e.file_path or "") for e in res_b.evidence)


@pytest.mark.skipif(
    not (os.getenv("TRACEFORGE_LIVE_LLM_TEST") == "1" and os.getenv("LLM_API_KEY")),
    reason="Live external LLM integration test runs only when TRACEFORGE_LIVE_LLM_TEST=1 and LLM_API_KEY are set.",
)
def test_live_llm_provider_integration(tmp_path: Path):
    client, repo_id = _seed_pulse_in_relate(tmp_path)
    settings = Settings()
    res = investigate_repository(
        repo_id=repo_id,
        question="How is PricingEngine connected to calculate_tax?",
        client=client,
        settings=settings,
    )
    assert res.mode == "llm_grounded"
    assert "tax" in res.answer.lower()
