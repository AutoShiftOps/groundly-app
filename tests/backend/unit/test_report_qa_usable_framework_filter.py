# GitHub issue #20: Ask AI. Unit coverage for the deterministic parts of
# agents/report_qa.py that don't require a live OpenAI call --
# _usable() (same has-real-grounding filter as synthesis.py's _usable())
# and _ask_schema()'s shape. The actual grounded-vs-not LLM behavior is
# covered by real-call verification (see the issue's closing comment),
# same as every other framework in this project.
import asyncio
from unittest.mock import AsyncMock

from agents import report_qa
from agents.report_qa import _usable, _ask_schema


def test_usable_requires_framework_in_allowed_list():
    results = {"swot": {"text": "x", "citations": [{"index": 1}]}}
    assert _usable("swot", results, allowed=["swot"]) is True
    assert _usable("swot", results, allowed=["pestel"]) is False


def test_usable_requires_real_citations():
    results = {"swot": {"text": "x", "citations": []}}
    assert _usable("swot", results, allowed=["swot"]) is False


def test_usable_requires_real_text():
    results = {"swot": {"text": "", "citations": [{"index": 1}]}}
    assert _usable("swot", results, allowed=["swot"]) is False


def test_usable_false_for_framework_missing_from_results():
    assert _usable("swot", results={}, allowed=["swot"]) is False


def test_ask_schema_enum_matches_frameworks_needed():
    schema = _ask_schema(["pestel", "swot"])
    framework_enum = schema["properties"]["sources"]["items"]["properties"]["framework"]["enum"]
    assert framework_enum == ["pestel", "swot"]


def test_ask_schema_requires_answer_grounded_sources():
    schema = _ask_schema(["swot"])
    assert schema["required"] == ["answer", "grounded", "sources"]


def test_sparse_citation_indexes_resolve_by_identity_not_array_position(monkeypatch):
    parsed = {
        "answer": "The market claim is sourced.",
        "grounded": True,
        "sources": [{"framework": "tam", "citation_index": 3}],
    }
    completion = AsyncMock(return_value=(parsed, "openai"))
    monkeypatch.setattr(report_qa.llm_provider, "structured_completion", completion)
    results = {
        "tam": {
            "text": "The report references [1] and [3].",
            "citations": [
                {"index": 1, "source_title": "First", "source_url": "https://first.example"},
                {"index": 3, "source_title": "Third", "source_url": "https://third.example"},
            ],
        },
    }

    response = asyncio.run(report_qa.answer_report_question("idea", results, ["tam"], "Which source?"))

    assert response["sources"] == [{
        "framework": "tam",
        "citation_index": 3,
        "source_title": "Third",
        "source_url": "https://third.example",
    }]


def test_unknown_sparse_citation_index_does_not_fall_through_to_another_source(monkeypatch):
    parsed = {
        "answer": "The source is uncertain.",
        "grounded": True,
        "sources": [{"framework": "tam", "citation_index": 2}],
    }
    monkeypatch.setattr(report_qa.llm_provider, "structured_completion", AsyncMock(return_value=(parsed, "openai")))
    results = {
        "tam": {
            "text": "The report references [1] and [3].",
            "citations": [
                {"index": 1, "source_title": "First", "source_url": "https://first.example"},
                {"index": 3, "source_title": "Third", "source_url": "https://third.example"},
            ],
        },
    }

    response = asyncio.run(report_qa.answer_report_question("idea", results, ["tam"], "Which source?"))

    assert response["sources"] == [{
        "framework": "tam",
        "citation_index": None,
        "source_title": None,
        "source_url": None,
    }]
