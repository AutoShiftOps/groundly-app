import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Literal
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, field_validator, model_validator

# Allow importing the sibling top-level 'agents' package (repo_root/agents)
# when running backend as its own working directory (e.g. `cd backend && uvicorn main:app`).
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from agents.rag_pipeline import run_pipeline, classify_market_category, STRUCTURED_FRAMEWORKS  # noqa: E402
from agents.synthesis import synthesize_business_metrics  # noqa: E402
from agents.report_qa import answer_report_question  # noqa: E402
from agents import mississauga_data  # noqa: E402
from agents import llm_provider  # noqa: E402
from agents.place_index import PlaceResolutionError, resolve_place_id, resolve_place_text  # noqa: E402
from routers.progress import StageProgress  # noqa: E402
from routers import expensive_limits  # noqa: E402

logger = logging.getLogger(__name__)

router = APIRouter()

# GitHub issue #11: Porter's Five Forces added here as a real, working
# framework. There's no actual paid-tier billing/gating infrastructure in
# this codebase yet (req.tier is just an unchecked string) -- "free" here
# really means "the set of frameworks that actually work", so a built and
# verified framework goes in this set rather than sitting fully working
# but permanently unreachable behind a gate that doesn't exist. Revisit
# once real tier/billing logic exists.
#
# GitHub issue #16 (Ansoff Matrix) was the last of the original 6
# "paid tier" M6 frameworks (docs/milestones.md) -- all 6 are now real
# and in this set. Once actual tier/billing logic exists, this set
# stops being "everything that works" and needs to actually split by
# what a free vs paid *account* can request, not by what's been built.
FREE_FRAMEWORKS = {"pestel", "swot", "tam", "bmc", "porter", "stp", "bcg", "value_chain", "balanced_scorecard", "ansoff"}

# Extra structured-output fields (agents/rag_pipeline.py's
# STRUCTURED_FRAMEWORKS, Phase 1 for market_sizing + Phase 3 for the
# rest) that get forwarded into each framework's result -- each only
# present on a pipeline_output for its own framework_tag.
#
# Derived from STRUCTURED_FRAMEWORKS itself (each entry's field_name,
# index 1) rather than hand-duplicated as a separate hardcoded tuple --
# that duplication is exactly what silently dropped porter_forces from
# every response after Porter's Five Forces was added to
# STRUCTURED_FRAMEWORKS but this tuple wasn't updated to match (GitHub
# issue #11's real-call verification caught it: porter_forces came back
# null in the API response even though the model generated it correctly
# -- see tests/backend/unit/test_structured_result_keys.py). Deriving it
# means the next framework added to STRUCTURED_FRAMEWORKS can't
# reintroduce the same class of bug by forgetting a second list.
STRUCTURED_RESULT_KEYS = tuple(field_name for _suffix, field_name, _schema_name, _schema in STRUCTURED_FRAMEWORKS.values())

# tam's query label is "TAM/SAM/SOM", not bare "TAM" -- confirmed live:
# the bare "TAM analysis" wording (sent as both the retrieval embedding
# query AND the LLM's user-turn QUESTION text) anchored the model on TAM
# alone, causing it to skip sam/som in market_sizing even when the
# CONTEXT contained clean, unambiguous, well-attributed dollar figures
# for both (confirmed via a real EV-charging call: one retrieved chunk
# contained both a "$330-$670 million" SAM figure and an "$8-15 million"
# SOM figure in full, yet the raw model response returned
# "sam":null,"som":null). Changing this one word fixed it 3/3 in real
# re-tests, with retrieval quality improving rather than degrading (top
# similarity 0.655 -> 0.6661) since the corpus's own seed content is
# titled "TAM/SAM/SOM Analysis Source". Every other framework's wording
# is unchanged.
QUERY_FRAMEWORK_LABELS = {"tam": "TAM/SAM/SOM"}


def build_analysis_query(
    idea: str,
    framework: str,
    industry: str | None = None,
    geography: str | None = None,
    *,
    mode: str = "idea",
    business_name: str | None = None,
    competitors: str | None = None,
    analysis_question: str | None = None,
) -> str:
    # docs/PHASE_5_SPEC.md C1: previously led with the framework name
    # ("PESTEL analysis for: <idea>"), which biased both local embedding
    # retrieval and the Tavily fallback toward generic framework-
    # methodology content instead of the actual idea topic. Idea leads
    # now; framework is trailing context, not the dominant term.
    label = QUERY_FRAMEWORK_LABELS.get(framework, framework.upper())
    if mode == "business":
        name = (business_name or "").strip()
        description = idea.strip()
        subject = name or description
        query = f"Existing business {subject} — {label} competitive position review"
        if description and description.casefold() != subject.casefold():
            query += f" | business description: {description}"
        if competitors:
            query += f" | competitors suggested by owner (verify with sources): {competitors.strip()}"
        if analysis_question:
            query += f" | founder question: {analysis_question.strip()}"
    else:
        query = f"{idea} — {label} analysis"
    if industry:
        query += f" | industry: {industry}"
    if geography:
        query += f" | geography: {geography}"
    return query


class AnalysisRequest(BaseModel):
    # Business mode can operate from businessName alone (legacy clients may
    # submit an empty idea), so only cap length rather than requiring text.
    idea: str = Field(max_length=4000)
    # GitHub "unify backend" follow-up: these 4 camelCase fields match
    # exactly what frontend/src/App.tsx already sends on every /api/analyze
    # call (mode/businessName/dataSourceUrl were previously silently
    # dropped by pydantic's default extra="ignore" behavior -- declaring
    # them here is what actually wires them up).
    mode: Literal["idea", "business"] = "idea"
    businessName: str | None = Field(default=None, max_length=300)
    industry: str | None = Field(default=None, max_length=200)
    geography: str | None = Field(default=None, max_length=200)
    competitors: str | None = Field(default=None, max_length=600)
    analysis_question: str | None = Field(default=None, max_length=600)
    # New clients send only this canonical index ID. Legacy clients may still
    # send `geography`; when both are present the server trusts the ID only.
    place_id: str | None = Field(default=None, max_length=64)
    # Only an https:// URL on a real City of Mississauga/Esri ArcGIS
    # open-data host is accepted -- validated in analyze() below via
    # agents.mississauga_data.validate_data_source_url(), which raises
    # 400 for anything else before any network call is made.
    dataSourceUrl: str | None = Field(default=None, max_length=2048)
    frameworks: list[str] = Field(default_factory=lambda: ["pestel", "swot", "tam", "bmc", "porter", "stp", "bcg", "value_chain", "balanced_scorecard", "ansoff"], max_length=10)
    tier: str = Field(default="free", max_length=32)  # "free" or "paid"

    @field_validator("businessName", "competitors", "analysis_question", mode="before")
    @classmethod
    def normalize_optional_text(cls, value):
        if isinstance(value, str):
            return value.strip() or None
        return value

    @model_validator(mode="after")
    def business_mode_requires_name(self):
        if self.mode == "business" and (not self.businessName or len(self.businessName) < 2):
            raise ValueError("Enter a business name with at least 2 characters for a business comparison.")
        return self

    @field_validator("frameworks")
    @classmethod
    def supported_frameworks_only(cls, frameworks):
        if any(framework not in FREE_FRAMEWORKS for framework in frameworks):
            raise ValueError("Unsupported framework")
        return frameworks


class AnalysisResponse(BaseModel):
    stage: str
    frameworks_requested: list[str]
    frameworks_allowed: list[str]
    results: dict
    verification: dict
    business_metrics: dict  # Phase 2 of docs/BUSINESS_METRICS_SPEC.md; keys: market_size, competitive_pressure, customer_segment, business_model_fit, risk_flags -- each a dict or None
    # Real City of Mississauga open-data lookup. None whenever the
    # country-qualified target is not Mississauga, Ontario, Canada.
    directory_status: str | None = None  # "found" | "sector_context" | "not_found" | None
    directory_matches: int | None = None
    directory_exact_match: bool | None = None
    directory_name_search_attempted: bool | None = None
    directory_total_sector: int | None = None
    # Whole-report retrieval-health summary: "grounded" if at least one
    # framework ended up with a real citation (vector-matched or
    # directory), "unavailable" if none did. Never fabricated -- computed
    # from the same citations the frontend itself sees, not a separate
    # guess.
    rag_status: str | None = None
    # The canonical scope actually used. Blank geography is a global scan;
    # explicit Global is not marked as defaulted.
    geography: str = "Global"
    geography_defaulted: bool = False
    # unify/3-gemini: "gemini" | "openai" | "mixed" across every
    # framework actually requested, computed from each framework's own
    # verification.provider_used (agents/llm_provider.py.overall_provider) --
    # never a guess, and never itself fabricated when a framework has
    # no provider_used at all (e.g. "insufficient grounded data",
    # which made no LLM call).
    provider_used: str | None = None


def _allowed_frameworks(req: AnalysisRequest) -> list[str]:
    # Enforce free-tier framework gating server-side (never trust frontend toggles alone)
    if req.tier == "free":
        return [f for f in req.frameworks if f in FREE_FRAMEWORKS]
    return req.frameworks


def _validation_error(req: AnalysisRequest) -> JSONResponse | None:
    if req.dataSourceUrl:
        try:
            mississauga_data.validate_data_source_url(req.dataSourceUrl)
        except mississauga_data.DataSourceUrlError as exc:
            # {"error": ...}, not FastAPI's default {"detail": ...} --
            # frontend/src/App.tsx reads `data.error` on a non-ok response
            # (the same shape the AI Studio source's server.ts used for
            # its own 400s), so this must match that shape to actually
            # surface the real message instead of falling back to a
            # generic one.
            return JSONResponse(status_code=400, content={"error": str(exc)})
    try:
        _resolve_request_place(req)
    except PlaceResolutionError as exc:
        return JSONResponse(status_code=400, content={"error": str(exc)})
    return None


def _resolve_request_place(req: AnalysisRequest):
    """Resolve an ID or legacy string using the checked-in server index."""
    if req.place_id is not None:
        return resolve_place_id(req.place_id)
    return resolve_place_text(req.geography)


async def _run_analysis(
    req: AnalysisRequest, allowed: list[str], progress: StageProgress | None = None,
) -> AnalysisResponse:
    """The whole analysis, shared by /analyze and /analyze/stream so both
    produce the identical report. `progress`, when given, is told about
    each step only once that step has really finished."""
    # Blank geography preserves the existing global default. A selected
    # place ID, including explicit Global, is resolved only by this server.
    resolved_place = _resolve_request_place(req)
    geography_defaulted = resolved_place is None
    resolved_geography = resolved_place["label"] if resolved_place else "Global"

    # TAM's market-category classification starts right away, alongside
    # the directory lookup and the other frameworks' retrieval -- only
    # TAM's own pipeline waits for it. "reading" is done once it is.
    category_task = (
        asyncio.create_task(classify_market_category(req.idea, req.industry, req.businessName))
        if "tam" in allowed else None
    )

    async def finish_reading():
        if category_task:
            await category_task
        if progress:
            progress.stage_done("reading")

    reading_task = asyncio.create_task(finish_reading())

    # Local municipal data is only relevant for the explicitly qualified
    # Mississauga, Ontario, Canada target. Never infer this from GTA,
    # Ontario alone, or an unqualified/similarly named place.
    directory_result = None
    if mississauga_data.is_mississauga_scope(resolved_geography):
        directory_result = await mississauga_data.query_directory(
            mode=req.mode,
            business_name=req.businessName,
            idea=req.idea,
            industry=req.industry,
            geography=resolved_geography,
            data_source_url=req.dataSourceUrl,
        )

    results = {}
    verification = {}

    async def run_framework(framework: str):
        kwargs = {}
        if framework == "tam" and category_task:
            kwargs["market_category"] = await category_task
        if progress:
            kwargs["on_progress"] = progress.step_done
        return await run_pipeline(
            build_analysis_query(
                req.idea, framework, req.industry, resolved_geography,
                mode=req.mode, business_name=req.businessName,
                competitors=req.competitors, analysis_question=req.analysis_question,
            ),
            framework_tag=framework, directory_context=directory_result,
            idea=req.idea, industry=req.industry, business_name=req.businessName, geography=resolved_geography,
            **kwargs,
        )

    # Run every requested framework's pipeline concurrently. Every
    # framework gets the same directory_result -- it was fetched once
    # above, not once per framework.
    pipeline_outputs = await asyncio.gather(*(run_framework(framework) for framework in allowed))
    await reading_task

    for framework, pipeline_output in zip(allowed, pipeline_outputs):
        results[framework] = {
            "text": pipeline_output["text"],
            "citations": pipeline_output["citations"],
            "assumptions": pipeline_output.get("assumptions", []),
            "actions": pipeline_output.get("actions", []),
        }
        if "business_evidence" in pipeline_output:
            results[framework]["business_evidence"] = pipeline_output["business_evidence"]
        for key in STRUCTURED_RESULT_KEYS:
            if key in pipeline_output:
                results[framework][key] = pipeline_output[key]
        verification[framework] = pipeline_output["verification"]

    # No new retrieval -- reuses the results dict just built above. Never
    # allowed to turn a successful framework run into a 500: any failure
    # here degrades to "not enough data" for every synthesized card
    # (see synthesize_business_metrics()'s own try/except), and if even
    # that call itself somehow raises, business_metrics degrades to all-None
    # here rather than losing the whole response.
    try:
        business_metrics = await synthesize_business_metrics(req.idea, results, allowed)
    except Exception:
        business_metrics = {key: None for key in
                             ("market_size", "competitive_pressure", "customer_segment", "business_model_fit", "risk_flags")}

    has_any_real_citation = any(results[fw]["citations"] for fw in allowed)
    rag_status = "grounded" if has_any_real_citation else "unavailable"

    providers_used = [verification[fw]["provider_used"] for fw in allowed if verification[fw].get("provider_used")]
    overall_provider_used = llm_provider.overall_provider(providers_used) if providers_used else None

    response = AnalysisResponse(
        stage="finalizing",
        frameworks_requested=req.frameworks,
        frameworks_allowed=allowed,
        results=results,
        verification=verification,
        business_metrics=business_metrics,
        directory_status=directory_result["status"] if directory_result else None,
        directory_matches=directory_result["matched_count"] if directory_result else None,
        directory_exact_match=directory_result["exact_match"] if directory_result else None,
        directory_name_search_attempted=directory_result.get("name_search_attempted", False) if directory_result else None,
        directory_total_sector=directory_result["total_sector_count"] if directory_result else None,
        rag_status=rag_status,
        geography=resolved_geography,
        geography_defaulted=geography_defaulted,
        provider_used=overall_provider_used,
    )
    if progress:
        progress.stage_done("building")
    return response


@router.post("/analyze", response_model=AnalysisResponse)
async def analyze(req: AnalysisRequest, request: Request):
    expensive_limits.check_rate_limit("analysis", request)
    error = _validation_error(req)
    if error:
        return error
    await asyncio.to_thread(expensive_limits.acquire_slot)
    try:
        return await _run_analysis(req, _allowed_frameworks(req))
    finally:
        expensive_limits.release_slot()


# Seconds between keep-alive lines while the pipeline is quiet, so idle
# proxies don't drop the connection.
STREAM_KEEPALIVE_SECONDS = 10.0
_STREAM_END = object()


@router.post("/analyze/stream")
async def analyze_stream(req: AnalysisRequest, request: Request):
    """Same body and same final report as /analyze, streamed as
    newline-delimited JSON: stage events in pipeline order as each step
    really finishes, then {"type": "result", "report": ...} (or
    {"type": "error", "error": ...}). A rejected request is a plain 400,
    same as /analyze, before any streaming starts."""
    expensive_limits.check_rate_limit("analysis", request)
    error = _validation_error(req)
    if error:
        return error
    await asyncio.to_thread(expensive_limits.acquire_slot)
    allowed = _allowed_frameworks(req)
    queue: asyncio.Queue = asyncio.Queue()
    progress = StageProgress(total=len(allowed), emit=queue.put_nowait)

    async def run():
        try:
            response = await _run_analysis(req, allowed, progress)
            queue.put_nowait({"type": "result", "report": response.model_dump(mode="json")})
        except Exception:
            logger.exception("analyze_stream: analysis failed")
            queue.put_nowait({"type": "error", "error": "Analysis service could not complete this request."})
        finally:
            queue.put_nowait(_STREAM_END)
            expensive_limits.release_slot()

    async def lines():
        task = asyncio.create_task(run())
        try:
            while True:
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=STREAM_KEEPALIVE_SECONDS)
                except asyncio.TimeoutError:
                    yield '{"type":"keepalive"}\n'
                    continue
                if item is _STREAM_END:
                    break
                yield json.dumps(item) + "\n"
        finally:
            # Client went away mid-run: stop the pipeline instead of
            # finishing work nobody will read.
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    return StreamingResponse(
        lines(),
        media_type="application/x-ndjson",
        # no-transform / X-Accel-Buffering: ask any proxy in front (nginx,
        # Render's edge, CDNs) to pass lines through instead of buffering.
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@router.get("/frameworks")
def list_frameworks():
    # Not called by the frontend anywhere yet (checked) -- but was stale
    # and actively wrong (listed porter/stp as paid, plus several
    # never-planned names) at the point Porter's Five Forces/STP moved
    # into FREE_FRAMEWORKS. Fixed while touching this file for that same
    # change rather than leaving a second silently-drifting list, same
    # concern as STRUCTURED_RESULT_KEYS above. "paid" reflects the
    # remaining GitHub-tracked M6 frameworks (issues #13-16) not yet
    # built, using the same short-key convention as the ones that are.
    return {
        "free": sorted(FREE_FRAMEWORKS),
        "paid": [],
    }


# GitHub issue #20 ("Ask AI"). Deliberately takes the report's own
# already-generated results dict (the same shape AnalysisResponse.results
# returned from /analyze) rather than a report ID -- there's no report
# persistence in this codebase yet (see GitHub issue #21, still open),
# so the frontend is the only thing holding a completed report right
# now. This endpoint does no new retrieval of its own; it only re-reads
# the text the /analyze call already produced (see agents/report_qa.py).
class AskRequest(BaseModel):
    idea: str = Field(min_length=1, max_length=4000)
    question: str = Field(min_length=1, max_length=2000)
    results: dict = Field(max_length=10)  # same shape as AnalysisResponse.results
    frameworks_allowed: list[str] = Field(max_length=10)

    @field_validator("frameworks_allowed")
    @classmethod
    def supported_frameworks_only(cls, frameworks):
        if any(framework not in FREE_FRAMEWORKS for framework in frameworks):
            raise ValueError("Unsupported framework")
        return frameworks


class AskResponse(BaseModel):
    answer: str
    grounded: bool
    sources: list[dict]  # [{framework, citation_index, source_title, source_url}, ...]


@router.post("/ask", response_model=AskResponse)
async def ask(req: AskRequest, request: Request):
    expensive_limits.check_rate_limit("ask", request)
    await asyncio.to_thread(expensive_limits.acquire_slot)
    try:
        result = await answer_report_question(req.idea, req.results, req.frameworks_allowed, req.question)
        return AskResponse(**result)
    finally:
        expensive_limits.release_slot()
