import asyncio
from unittest.mock import AsyncMock

from fastapi import HTTPException

from routers import analysis, expensive_limits


ANALYSIS_BODY = {"idea": "An app for neighborhood gardeners", "frameworks": ["pestel"]}
ASK_BODY = {"idea": "Gardening", "question": "What are the risks?", "results": {}, "frameworks_allowed": ["pestel"]}


def setup_function():
    expensive_limits.reset_for_tests()


def _analysis_result():
    return {
        "stage": "finalizing", "frameworks_requested": ["pestel"], "frameworks_allowed": ["pestel"],
        "results": {"pestel": {"text": "ok", "citations": [], "assumptions": [], "actions": []}},
        "verification": {"pestel": {}}, "business_metrics": {}, "rag_status": "unavailable",
        "geography": "Global", "geography_defaulted": True,
    }


def test_normal_analysis_and_ask_are_served_with_mocks(api_client, monkeypatch):
    monkeypatch.setattr(analysis, "_run_analysis", AsyncMock(return_value=_analysis_result()))
    monkeypatch.setattr(analysis, "answer_report_question", AsyncMock(return_value={"answer": "Grounded", "grounded": True, "sources": []}))
    assert api_client.post("/api/analyze", json=ANALYSIS_BODY).status_code == 200
    response = api_client.post("/api/ask", json=ASK_BODY)
    assert response.status_code == 200 and response.json()["answer"] == "Grounded"


def test_rate_limit_counts_analyze_and_stream_in_one_bucket(api_client, monkeypatch):
    monkeypatch.setattr(expensive_limits, "ANALYSIS_LIMIT_PER_MINUTE", 1)
    monkeypatch.setattr(analysis, "_run_analysis", AsyncMock(return_value=_analysis_result()))
    first = api_client.post("/api/analyze", json=ANALYSIS_BODY)
    second = api_client.post("/api/analyze/stream", json=ANALYSIS_BODY)
    assert first.status_code == 200
    assert second.status_code == 429
    assert second.headers["retry-after"]


def test_ask_rate_limit_is_independent_and_has_retry_after(api_client, monkeypatch):
    monkeypatch.setattr(expensive_limits, "ASK_LIMIT_PER_MINUTE", 1)
    monkeypatch.setattr(analysis, "answer_report_question", AsyncMock(return_value={"answer": "ok", "grounded": True, "sources": []}))
    assert api_client.post("/api/ask", json=ASK_BODY).status_code == 200
    response = api_client.post("/api/ask", json=ASK_BODY)
    assert response.status_code == 429 and response.headers["retry-after"]


def test_overload_returns_503_without_calling_pipeline(api_client, monkeypatch):
    def reject():
        raise HTTPException(503, "busy", headers={"Retry-After": "2"})
    monkeypatch.setattr(expensive_limits, "acquire_slot", reject)
    mocked = AsyncMock()
    monkeypatch.setattr(analysis, "_run_analysis", mocked)
    response = api_client.post("/api/analyze", json=ANALYSIS_BODY)
    assert response.status_code == 503 and response.headers["retry-after"] == "2"
    mocked.assert_not_awaited()


def test_malformed_frameworks_fields_and_oversized_body_are_rejected(api_client):
    assert api_client.post("/api/analyze", json={}).status_code == 422
    assert api_client.post("/api/analyze", json={**ANALYSIS_BODY, "frameworks": ["invented"]}).status_code == 422
    assert api_client.post("/api/ask", json={**ASK_BODY, "frameworks_allowed": ["invented"]}).status_code == 422
    # Middleware's configured default is 256 KiB.
    response = api_client.post("/api/ask", content=b" " * (262144 + 1), headers={"content-type": "application/json"})
    assert response.status_code == 413


def test_all_ten_framework_keys_remain_valid():
    valid = {"idea": "test", "frameworks": sorted(analysis.FREE_FRAMEWORKS)}
    assert len(analysis.AnalysisRequest.model_validate(valid).frameworks) == 10
