import asyncio
from unittest.mock import AsyncMock

import pytest

from agents.place_index import (
    MISSISSAUGA_PLACE_ID,
    PlaceResolutionError,
    get_place,
    resolve_place_id,
    resolve_place_text,
    search_places,
)
from agents.mississauga_data import is_mississauga_scope, normalize_geography
from routers import analysis


@pytest.mark.parametrize(
    ("text", "expected_label"),
    [
        ("Atlanta, GA", "Atlanta, Georgia, United States"),
        ("Boston, MA", "Boston, Massachusetts, United States"),
        ("Chicago, IL", "Chicago, Illinois, United States"),
        ("Regina, SK", "Regina, Saskatchewan, Canada"),
        ("St. John's, NL", "St. John's, Newfoundland and Labrador, Canada"),
        ("Charlottetown, PE", "Charlottetown, Prince Edward Island, Canada"),
        ("Mississauga", "Mississauga, Ontario, Canada"),
        ("Mississauga, ON", "Mississauga, Ontario, Canada"),
        ("Mississauga, CA", "Mississauga, Ontario, Canada"),
        ("Mississauga, Ontario, Canada", "Mississauga, Ontario, Canada"),
        ("Toronto, ON", "Toronto, Ontario, Canada"),
        ("Austin, TX", "Austin, Texas, United States"),
        ("San Diego, CA", "San Diego, California, United States"),
        ("Paris, France", "Paris, Île-de-France, France"),
        ("London, UK", "London, England, United Kingdom"),
        ("Global", "Global"),
    ],
)
def test_free_text_resolves_to_canonical_geonames_label(text, expected_label):
    assert normalize_geography(text) == expected_label
    assert resolve_place_text(text)["label"] == expected_label


def test_blank_geography_stays_global_default_and_nonsense_fails_closed():
    assert normalize_geography(None) is None
    assert normalize_geography("   ") is None
    assert normalize_geography("Global (global default)") == "Global"
    with pytest.raises(PlaceResolutionError, match="not uniquely recognized"):
        resolve_place_text("nonsense 84729")


def test_standalone_ca_is_ambiguous_but_city_context_disambiguates():
    assert normalize_geography("San Diego, CA") == "San Diego, California, United States"
    with pytest.raises(PlaceResolutionError, match="ambiguous"):
        resolve_place_text("CA")


def test_bare_name_requires_uniqueness_across_city_region_and_country_types():
    with pytest.raises(PlaceResolutionError, match="ambiguous"):
        resolve_place_text("Ontario")
    assert resolve_place_text("Mississauga")["id"] == MISSISSAUGA_PLACE_ID


def test_search_returns_public_records_and_ranks_mississauga_for_prefix():
    result = search_places("missi", limit=8)
    assert result
    assert result[0] == {
        "id": MISSISSAUGA_PLACE_ID,
        "label": "Mississauga, Ontario, Canada",
        "type": "city",
        "country": "Canada",
        "country_code": "CA",
        "admin1_code": "ON",
    }
    assert all(set(p) == {"id", "label", "type", "country", "country_code", "admin1_code"} for p in result)
    assert len(search_places("missi", 8)) <= 8


def test_search_uses_city_names_instead_of_parent_regions_or_noisy_alternate_names():
    ca = search_places("ca", 8)
    assert [place["label"] for place in ca[:2]] == ["California, United States", "Canada"]

    missi = search_places("missi", 8)
    assert missi[0]["id"] == MISSISSAUGA_PLACE_ID
    assert all("Mississippi" not in place["label"] or place["label"].startswith("Mississippi") for place in missi)

    mississippi = search_places("mississippi", 8)
    assert mississippi[0]["label"] == "Mississippi, United States"
    assert any(place["label"] == "Mississippi Mills, Ontario, Canada" for place in mississippi)

    paris = search_places("par", 8)
    assert paris[0]["label"] == "Paris, Île-de-France, France"

    mont = search_places("mont", 8)
    assert all(place["label"] not in {"Austin, Texas, United States", "Sahiwal, Punjab, Pakistan"} for place in mont)


def test_server_resolves_id_not_client_metadata_and_rejects_unknown_ids():
    req = analysis.AnalysisRequest(
        idea="test idea",
        place_id=MISSISSAUGA_PLACE_ID,
        geography="Austin, Texas, United States",
        country="US",
        country_code="US",
        admin1_code="TX",
    )
    assert analysis._resolve_request_place(req)["label"] == "Mississauga, Ontario, Canada"
    with pytest.raises(PlaceResolutionError, match="not in the current place index"):
        resolve_place_id("999999999999")
    bad_req = analysis.AnalysisRequest(idea="test idea", place_id="999999999999")
    error = analysis._validation_error(bad_req)
    assert error is not None and error.status_code == 400


def test_only_canonical_mississauga_id_enables_local_directory():
    assert is_mississauga_scope("Mississauga, ON")
    assert is_mississauga_scope("Mississauga, Ontario, Canada")
    for other in ("Toronto, ON", "Mississauga, California, United States", "Ontario, Canada", "Global"):
        assert not is_mississauga_scope(other)


def test_blank_and_explicit_global_have_distinct_default_flags(monkeypatch):
    monkeypatch.setattr(analysis, "synthesize_business_metrics", AsyncMock(return_value={
        key: None for key in ("market_size", "competitive_pressure", "customer_segment", "business_model_fit", "risk_flags")
    }))
    blank = asyncio.run(analysis._run_analysis(analysis.AnalysisRequest(idea="a valid enough idea"), []))
    explicit = asyncio.run(analysis._run_analysis(analysis.AnalysisRequest(idea="a valid enough idea", place_id="global"), []))
    legacy = asyncio.run(analysis._run_analysis(analysis.AnalysisRequest(idea="a valid enough idea", geography="Global"), []))
    assert (blank.geography, blank.geography_defaulted) == ("Global", True)
    assert (explicit.geography, explicit.geography_defaulted) == ("Global", False)
    assert (legacy.geography, legacy.geography_defaulted) == ("Global", False)


def test_only_selected_mississauga_place_id_calls_directory(monkeypatch):
    calls = []

    async def fake_directory(**kwargs):
        calls.append(kwargs["geography"])
        return {"status": "not_found", "matched_count": 0, "exact_match": False,
                "name_search_attempted": False, "total_sector_count": 0}

    monkeypatch.setattr(analysis.mississauga_data, "query_directory", fake_directory)
    monkeypatch.setattr(analysis, "synthesize_business_metrics", AsyncMock(return_value={
        key: None for key in ("market_size", "competitive_pressure", "customer_segment", "business_model_fit", "risk_flags")
    }))
    req = analysis.AnalysisRequest(
        idea="a valid enough idea", place_id=MISSISSAUGA_PLACE_ID,
        geography="Austin, Texas, United States",
    )
    missi_report = asyncio.run(analysis._run_analysis(req, []))
    other_report = asyncio.run(analysis._run_analysis(analysis.AnalysisRequest(idea="another valid enough idea", place_id="6167865"), []))
    assert missi_report.geography == "Mississauga, Ontario, Canada"
    assert other_report.geography == "Toronto, Ontario, Canada"
    assert calls == ["Mississauga, Ontario, Canada"]
