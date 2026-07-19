"""
StadiumPulse AI — FastAPI Backend
REST + SSE endpoints for Fan Copilot and Ops Command.
"""

import asyncio
import json
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional

# Load environment variables
load_dotenv()

# Local modules
from rag import (
    load_knowledge_base,
    build_embeddings,
    generate_chat_response,
    generate_matchday_plan,
    generate_navigation,
    generate_ops_answer,
    generate_incident_summary,
    generate_recommendation,
)
from simulation import CrowdSimulation

# --------------- Lifespan ---------------

sim = CrowdSimulation(speed=30.0)  # 30x speed — 1 real second ≈ 30 sim seconds

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: load KB + build embeddings. Shutdown: cleanup."""
    print("[STARTUP] Loading stadium knowledge base...")
    load_knowledge_base()
    print("[STARTUP] Building embeddings...")
    await build_embeddings()
    print("[STARTUP] Ready! StadiumPulse AI backend is live.")

    # Start simulation background task
    task = asyncio.create_task(_simulation_loop())
    yield
    task.cancel()


async def _simulation_loop():
    """Background loop that ticks the crowd simulation."""
    while True:
        sim.tick()
        await asyncio.sleep(1)

# --------------- App Setup ---------------

app = FastAPI(
    title="StadiumPulse AI",
    description="GenAI-powered stadium operations & fan experience backend",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --------------- Request Models ---------------

class ChatRequest(BaseModel):
    message: str
    language: Optional[str] = None
    history: Optional[list[dict]] = None

class MatchdayRequest(BaseModel):
    seat: str
    kickoff: str
    language: Optional[str] = None

class NavigateRequest(BaseModel):
    origin: str
    destination: str
    accessible: bool = False
    language: Optional[str] = None

class OpsQueryRequest(BaseModel):
    question: str

class IncidentRequest(BaseModel):
    reports: str

class SimControlRequest(BaseModel):
    match_minute: Optional[float] = None
    speed: Optional[float] = None

# --------------- SSE Helper ---------------

async def _sse_stream(generator):
    """Convert an async generator into SSE events."""
    try:
        async for chunk in generator:
            data = json.dumps({"text": chunk})
            yield f"data: {data}\n\n"
        yield "data: [DONE]\n\n"
    except Exception as e:
        error_data = json.dumps({"error": str(e)})
        yield f"data: {error_data}\n\n"
        yield "data: [DONE]\n\n"


async def _async_wrap(sync_gen):
    """Wrap a sync generator as async."""
    for item in sync_gen:
        yield item


# --------------- Fan Copilot Endpoints ---------------

@app.post("/api/chat")
async def chat(req: ChatRequest):
    """Fan Copilot — RAG-grounded multilingual chat with SSE streaming."""
    async def stream():
        async for chunk in generate_chat_response(
            message=req.message,
            history=req.history,
            language=req.language,
        ):
            data = json.dumps({"text": chunk})
            yield f"data: {data}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.post("/api/plan-matchday")
async def plan_matchday(req: MatchdayRequest):
    """Generate a personalized matchday timeline."""
    async def stream():
        async for chunk in generate_matchday_plan(
            seat=req.seat,
            kickoff=req.kickoff,
            language=req.language,
        ):
            data = json.dumps({"text": chunk})
            yield f"data: {data}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.post("/api/navigate")
async def navigate(req: NavigateRequest):
    """Indoor navigation between two POIs."""
    async def stream():
        async for chunk in generate_navigation(
            origin=req.origin,
            destination=req.destination,
            accessible=req.accessible,
            language=req.language,
        ):
            data = json.dumps({"text": chunk})
            yield f"data: {data}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


# --------------- Ops Command Endpoints ---------------

@app.get("/api/crowd/state")
async def crowd_state():
    """Get current crowd simulation snapshot."""
    return sim.get_state()


@app.get("/api/crowd/stream")
async def crowd_stream():
    """SSE stream of crowd simulation updates every 2 seconds."""
    async def stream():
        while True:
            state = sim.get_state()
            data = json.dumps(state)
            yield f"data: {data}\n\n"
            await asyncio.sleep(2)

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.post("/api/ops/query")
async def ops_query(req: OpsQueryRequest):
    """Natural-language query over ops data."""
    crowd = sim.get_state()

    async def stream():
        async for chunk in generate_ops_answer(
            question=req.question,
            crowd_state=crowd,
        ):
            data = json.dumps({"text": chunk})
            yield f"data: {data}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.post("/api/ops/summarize-incidents")
async def summarize_incidents(req: IncidentRequest):
    """Summarize raw incident reports into structured cards."""
    async def stream():
        async for chunk in generate_incident_summary(req.reports):
            data = json.dumps({"text": chunk})
            yield f"data: {data}\n\n"
        yield "data: [DONE]\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.get("/api/ops/recommendations")
async def get_recommendations():
    """Get current AI recommendations for zone alerts."""
    state = sim.get_state()
    recs = []

    for alert in state["alerts"]:
        if alert["level"] == "critical":
            rec_text = await generate_recommendation(
                zone_name=alert["zone_name"],
                density=alert["density"],
                trend=alert["trend"],
                throughput=alert["throughput"],
                nearby_zones=alert["nearby_zones"],
            )
            recs.append({
                "zone": alert["zone_name"],
                "density": alert["density"],
                "level": alert["level"],
                "recommendation": rec_text,
                "match_minute": alert["match_minute"],
            })

    return {"recommendations": recs}


# --------------- Simulation Control ---------------

@app.post("/api/sim/control")
async def sim_control(req: SimControlRequest):
    """Control the simulation (jump to minute, change speed)."""
    if req.match_minute is not None:
        sim.set_match_minute(req.match_minute)
    if req.speed is not None:
        sim.set_speed(req.speed)
    return {"status": "ok", "match_minute": sim.match_minute, "speed": sim.speed}


# --------------- Health ---------------

@app.get("/api/health")
async def health():
    """Health check endpoint."""
    has_key = bool(os.getenv("GEMINI_API_KEY"))
    return {
        "status": "healthy",
        "mode": "live" if has_key else "demo",
        "simulation": {
            "match_minute": round(sim.match_minute, 1),
            "speed": sim.speed,
            "phase": sim.get_state()["phase_label"],
        },
    }
