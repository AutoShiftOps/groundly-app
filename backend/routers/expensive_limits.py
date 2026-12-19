"""Process-local controls for expensive public endpoints.

Peer identity uses only ASGI scope['client']; forwarded headers are deliberately
ignored. Limits are per worker process, not distributed across Render instances.
"""
from __future__ import annotations

import os
import threading
import time
from collections import OrderedDict, deque

from fastapi import HTTPException, Request

WINDOW_SECONDS = 60.0
MAX_CLIENTS = 2048


def _positive_env(name: str, default: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except (TypeError, ValueError):
        value = default
    return min(max(value, 1), maximum)


ANALYSIS_LIMIT_PER_MINUTE = _positive_env("ANALYSIS_RATE_LIMIT_PER_MINUTE", 5, 1000)
ASK_LIMIT_PER_MINUTE = _positive_env("ASK_RATE_LIMIT_PER_MINUTE", 20, 2000)
MAX_CONCURRENT = _positive_env("EXPENSIVE_MAX_CONCURRENT", 4, 256)
try:
    CONCURRENCY_WAIT_SECONDS = min(max(float(os.getenv("EXPENSIVE_CONCURRENCY_WAIT_SECONDS", "1")), 0.0), 30.0)
except ValueError:
    CONCURRENCY_WAIT_SECONDS = 1.0

_lock = threading.Lock()
_requests: dict[str, OrderedDict[str, deque[float]]] = {
    "analysis": OrderedDict(), "ask": OrderedDict()
}
_slots = threading.BoundedSemaphore(MAX_CONCURRENT)


def client_key(request: Request) -> str:
    client = request.scope.get("client")
    return str(client[0]) if client and client[0] else "unknown"


def check_rate_limit(bucket: str, request: Request, now: float | None = None) -> None:
    limit = ANALYSIS_LIMIT_PER_MINUTE if bucket == "analysis" else ASK_LIMIT_PER_MINUTE
    key = client_key(request)
    current = time.monotonic() if now is None else now
    with _lock:
        clients = _requests[bucket]
        entries = clients.get(key)
        if entries is None:
            entries = deque()
            clients[key] = entries
        else:
            clients.move_to_end(key)
        while entries and current - entries[0] >= WINDOW_SECONDS:
            entries.popleft()
        if len(entries) >= limit:
            retry = max(1, int(WINDOW_SECONDS - (current - entries[0])))
            raise HTTPException(429, "Rate limit exceeded. Please try again later.", headers={"Retry-After": str(retry)})
        entries.append(current)
        # Prune idle identities and enforce a hard memory bound.
        for stale_key, stale_entries in list(clients.items()):
            while stale_entries and current - stale_entries[0] >= WINDOW_SECONDS:
                stale_entries.popleft()
            if not stale_entries:
                clients.pop(stale_key, None)
        while len(clients) > MAX_CLIENTS:
            clients.popitem(last=False)


def acquire_slot() -> None:
    if not _slots.acquire(timeout=CONCURRENCY_WAIT_SECONDS):
        raise HTTPException(503, "Analysis service is busy. Please retry shortly.", headers={"Retry-After": "2"})


def release_slot() -> None:
    _slots.release()


def reset_for_tests() -> None:
    with _lock:
        for clients in _requests.values():
            clients.clear()
    # Tests should ensure no active request before invoking this helper.
