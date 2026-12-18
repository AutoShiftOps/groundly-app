"""Public, bounded place autocomplete API."""
from __future__ import annotations

import os
import threading
import time
from collections import OrderedDict, deque

from fastapi import APIRouter, HTTPException, Query, Request

from agents.place_index import search_places

router = APIRouter()
_RATE_WINDOW_SECONDS = 60.0
_RATE_LIMIT_PER_MINUTE = max(1, int(os.getenv("PLACES_RATE_LIMIT_PER_MINUTE", "60")))
_RATE_LIMIT_MAX_CLIENTS = 2048
_rate_lock = threading.Lock()
_requests_by_client: OrderedDict[str, deque[float]] = OrderedDict()


def _check_rate_limit(client_key: str, now: float | None = None) -> None:
    current = time.monotonic() if now is None else now
    with _rate_lock:
        entries = _requests_by_client.get(client_key)
        if entries is None:
            entries = deque()
            _requests_by_client[client_key] = entries
        else:
            _requests_by_client.move_to_end(client_key)
        while entries and current - entries[0] >= _RATE_WINDOW_SECONDS:
            entries.popleft()
        if len(entries) >= _RATE_LIMIT_PER_MINUTE:
            raise HTTPException(status_code=429, detail="Place search rate limit exceeded. Try again in a minute.")
        entries.append(current)
        # Bound memory use if requests arrive from many distinct client IPs.
        while len(_requests_by_client) > _RATE_LIMIT_MAX_CLIENTS:
            _requests_by_client.popitem(last=False)


@router.get("/places")
def places(
    request: Request,
    q: str = Query(..., min_length=2, max_length=80),
    limit: int = Query(8, ge=1, le=8),
):
    """Search the local index; metadata in the query is never accepted as authoritative."""
    client_key = request.client.host if request.client else "unknown"
    _check_rate_limit(client_key)
    return {"places": search_places(q, limit)}
