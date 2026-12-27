import asyncio
from unittest.mock import AsyncMock

from agents import claim_verifier, rag_pipeline


def test_cited_source_naming_business_is_distinguished_from_generic_citations():
    citations = [{"index": 1}]
    chunks = [{
        "source_title": "Tim Hortons menu and company overview",
        "chunk_text": "Tim Hortons operates restaurants and sells coffee and baked goods.",
    }]

    result = rag_pipeline._business_source_evidence("Tim Hortons", citations, chunks)

    assert result["status"] == "business_named_source"
    assert "does not verify its performance" in result["notice"]


def test_generic_coffee_and_competitor_sources_are_not_business_specific():
    citations = [{"index": 1}, {"index": 2}]
    chunks = [
        {"source_title": "Coffee shop industry trends", "chunk_text": "Coffee shops compete on convenience."},
        {"source_title": "Starbucks SWOT analysis", "chunk_text": "Starbucks operates a global coffee chain."},
    ]

    result = rag_pipeline._business_source_evidence("Tim Hortons", citations, chunks)

    assert result["status"] == "industry_context_only"
    assert "not verified facts about this business" in result["notice"]


def test_uncited_source_cannot_upgrade_business_specificity():
    citations = [{"index": 1}]
    chunks = [
        {"source_title": "Generic coffee market", "chunk_text": "Coffee market overview."},
        {"source_title": "Tim Hortons company facts", "chunk_text": "Tim Hortons was founded in Canada."},
    ]

    result = rag_pipeline._business_source_evidence("Tim Hortons", citations, chunks)

    assert result["status"] == "industry_context_only"
    assert result["cited_source_count"] == 1


def test_claim_verifier_rejects_a_claim_not_supported_by_its_citation(monkeypatch):
    monkeypatch.setattr(
        claim_verifier.llm_provider,
        "structured_completion",
        AsyncMock(return_value=({"claims": [{
            "claim_index": 0,
            "verdict": "unsupported",
            "reason": "the cited source discusses the industry, not the named business",
        }]}, "fixture-provider")),
    )

    result = asyncio.run(claim_verifier.verify_claims(
        "Tim Hortons has the largest local market share [1].",
        [{"index": 1}],
        context_chunks=[{"chunk_text": "Coffee shops compete through menu breadth and convenience."}],
    ))

    assert result["verified"] is False
    assert result["claims"][0]["verdict"] == "unsupported"
    assert "not the named business" in result["claims"][0]["reason"]


def test_narrative_cleanup_removes_malformed_fragments_without_rewriting_claims():
    malformed = "  Tim Hortons   offers coffee [1] .  [ ]  —  "

    cleaned = rag_pipeline._clean_report_narrative(malformed)

    assert cleaned == "Tim Hortons offers coffee [1]."
    assert rag_pipeline._clean_report_narrative("A useful claim and") == "A useful claim"
    assert rag_pipeline._clean_report_narrative("") == ""


def test_no_citations_are_reported_as_insufficient_business_evidence():
    result = rag_pipeline._business_source_evidence("Northside Bakery", [], [])

    assert result["status"] == "insufficient_evidence"
    assert "cannot validate" in result["notice"]


def test_swot_prompt_requires_business_specific_support_and_separates_industry_hypotheses():
    swot_suffix = rag_pipeline.STRUCTURED_FRAMEWORKS["swot"][0]
    pestel_suffix = rag_pipeline.STRUCTURED_FRAMEWORKS["pestel"][0]

    assert "explicitly supports" in swot_suffix
    assert "not as established" in swot_suffix
    assert "explicitly supports" not in pestel_suffix


def test_balanced_scorecard_prompt_reserves_metric_targets_for_source_reported_values():
    scorecard_suffix = rag_pipeline.STRUCTURED_FRAMEWORKS["balanced_scorecard"][0]

    assert "source explicitly reports that business's target" in scorecard_suffix
    assert "analyst-recommended target" in scorecard_suffix
    assert "label them as recommendations" in scorecard_suffix
