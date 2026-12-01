"""Tests for P4: Demo authentication, per-IP rate limiting, secret hygiene, and Gemini cooldown/fallback."""

from pathlib import Path
from typing import Any

import httpx
from fastapi.testclient import TestClient

from app.core import security
from app.core.config import Settings
from app.db.relate_client import RelateGraphClient
from app.main import app
from app.services.ai_investigator import clear_investigation_cache, investigate_repository
from app.services.git_ingestion import stage_sample_repository
from app.services.graph_builder import persist_analysis_to_graph
from app.services.parser.analyzer import analyze_repository


class _MockHTTPResponse:
    def __init__(self, status_code: int, json_body: Any = None) -> None:
        self.status_code = status_code
        self._json_body = json_body
        self.request = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1beta/interactions")

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            resp = httpx.Response(self.status_code, request=self.request)
            raise httpx.HTTPStatusError(f"HTTP {self.status_code}", request=self.request, response=resp)

    def json(self) -> Any:
        return self._json_body


def test_demo_auth_protects_mutations_and_ai_while_keeping_health_open(monkeypatch, tmp_path: Path):
    security.rate_limiter.reset()
    test_token = "demo-secret-passcode-2026"
    cfg = Settings(
        relate_db_path=str(tmp_path / "auth_test.rl"),
        demo_access_token=test_token,
        llm_provider="gemini",
        llm_api_key="real-gemini-secret-must-not-leak",
        llm_model="gemini-3.8-flash",
    )

    from app.api.routes import health as health_route
    from app.api.routes import settings as settings_route

    monkeypatch.setattr(security, "get_settings", lambda: cfg)
    monkeypatch.setattr(health_route, "get_settings", lambda: cfg)
    monkeypatch.setattr(settings_route, "get_settings", lambda: cfg)

    with TestClient(app) as tc:
        # 1. Public health and safe settings work without demo token & leak zero secrets/host paths
        h = tc.get("/api/health")
        assert h.status_code == 200
        h_json = h.json()
        assert h_json["demo_auth_required"] is True
        assert test_token not in h.text
        assert "real-gemini-secret-must-not-leak" not in h.text
        assert str(tmp_path) not in h.text

        s = tc.get("/api/settings")
        assert s.status_code == 200
        s_json = s.json()
        assert s_json["demo_auth_required"] is True
        assert "demo_access_token" not in s_json
        assert "llm_api_key" not in s_json
        assert test_token not in s.text
        assert str(tmp_path) not in s.text

        # 2. Protected routes reject missing/invalid token with 401
        for method, path, payload in [
            ("POST", "/api/repositories/analyze", {"github_url": "https://github.com/pallets/itsdangerous"}),
            ("POST", "/api/repositories/sample", None),
            ("DELETE", "/api/repositories/nonexistent_repo", None),
            ("POST", "/api/investigate/nonexistent_repo", {"question": "What does this do?"}),
            ("POST", "/api/impact/nonexistent_repo/analyze", {"component_id": "x", "proposed_change": "y"}),
        ]:
            resp_no_tok = tc.request(method, path, json=payload)
            assert resp_no_tok.status_code == 401, f"{method} {path} should require token"
            assert test_token not in resp_no_tok.text

            resp_bad_tok = tc.request(method, path, json=payload, headers={"X-Demo-Token": "wrong-token"})
            assert resp_bad_tok.status_code == 401
            assert test_token not in resp_bad_tok.text

        # 3. Valid X-Demo-Token or Bearer token passes auth (404 from repo lookup proves auth succeeded)
        ok_resp = tc.post(
            "/api/investigate/nonexistent_repo",
            json={"question": "Architecture?"},
            headers={"X-Demo-Token": test_token},
        )
        assert ok_resp.status_code == 404

        bearer_resp = tc.delete(
            "/api/repositories/nonexistent_repo",
            headers={"Authorization": f"Bearer {test_token}"},
        )
        assert bearer_resp.status_code == 404


def test_demo_auth_required_without_token_fails_closed(monkeypatch):
    security.rate_limiter.reset()
    cfg = Settings(demo_auth_required=True, demo_access_token="")
    monkeypatch.setattr(security, "get_settings", lambda: cfg)

    with TestClient(app) as tc:
        resp = tc.post("/api/repositories/sample")
        assert resp.status_code == 503


def test_rate_limiter_enforces_per_ip_limits_and_proxy_guard(monkeypatch):
    security.rate_limiter.reset()
    cfg = Settings(
        demo_access_token="",
        rate_limit_enabled=True,
        rate_limit_ingest_per_min=2,
        rate_limit_ai_per_min=2,
        trust_proxy_headers=False,
    )
    monkeypatch.setattr(security, "get_settings", lambda: cfg)

    with TestClient(app) as tc:
        # First 2 ingest validation checks pass rate limit (400 from invalid URL proves rate limit allowed it)
        r1 = tc.post("/api/repositories/analyze", json={"github_url": "file:///bad1"})
        r2 = tc.post(
            "/api/repositories/analyze",
            json={"github_url": "file:///bad2"},
            headers={"X-Forwarded-For": "203.0.113.99"},  # ignored when trust_proxy_headers=False
        )
        r3 = tc.post(
            "/api/repositories/analyze",
            json={"github_url": "file:///bad3"},
            headers={"X-Forwarded-For": "198.51.100.77"},
        )
        assert r1.status_code == 400
        assert r2.status_code == 400
        assert r3.status_code == 429
        assert "Retry-After" in r3.headers

        # AI endpoint has separate rate-limit bucket
        a1 = tc.post("/api/investigate/missing_repo", json={"question": "q1"})
        a2 = tc.post("/api/investigate/missing_repo", json={"question": "q2"})
        a3 = tc.post("/api/investigate/missing_repo", json={"question": "q3"})
        assert a1.status_code == 404
        assert a2.status_code == 404
        assert a3.status_code == 429


def test_gemini_503_model_fallback_and_429_quota_cooldown_prevent_repeat_calls(monkeypatch, tmp_path: Path):
    clear_investigation_cache()
    db_path = tmp_path / "p4_gemini.rl"
    client = RelateGraphClient(db_path=db_path)
    meta = stage_sample_repository("pulse_commerce")
    summary = persist_analysis_to_graph(analyze_repository(meta, is_sample=True), client=client)

    # 1. Primary 503 triggers fallback to gemini-3.5-flash-lite and keeps configured vs executed distinct
    calls_503: list[str] = []

    def mock_503_then_200(self, url, headers=None, json=None, **_kwargs):
        model = (json or {}).get("model", "")
        calls_503.append(model)
        if model == "gemini-3.8-flash":
            return _MockHTTPResponse(503, {"error": {"message": "high demand"}})
        return _MockHTTPResponse(
            200,
            {
                "model": "gemini-3.5-flash-lite",
                "steps": [
                    {
                        "type": "model_output",
                        "content": [{"type": "text", "text": "Connected via `src/tax.py`."}],
                    }
                ],
            },
        )

    monkeypatch.setattr(httpx.Client, "post", mock_503_then_200)
    cfg = Settings(llm_provider="gemini", llm_api_key="p4-secret-key-xyz", llm_model="gemini-3.8-flash")
    res_fb = investigate_repository(
        repo_id=summary.id,
        question="How does calculate_tax connect?",
        client=client,
        settings=cfg,
    )
    assert res_fb.mode == "llm_grounded"
    assert res_fb.model == "gemini-3.5-flash-lite"
    assert cfg.effective_llm_model == "gemini-3.8-flash"
    assert calls_503 == ["gemini-3.8-flash", "gemini-3.5-flash-lite"]

    # 2. HTTP 429 activates quota cooldown so immediate follow-up skips outbound HTTP retries
    clear_investigation_cache()
    calls_429: list[str] = []

    def mock_429(self, url, headers=None, json=None, **_kwargs):
        calls_429.append((json or {}).get("model", ""))
        return _MockHTTPResponse(429, {"error": {"message": "rate limit exceeded"}})

    monkeypatch.setattr(httpx.Client, "post", mock_429)
    res_q1 = investigate_repository(
        repo_id=summary.id,
        question="Question one during quota exhaustion?",
        client=client,
        settings=cfg,
    )
    assert res_q1.mode == "deterministic_graph_fallback"
    assert "429" in (res_q1.fallback_reason or "")
    assert "p4-secret-key-xyz" not in (res_q1.fallback_reason or "")
    assert len(calls_429) == 1

    # Immediate second distinct question must short-circuit via quota cooldown without hitting httpx.Client.post
    res_q2 = investigate_repository(
        repo_id=summary.id,
        question="Question two during cooldown?",
        client=client,
        settings=cfg,
    )
    assert res_q2.mode == "deterministic_graph_fallback"
    assert "cooldown" in (res_q2.fallback_reason or "").lower()
    assert len(calls_429) == 1
