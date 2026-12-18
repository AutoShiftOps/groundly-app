from routers import places as places_router


def test_places_search_returns_canonical_records(api_client):
    response = api_client.get("/api/places", params={"q": "missi", "limit": 8})
    assert response.status_code == 200
    records = response.json()["places"]
    assert records[0] == {
        "id": "6075357",
        "label": "Mississauga, Ontario, Canada",
        "type": "city",
        "country": "Canada",
        "country_code": "CA",
        "admin1_code": "ON",
    }
    assert len(records) <= 8
    assert all(set(record) == {"id", "label", "type", "country", "country_code", "admin1_code"} for record in records)


def test_places_search_bounds_query_and_limit(api_client):
    assert api_client.get("/api/places", params={"q": "a"}).status_code == 422
    assert api_client.get("/api/places", params={"q": "x" * 81}).status_code == 422
    assert api_client.get("/api/places", params={"q": "missi", "limit": 0}).status_code == 422
    assert api_client.get("/api/places", params={"q": "missi", "limit": 9}).status_code == 422
    one = api_client.get("/api/places", params={"q": "missi", "limit": 1})
    assert one.status_code == 200 and len(one.json()["places"]) == 1


def test_places_search_enforces_per_client_rate_limit(api_client, monkeypatch):
    monkeypatch.setattr(places_router, "_RATE_LIMIT_PER_MINUTE", 2)
    places_router._requests_by_client.clear()
    assert api_client.get("/api/places", params={"q": "missi"}).status_code == 200
    assert api_client.get("/api/places", params={"q": "missi"}).status_code == 200
    limited = api_client.get("/api/places", params={"q": "missi"})
    assert limited.status_code == 429
    assert "rate limit" in limited.json()["detail"].lower()
    places_router._requests_by_client.clear()
