import os
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routers import analysis, places
from agents.place_index import warm_place_index


class ExpensiveBodyLimitMiddleware:
    """Bound request buffering for expensive endpoints before JSON parsing."""
    PATHS = {"/api/analyze", "/api/analyze/stream", "/api/ask"}

    def __init__(self, app, max_bytes: int):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("path") not in self.PATHS:
            await self.app(scope, receive, send)
            return
        length = next((value for key, value in scope.get("headers", []) if key.lower() == b"content-length"), None)
        if length:
            try:
                too_large = int(length) > self.max_bytes
            except ValueError:
                too_large = True
            if too_large:
                await self._too_large(send)
                return
        chunks = []
        size = 0
        more = True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > self.max_bytes:
                await self._too_large(send)
                return
            chunks.append(chunk)
            more = message.get("more_body", False)
        body = b"".join(chunks)
        delivered = False

        async def replay():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)

    async def _too_large(self, send):
        body = b'{"detail":"Request body exceeds the maximum allowed size."}'
        await send({"type": "http.response.start", "status": 413,
                    "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
        await send({"type": "http.response.body", "body": body})


@asynccontextmanager
async def lifespan(_app):
    warm_place_index()
    yield


app = FastAPI(title="Groundly API", lifespan=lifespan)
try:
    _max_request_bytes = min(max(int(os.getenv("EXPENSIVE_MAX_REQUEST_BYTES", "262144")), 1024), 2097152)
except ValueError:
    _max_request_bytes = 262144
app.add_middleware(ExpensiveBodyLimitMiddleware, max_bytes=_max_request_bytes)


def allowed_origins_from_config(raw: str | None) -> list[str]:
    """Parse explicit frontend origins; never silently enable wildcard CORS."""
    if not raw or not raw.strip():
        return ["http://localhost:5173", "http://127.0.0.1:5173"]

    origins: list[str] = []
    for candidate in raw.split(","):
        origin = candidate.strip().rstrip("/")
        if not origin:
            continue
        parsed = urlsplit(origin)
        if (
            origin == "*"
            or parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.path
            or parsed.query
            or parsed.fragment
            or parsed.username
            or parsed.password
        ):
            raise ValueError(f"Invalid CORS origin: {candidate!r}")
        origins.append(origin)

    if not origins:
        raise ValueError("At least one explicit frontend origin must be configured.")
    return list(dict.fromkeys(origins))


_allowed_origins = allowed_origins_from_config(
    os.getenv("ALLOWED_ORIGINS") or os.getenv("ALLOWED_ORIGIN")
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

app.include_router(analysis.router, prefix="/api")
app.include_router(places.router, prefix="/api")

@app.get("/health")
def health():
    # routers.analysis puts the repo root on sys.path; reuse its import.
    return {"status": "ok", **analysis.llm_provider.provider_status()}

# Run locally: uvicorn main:app --reload
# Render runs this via: uvicorn main:app --host 0.0.0.0 --port $PORT
