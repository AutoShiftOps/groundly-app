# /api/analyze's business-mode request path: the camelCase
# mode/businessName/dataSourceUrl fields (matching exactly what frontend/
# src/App.tsx sends) actually reach agents.mississauga_data.query_directory
# and agents.rag_pipeline.run_pipeline, a rejected dataSourceUrl returns a
# real 400 with {"error": ...} (not FastAPI's default {"detail": ...}),
# and an idea-only request still works unchanged. No real OpenAI/ArcGIS
# calls -- run_pipeline and query_directory are both mocked.
from unittest.mock import AsyncMock

import routers.analysis as analysis_module


def _fake_pipeline_output(framework_tag, directory_context=None):
    return {
        "text": f"{framework_tag} analysis [1].",
        "citations": [{"index": 1, "source_url": "https://example.com", "source_title": "x", "similarity": 0.8}],
        "assumptions": ["a1", "a2"],
        "actions": ["ac1", "ac2"],
        "verification": {"verified": True, "unsupported_claims": []},
    }


def _install_fast_fakes(monkeypatch):
    async def fake_run_pipeline(query, framework_tag=None, directory_context=None, idea=None,
                                 industry=None, business_name=None, geography=None):
        return _fake_pipeline_output(framework_tag, directory_context)

    monkeypatch.setattr(analysis_module, "run_pipeline", fake_run_pipeline)
    monkeypatch.setattr(
        analysis_module, "synthesize_business_metrics",
        AsyncMock(return_value={k: None for k in
                                 ("market_size", "competitive_pressure", "customer_segment", "business_model_fit", "risk_flags")}),
    )


def test_idea_only_blank_geography_uses_global_scope_and_skips_directory(api_client, monkeypatch):
    _install_fast_fakes(monkeypatch)
    monkeypatch.setattr(
        analysis_module.mississauga_data, "query_directory",
        AsyncMock(side_effect=AssertionError("global scans must not query the Mississauga directory")),
    )

    resp = api_client.post("/api/analyze", json={
        "idea": "a peer-to-peer synthesizer rental marketplace",
        "frameworks": ["pestel"],
        "tier": "free",
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["directory_status"] is None
    assert data["geography"] == "Global"
    assert data["geography_defaulted"] is True
    assert data["rag_status"] == "grounded"
    assert data["results"]["pestel"]["assumptions"] == ["a1", "a2"]
    assert data["results"]["pestel"]["actions"] == ["ac1", "ac2"]


def test_business_mode_request_triggers_directory_lookup_with_camelcase_fields(api_client, monkeypatch):
    _install_fast_fakes(monkeypatch)
    captured = {}

    async def fake_query_directory(mode, business_name, idea, industry, geography, data_source_url):
        captured.update(mode=mode, business_name=business_name, idea=idea, industry=industry,
                         geography=geography, data_source_url=data_source_url)
        return {
            "status": "found", "matched_count": 1, "total_sector_count": None, "exact_match": True,
            "context_snippet": "Matched 1 exact record.",
            "citations": [{"source_title": "Directory", "source_url": "https://services6.arcgis.com/x", "snippet": "s", "similarity": None}],
        }

    monkeypatch.setattr(analysis_module.mississauga_data, "query_directory", fake_query_directory)

    resp = api_client.post("/api/analyze", json={
        "idea": "",
        "mode": "business",
        "businessName": "Food Mamba Catering",
        "industry": "Food & Beverage",
        "geography": "Mississauga, Ontario, Canada",
        "frameworks": ["pestel"],
        "tier": "free",
    })
    assert resp.status_code == 200
    data = resp.json()

    assert captured["mode"] == "business"
    assert captured["business_name"] == "Food Mamba Catering"
    assert captured["geography"] == "Mississauga, Ontario, Canada"

    assert data["directory_status"] == "found"
    assert data["directory_matches"] == 1
    assert data["directory_exact_match"] is True


def test_explicit_geography_is_not_marked_as_defaulted(api_client, monkeypatch):
    _install_fast_fakes(monkeypatch)
    captured = {}

    async def fake_query_directory(mode, business_name, idea, industry, geography, data_source_url):
        captured["geography"] = geography
        return {"status": "not_found", "matched_count": 0, "total_sector_count": None, "exact_match": False,
                "context_snippet": "", "citations": []}

    monkeypatch.setattr(analysis_module.mississauga_data, "query_directory", fake_query_directory)

    resp = api_client.post("/api/analyze", json={
        "idea": "a corner store loyalty app",
        "geography": "Mississauga, Ontario, Canada",
        "frameworks": ["pestel"],
        "tier": "free",
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["geography"] == "Mississauga, Ontario, Canada"
    assert data["geography_defaulted"] is False


def test_rejected_data_source_url_returns_400_with_error_key_not_detail(api_client, monkeypatch):
    _install_fast_fakes(monkeypatch)
    monkeypatch.setattr(
        analysis_module.mississauga_data, "query_directory",
        AsyncMock(side_effect=AssertionError("should never reach the directory lookup -- request must be rejected first")),
    )

    resp = api_client.post("/api/analyze", json={
        "idea": "a corner store loyalty app",
        "dataSourceUrl": "https://evil.example.com/not-allowed",
        "frameworks": ["pestel"],
        "tier": "free",
    })
    assert resp.status_code == 400
    body = resp.json()
    assert "error" in body, f"expected an 'error' key (frontend reads data.error), got: {body}"
    assert "detail" not in body
    assert "evil.example.com" in body["error"]


def test_non_mississauga_geography_skips_directory_lookup_entirely(api_client, monkeypatch):
    _install_fast_fakes(monkeypatch)
    monkeypatch.setattr(
        analysis_module.mississauga_data, "query_directory",
        AsyncMock(side_effect=AssertionError("directory lookup must not run for a non-Mississauga, Ontario, Canada target")),
    )

    resp = api_client.post("/api/analyze", json={
        "idea": "a corner store loyalty app",
        "geography": "Austin, TX, United States",
        "frameworks": ["pestel"],
        "tier": "free",
    })
    assert resp.status_code == 200
    assert resp.json()["directory_status"] is None


def test_bare_unique_city_is_resolved_to_canonical_place_before_analysis(api_client, monkeypatch):
    _install_fast_fakes(monkeypatch)
    directory = AsyncMock(return_value={
        "status": "not_found", "matched_count": 0, "total_sector_count": None,
        "exact_match": False, "context_snippet": "", "citations": [],
    })
    monkeypatch.setattr(
        analysis_module.mississauga_data, "query_directory", directory,
    )
    resp = api_client.post("/api/analyze", json={
        "idea": "a corner store loyalty app",
        "geography": "Mississauga",
        "frameworks": ["pestel"],
        "tier": "free",
    })
    assert resp.status_code == 200
    assert resp.json()["geography"] == "Mississauga, Ontario, Canada"
    assert resp.json()["geography_defaulted"] is False
    directory.assert_awaited_once()


def test_unresolvable_free_text_is_rejected_before_analysis(api_client, monkeypatch):
    _install_fast_fakes(monkeypatch)
    monkeypatch.setattr(
        analysis_module.mississauga_data, "query_directory",
        AsyncMock(side_effect=AssertionError("invalid geography must be rejected before lookup")),
    )
    resp = api_client.post("/api/analyze", json={
        "idea": "a corner store loyalty app",
        "geography": "nonsense 84729",
        "frameworks": ["pestel"],
        "tier": "free",
    })
    assert resp.status_code == 400
    assert "not uniquely recognized" in resp.json()["error"]


def test_business_context_reaches_every_requested_framework_query(api_client, monkeypatch):
    queries = []

    async def fake_run_pipeline(query, framework_tag=None, directory_context=None, idea=None,
                                industry=None, business_name=None, geography=None, **kwargs):
        queries.append((framework_tag, query, business_name))
        return _fake_pipeline_output(framework_tag, directory_context)

    monkeypatch.setattr(analysis_module, "run_pipeline", fake_run_pipeline)
    monkeypatch.setattr(analysis_module, "classify_market_category", AsyncMock(return_value="food"))
    monkeypatch.setattr(
        analysis_module, "synthesize_business_metrics",
        AsyncMock(return_value={k: None for k in
                                ("market_size", "competitive_pressure", "customer_segment", "business_model_fit", "risk_flags")}),
    )

    response = api_client.post("/api/analyze", json={
        "idea": "A family-owned caterer serving offices and weddings.",
        "mode": "business",
        "businessName": "Food Mamba Catering",
        "competitors": "Mamba Events; example.test",
        "analysis_question": "What can help us stand out?",
        "industry": "Food & Beverage",
        "frameworks": ["pestel", "swot", "tam"],
        "tier": "free",
    })

    assert response.status_code == 200
    assert {framework for framework, _, _ in queries} == {"pestel", "swot", "tam"}
    for framework, query, passed_name in queries:
        assert "Food Mamba Catering" in query
        assert "family-owned caterer serving offices and weddings" in query
        assert "Mamba Events; example.test" in query
        assert "What can help us stand out?" in query
        assert framework.upper() in query or framework == "tam" and "TAM/SAM/SOM" in query
        assert passed_name == "Food Mamba Catering"


def test_business_mode_name_only_is_supported(api_client, monkeypatch):
    _install_fast_fakes(monkeypatch)
    response = api_client.post("/api/analyze", json={
        "idea": "",
        "mode": "business",
        "businessName": "Northside Bakery",
        "frameworks": ["pestel"],
        "tier": "free",
    })
    assert response.status_code == 200


def test_business_mode_requires_meaningful_name_and_mode_is_typed(api_client, monkeypatch):
    _install_fast_fakes(monkeypatch)
    missing_name = api_client.post("/api/analyze", json={
        "idea": "Some description", "mode": "business", "businessName": " ",
        "frameworks": ["pestel"],
    })
    invalid_mode = api_client.post("/api/analyze", json={
        "idea": "Some description", "mode": "audit", "frameworks": ["pestel"],
    })
    assert missing_name.status_code == 422
    assert "business name" in str(missing_name.json()).lower()
    assert invalid_mode.status_code == 422
