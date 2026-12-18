from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routers import analysis, places
from agents.place_index import warm_place_index


@asynccontextmanager
async def lifespan(_app):
    warm_place_index()
    yield

app = FastAPI(title="Groundly API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # restrict to your Vercel domain in production
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(analysis.router, prefix="/api")
app.include_router(places.router, prefix="/api")

@app.get("/health")
def health():
    # routers.analysis puts the repo root on sys.path; reuse its import.
    return {"status": "ok", **analysis.llm_provider.provider_status()}

# Run locally: uvicorn main:app --reload
# Render runs this via: uvicorn main:app --host 0.0.0.0 --port $PORT
