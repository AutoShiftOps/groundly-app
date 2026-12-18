"""GeoNames-backed canonical place index and conservative geography resolver."""
from __future__ import annotations

import gzip
import json
import re
import unicodedata
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any

INDEX_PATH = Path(__file__).resolve().parents[1] / "data" / "place_index.json.gz"
MISSISSAUGA_PLACE_ID = "6075357"
_NON_SEARCH_CHARACTERS = re.compile(r"[^a-z0-9]+")


class PlaceResolutionError(ValueError):
    """A text geography is unknown or ambiguous in the checked-in index."""


def _fold(value: str) -> str:
    if value.isascii():
        ascii_value = value.casefold()
    else:
        normalized = unicodedata.normalize("NFKD", value)
        ascii_value = "".join(ch for ch in normalized if not unicodedata.combining(ch)).casefold()
    return _NON_SEARCH_CHARACTERS.sub(" ", ascii_value).strip()


@lru_cache(maxsize=1)
def _load_index() -> dict[str, Any]:
    try:
        with gzip.open(INDEX_PATH, "rt", encoding="utf-8") as stream:
            data = json.load(stream)
    except OSError as exc:
        raise RuntimeError(f"Place index unavailable at {INDEX_PATH}") from exc
    places = data.get("places")
    if not isinstance(places, list) or not places:
        raise RuntimeError("Place index has no place records")
    return data


def index_metadata() -> dict[str, Any]:
    return _load_index()["metadata"]


def warm_place_index() -> None:
    """Build normalized lookup maps before serving autocomplete requests."""
    _lookups()


def _places() -> list[dict[str, Any]]:
    return _load_index()["places"]


def _make_aliases(place: dict[str, Any]) -> set[str]:
    raw = [place.get("name", ""), place.get("ascii_name", ""), place.get("label", "")]
    raw.extend(place.get("alternates", []))
    raw.extend(place.get("aliases", []))
    if place.get("admin1_name"):
        raw.append(place["admin1_name"])
    if place.get("admin1_code"):
        raw.append(place["admin1_code"])
    aliases = set()
    for value in raw:
        if value:
            normalized = _fold(str(value))
            if normalized:
                aliases.add(normalized)
    return aliases


@lru_cache(maxsize=1)
def _lookups() -> dict[str, Any]:
    places = _places()
    by_id: dict[str, dict[str, Any]] = {}
    aliases_by_id: dict[str, set[str]] = {}
    by_alias: dict[str, dict[str, list[dict[str, Any]]]] = {
        "city": {}, "region": {}, "country": {}, "global": {}
    }
    countries_by_code: dict[str, set[str]] = {}
    regions_by_location: dict[tuple[str, str], dict[str, Any]] = {}
    prefix_index: dict[str, list[tuple[str, dict[str, Any]]]] = defaultdict(list)
    for place in places:
        place_id = str(place["id"])
        by_id[place_id] = place
        aliases = _make_aliases(place)
        aliases_by_id[place_id] = aliases
        kind = place.get("type")
        if kind in by_alias:
            for alias in aliases:
                by_alias[kind].setdefault(alias, []).append(place)
        if kind == "country" and place.get("country_code"):
            countries_by_code[place["country_code"]] = aliases
        elif kind == "region" and place.get("country_code") and place.get("admin1_code"):
            regions_by_location[(place["country_code"], place["admin1_code"])] = place
        for alias in aliases:
            if len(alias) >= 2:
                prefix_index[alias[:2]].append((alias, place))
    return {
        "places": places,
        "by_id": by_id,
        "aliases_by_id": aliases_by_id,
        "by_alias": by_alias,
        "countries_by_code": countries_by_code,
        "regions_by_location": regions_by_location,
        "prefix_index": prefix_index,
    }


def get_place(place_id: str) -> dict[str, Any] | None:
    wanted = str(place_id).strip()
    if not wanted:
        return None
    return _lookups()["by_id"].get(wanted)


def public_place(place: dict[str, Any]) -> dict[str, Any]:
    """Expose the minimum canonical record required by clients."""
    return {
        "id": str(place["id"]),
        "label": place["label"],
        "type": place["type"],
        "country": place.get("country"),
        "country_code": place.get("country_code"),
        "admin1_code": place.get("admin1_code"),
    }


def _place_aliases(place: dict[str, Any]) -> set[str]:
    aliases = _lookups()["aliases_by_id"].get(str(place.get("id")))
    return aliases if aliases is not None else _make_aliases(place)


def _country_aliases(country_code: str | None) -> set[str]:
    if not country_code:
        return set()
    return _lookups()["countries_by_code"].get(country_code, set())


def search_places(query: str, limit: int = 8) -> list[dict[str, Any]]:
    """Return deterministic prefix matches; callers must bound query/limit."""
    normalized = _fold(query)
    if len(normalized) < 2:
        return []
    best_by_id: dict[str, tuple[tuple, dict[str, Any]]] = {}
    for alias, place in _lookups()["prefix_index"].get(normalized[:2], []):
        if not alias.startswith(normalized):
            continue
        place_id = str(place["id"])
        exact = 0 if normalized in _place_aliases(place) or _fold(place.get("label", "")) == normalized else 1
        kind_order = {"city": 0, "region": 1, "country": 2, "global": 3}.get(place.get("type"), 4)
        # Typing the explicit global name puts the global choice first.
        if place.get("type") == "global" and normalized in {"global", "global market", "worldwide"}:
            kind_order = -1
        score = (exact, kind_order, -int(place.get("population", 0)), _fold(place.get("label", "")), str(place["id"]))
        previous = best_by_id.get(place_id)
        if previous is None or score < previous[0]:
            best_by_id[place_id] = (score, place)
    matches = sorted(best_by_id.values(), key=lambda item: item[0])
    return [public_place(place) for _score, place in matches[:limit]]


def _city_matches(name: str) -> list[dict[str, Any]]:
    wanted = _fold(name)
    return _lookups()["by_alias"]["city"].get(wanted, [])


def _region_matches(name: str) -> list[dict[str, Any]]:
    wanted = _fold(name)
    return _lookups()["by_alias"]["region"].get(wanted, [])


def _country_matches(name: str) -> list[dict[str, Any]]:
    wanted = _fold(name)
    return _lookups()["by_alias"]["country"].get(wanted, [])


def _city_matches_qualifiers(place: dict[str, Any], qualifiers: list[str]) -> bool:
    if not qualifiers:
        return True
    country_aliases = _country_aliases(place.get("country_code"))
    region_aliases = set()
    if place.get("admin1_name"):
        region_aliases.add(_fold(place["admin1_name"]))
    if place.get("admin1_code"):
        region_aliases.add(_fold(place["admin1_code"]))
    region = _lookups()["regions_by_location"].get((place.get("country_code"), place.get("admin1_code")))
    if region:
        region_aliases.update(_place_aliases(region))
    options: list[set[str]] = []
    for qualifier in qualifiers:
        token = _fold(qualifier)
        roles = set()
        if token and token in region_aliases:
            roles.add("region")
        if token and token in country_aliases:
            roles.add("country")
        if not roles:
            return False
        options.append(roles)
    if len(options) == 1:
        return bool(options[0])
    if len(options) != 2:
        return False
    return ("region" in options[0] and "country" in options[1]) or ("country" in options[0] and "region" in options[1])


def _suggestion_text(query: str) -> str:
    suggestions = search_places(query, 3)
    labels = [place["label"] for place in suggestions]
    if labels:
        return " Suggestions include: " + "; ".join(labels) + "."
    return " Search the place list and select a suggestion."


def resolve_place_text(value: str | None) -> dict[str, Any] | None:
    """Resolve legacy/free-text input only when a unique indexed identity exists."""
    text = (value or "").strip()
    if not text:
        return None
    normalized = _fold(text)
    global_place = get_place("global")
    if normalized in {_fold(alias) for alias in (global_place or {}).get("aliases", ["global", "global market", "worldwide"])}:
        return global_place

    parts = [part.strip() for part in text.split(",") if part.strip()]
    if len(parts) >= 2:
        cities = [p for p in _city_matches(parts[0]) if _city_matches_qualifiers(p, parts[1:])]
        if len(cities) == 1:
            return cities[0]
        if len(cities) > 1:
            raise PlaceResolutionError("This city name matches multiple places in the indexed coverage. Add a region or country." + _suggestion_text(text))
        if len(parts) == 2:
            regions = [
                p for p in _region_matches(parts[0])
                if _fold(parts[1]) in _country_aliases(p.get("country_code"))
            ]
            if len(regions) == 1:
                return regions[0]
            if len(regions) > 1:
                raise PlaceResolutionError("This region label matches multiple places in the indexed coverage. Select a suggestion." + _suggestion_text(text))

    # A bare name is accepted only when unique across all indexed identity
    # types. This keeps Ontario/California/CA from silently choosing a city,
    # province, state, or country just because one type was checked first.
    city_candidates = _city_matches(text)
    other_candidates = _country_matches(text) + _region_matches(text)
    unique = {str(place["id"]): place for place in [*city_candidates, *other_candidates]}
    if len(unique) == 1:
        return next(iter(unique.values()))
    if len(unique) > 1:
        raise PlaceResolutionError("This location label is ambiguous. Specify a country or choose a place suggestion." + _suggestion_text(text))

    raise PlaceResolutionError(
        "This location is not uniquely recognized in the local place index. Select a suggestion or specify a more complete place name."
        + _suggestion_text(text)
    )


def resolve_place_id(place_id: str | None) -> dict[str, Any] | None:
    if place_id is None:
        return None
    place = get_place(place_id)
    if place is None:
        raise PlaceResolutionError("The selected place ID is not in the current place index. Search again and choose a current suggestion.")
    return place
