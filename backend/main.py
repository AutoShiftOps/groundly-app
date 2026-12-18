import os
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routers import analysis, places
from agents.place_index import warm_place_index


@asynccontextmanager
async def lifespan(_app):
    warm_place_index()
    yield

app = FastAPI(title="Groundly API", lifespan=lifespan)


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
        raise ValueError("At least one explicit CORS origin must be configured.")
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
