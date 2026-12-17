"""Deterministic contracts for source attribution and structured framework completeness.

The fixtures below are synthetic, offline test data. Their ``source://`` identifiers
are deliberately not represented as public or vetted URLs; these tests cover the
framework/citation data path, not publisher authority, URL reachability, or freshness.
"""
from copy import deepcopy
from unittest.mock import AsyncMock
import asyncio

import pytest

from agents import rag_pipeline


# Explicit expected framework set: comparing only against the registry would let
# a missing framework silently disappear from both sides of a parity assertion.
EXPECTED_FRAMEWORKS = {
    "pestel", "swot", "tam", "bmc", "porter", "stp", "bcg",
    "value_chain", "balanced_scorecard", "ansoff",
}

CATEGORY_FRAMEWORKS = {
    "pestel": ("pestel_analysis", rag_pipeline.PESTEL_CATEGORIES),
    "swot": ("swot_analysis", rag_pipeline.SWOT_CATEGORIES),
    "bmc": ("bmc_canvas", rag_pipeline.BMC_CATEGORIES),
    "porter": ("porter_forces", rag_pipeline.PORTER_CATEGORIES),
    "stp": ("stp_analysis", rag_pipeline.STP_CATEGORIES),
    "value_chain": ("value_chain", rag_pipeline.VALUE_CHAIN_CATEGORIES),
    "balanced_scorecard": ("balanced_scorecard", rag_pipeline.BALANCED_SCORECARD_CATEGORIES),
}


def _category_payload(field_name, categories, *, scorecard=False):
    payload = {category: [] for category in categories}
    item = {
        "text": f"Fixture evidence supports {categories[0]}.",
        "citation_index": 1,
        "claim_type": "fact",
    }
    if scorecard:
        item.update({"metric_name": None, "metric_value": None, "target_value": None})
    payload[categories[0]] = [item]
    return {field_name: payload}


def _fixture(framework):
    if framework in CATEGORY_FRAMEWORKS:
        field_name, categories = CATEGORY_FRAMEWORKS[framework]
        value = _category_payload(
            field_name,
            categories,
            scorecard=(framework == "balanced_scorecard"),
        )
        if framework == "balanced_scorecard":
            point = value[field_name][categories[0]][0]
            point.update({
                "metric_name": "Annual recurring revenue",
                "metric_value": "$1.2M",
                "target_value": None,
            })
        chunk_text = f"Fixture context: {value[field_name][categories[0]][0]['text']} Annual recurring revenue is $1.2M."
    elif framework == "tam":
        value = {
            "market_sizing": {
                "tam": {
                    "value_usd": 1_200_000_000,
                    "label": "$1.2B",
                    "citation_index": 1,
                    "cagr_pct": 6.0,
                    "tier_description": "Canadian meal kit delivery market, 2025",
                },
                "sam": None,
                "som": None,
            }
        }
        chunk_text = (
            "Fixture context: the Canadian meal kit delivery market was valued at "
            "$1.2 billion in 2025 and grew at a 6% CAGR."
        )
    elif framework == "bcg":
        value = {
            "bcg_matrix": {
                "quadrant": "star",
                "market_growth_rate_pct": 12.0,
                "market_share_position": "Leading position in a fragmented test market",
                "citation_index": 1,
                "rationale": "The fixture provides both growth and position signals.",
            }
        }
        chunk_text = "Fixture context: this test market grows at 12% and is fragmented."
    elif framework == "ansoff":
        value = {
            "ansoff_matrix": {
                "quadrant": "market_penetration",
                "market_dimension": "existing",
                "product_dimension": "existing",
                "citation_index": 1,
                "rationale": "The fixture describes the current product in its served market.",
            }
        }
        chunk_text = "Fixture context: the existing product serves the existing customer market."
    else:  # pragma: no cover - guards this fixture table as frameworks evolve
        raise AssertionError(f"No fixture defined for {framework}")

    value.update({"narrative": "A representative fixture observation [1]."})
    value["assumptions"] = []
    value["actions"] = []
    return value, chunk_text


@pytest.mark.parametrize("framework", sorted(EXPECTED_FRAMEWORKS))
def test_each_framework_has_a_deterministic_evidence_and_completeness_contract(monkeypatch, framework):
    """Exercise actual structured dispatch, common fields, citation filtering, and output shape."""
    assert set(rag_pipeline.STRUCTURED_FRAMEWORKS) == EXPECTED_FRAMEWORKS
    suffix, field_name, schema_name, schema = rag_pipeline.STRUCTURED_FRAMEWORKS[framework]
    parsed, chunk_text = _fixture(framework)
    completion = AsyncMock(return_value=(deepcopy(parsed), "fixture-provider"))
    monkeypatch.setattr(rag_pipeline.llm_provider, "structured_completion", completion)

    chunk = {
        "chunk_text": chunk_text,
        "source_title": f"Synthetic {framework} fixture",
        "source_url": f"source://offline-fixture/{framework}",
        "confidence_score": 0.91,
        "similarity": 0.73,
    }
    kwargs = {"specific_category": "meal kit delivery", "parent_category": "meal kit services"} if framework == "tam" else {}
    result = asyncio.run(rag_pipeline.generate_with_citations(
        f"Analyze {framework} using only the supplied fixture.", [chunk], framework_tag=framework, **kwargs,
    ))

    assert completion.await_count == 1
    assert completion.call_args.kwargs["schema_name"] == schema_name
    assert completion.call_args.kwargs["schema"] == schema
    assert {"narrative", field_name, "assumptions", "actions"}.issubset(schema["required"])
    assert schema["additionalProperties"] is False
    assert result["text"] == parsed["narrative"]
    assert result["provider_used"] == "fixture-provider"
    assert result["assumptions"] == []
    assert result["actions"] == []
    assert result[field_name] is not None
    # Only a citation referenced in the narrative or structured field is exposed;
    # all source metadata is carried through without inventing provenance scores.
    assert result["citations"] == [{
        "index": 1,
        "source_url": f"source://offline-fixture/{framework}",
        "source_title": f"Synthetic {framework} fixture",
        "confidence_score": 0.91,
        "similarity": 0.73,
    }]

    if framework in CATEGORY_FRAMEWORKS:
        actual_field, categories = CATEGORY_FRAMEWORKS[framework]
        actual_categories = result[actual_field]
        assert set(actual_categories) == set(categories)
        assert actual_categories[categories[0]][0]["citation_index"] == 1
        assert actual_categories[categories[0]][0]["claim_type"] == "fact"
        assert actual_categories[categories[0]][0]["text"] in chunk_text
        # Empty means no supported point in this fixture; do not fill categories
        # merely to make a report appear complete.
        assert all(actual_categories[category] == [] for category in categories[1:])
    elif framework == "tam":
        market_sizing = result["market_sizing"]
        assert market_sizing["tam"]["value_usd"] == 1_200_000_000
        assert market_sizing["tam"]["citation_index"] == 1
        assert market_sizing["tam"]["cagr_pct"] == 6.0
        for tier in ("sam", "som"):
            assert market_sizing[tier]["value_usd"] is None
            assert market_sizing[tier]["citation_index"] is None
            assert market_sizing[tier]["cagr_pct"] is None
    elif framework == "bcg":
        assert result["bcg_matrix"]["quadrant"] == "star"
        assert result["bcg_matrix"]["market_growth_rate_pct"] == 12.0
    elif framework == "ansoff":
        assert result["ansoff_matrix"]["quadrant"] == "market_penetration"
        assert result["ansoff_matrix"]["market_dimension"] == "existing"
        assert result["ansoff_matrix"]["product_dimension"] == "existing"
    elif framework == "balanced_scorecard":
        point = result["balanced_scorecard"]["financial"][0]
        assert point["metric_name"] == "Annual recurring revenue"
        assert point["metric_value"] == "$1.2M"
        assert point["target_value"] is None


def test_missing_context_returns_insufficient_data_without_calling_structured_model(monkeypatch):
    completion = AsyncMock()
    monkeypatch.setattr(rag_pipeline.llm_provider, "structured_completion", completion)

    result = asyncio.run(rag_pipeline.generate_with_citations(
        "Analyze this idea", [], framework_tag="pestel",
    ))

    completion.assert_not_awaited()
    assert result["text"] == "Insufficient grounded data available for this section."
    assert result["citations"] == []
    assert "pestel_analysis" not in result
    assert result["assumptions"] == []
    assert result["actions"] == []


def test_public_url_shape_does_not_override_an_unsupported_claim_verdict(monkeypatch):
    """Public URL heuristics are not source-authority or claim-support judgments."""
    from agents import claim_verifier

    text = "A test claim says the market is worth $99B [1]."
    citations = [{"index": 1}]
    chunks = [{
        "chunk_text": "This fixture contains no market-size figure.",
        "source_url": "https://www.ontario.ca/page/electric-vehicles",
        "source_title": "Ontario information page",
    }]
    monkeypatch.setattr(
        claim_verifier.llm_provider,
        "structured_completion",
        AsyncMock(return_value=({"claims": [{
            "claim_index": 0,
            "verdict": "unsupported",
            "reason": "the cited text does not state this market-size figure",
        }]}, "fixture-provider")),
    )

    result = asyncio.run(claim_verifier.verify_claims(text, citations, context_chunks=chunks))

    assert result["verified"] is False
    assert result["claims"][0]["verdict"] == "unsupported"
    assert result["unsupported_claims"]
