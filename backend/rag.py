"""
StadiumPulse AI — RAG Pipeline
Loads stadium knowledge base, chunks, embeds, and retrieves grounded answers via Gemini.
"""

import json
import os
import re
import numpy as np
from pathlib import Path
from typing import Optional

# --------------- Configuration ---------------
KB_DIR = Path(__file__).parent / "knowledge_base"
EMBED_MODEL = "text-embedding-004"
CHAT_MODEL = "gemini-2.5-flash"
TOP_K = 5

# --------------- Global State ---------------
_chunks: list[dict] = []          # {"text": str, "source": str}
_embeddings: np.ndarray = None    # (N, dim) matrix
_genai_client = None

SYSTEM_PROMPT = """You are StadiumPulse AI, the official AI assistant for FIFA World Cup 2026 at MetLife Stadium.

RULES:
1. ONLY answer using the provided CONTEXT from the stadium knowledge base. Never invent facts.
2. If the context does not contain the answer, say: "I don't have that information. Please ask a staff member at Guest Services (Gate A or Gate E) or text HELP to +1-555-FIFA-26."
3. ALWAYS reply in the SAME LANGUAGE the user wrote in. Auto-detect their language.
4. Be concise, friendly, and helpful. Use relevant emoji sparingly.
5. For navigation questions, give step-by-step directions with distances.
6. For accessibility questions, always mention step-free routes and elevator options.
7. Include specific locations (section numbers, gate names, level numbers).
8. If someone asks about prohibited items, be clear but polite.

You are serving fans from 50+ countries — be culturally sensitive and welcoming."""

MATCHDAY_PROMPT = """You are StadiumPulse AI generating a personalized matchday timeline.

Given:
- Seat: {seat}
- Kickoff time: {kickoff}
- Stadium: MetLife Stadium

Using the CONTEXT about gates, food courts, and stadium layout, create a detailed timeline starting 3 hours before kickoff through 30 minutes after the match. Include:
1. Recommended arrival time
2. Best gate to enter (closest to their section)
3. Pre-match food/drink suggestion with location
4. When to be in seat
5. Halftime suggestions (restroom, food)
6. Post-match exit strategy

Reply in the user's language. Be specific with locations and times. Format as a clean timeline."""

NAV_PROMPT = """You are StadiumPulse AI providing indoor navigation.

Using the CONTEXT about the stadium layout and navigation paths, give turn-by-turn walking directions from "{origin}" to "{destination}".

Include:
- Total estimated walking distance and time (assume 1.2 m/s walking speed)
- Step-by-step directions with landmarks
- Whether the route is step-free / wheelchair accessible
- If not step-free, provide an accessible alternative route

If accessibility_mode is ON, ONLY provide step-free routes.

Reply in the user's language. Be clear and specific."""

OPS_QUERY_PROMPT = """You are StadiumPulse AI Ops Intelligence for MetLife Stadium command center.

Given the current CROWD STATE and STADIUM CONTEXT, answer the operator's question with:
1. A direct, structured answer
2. Supporting data points
3. Recommended actions if applicable
4. Confidence level (High/Medium/Low)

Be analytical, precise, and actionable. Use numbers and percentages."""

INCIDENT_PROMPT = """You are StadiumPulse AI Incident Summarizer for the MetLife Stadium ops team.

Given the following RAW STAFF REPORTS, create prioritized incident cards:

For each incident, provide:
- **Priority**: P1 (Critical — immediate action), P2 (High — respond within 10 min), P3 (Medium — monitor)
- **Tag**: One of [Medical, Security, Crowd, Facility, Weather, Other]
- **Title**: Brief descriptive title
- **Summary**: 1-2 sentence summary
- **Location**: Where in the stadium
- **Recommended Action**: What to do

Sort by priority (P1 first). Be concise and actionable.

RAW REPORTS:
{reports}"""

RECOMMENDATION_PROMPT = """You are StadiumPulse AI generating an operational recommendation.

A zone has breached its density threshold:
- Zone: {zone_name}
- Current density: {density}%
- Threshold: 85%
- Trend: {trend}
- Current throughput: {throughput} people/hr

Nearby zones: {nearby_zones}

Generate a brief, actionable recommendation (2-3 sentences) for the ops team. Include:
1. Immediate action (e.g., open gates, redirect traffic)
2. Reason/data backing
3. Expected impact

Be direct and operational."""


def _get_client():
    """Lazy-init the Gemini client."""
    global _genai_client
    if _genai_client is None:
        from google import genai
        api_key = os.getenv("GEMINI_API_KEY", "")
        if not api_key:
            return None
        _genai_client = genai.Client(api_key=api_key)
    return _genai_client


def _flatten_json(obj, prefix="", result=None):
    """Recursively flatten a JSON object into readable text chunks."""
    if result is None:
        result = []
    if isinstance(obj, dict):
        for key, value in obj.items():
            new_prefix = f"{prefix} > {key}" if prefix else key
            _flatten_json(value, new_prefix, result)
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            if isinstance(item, dict):
                # Try to get a name/id for context
                item_name = item.get("name", item.get("id", f"item {i+1}"))
                new_prefix = f"{prefix} > {item_name}"
                _flatten_json(item, new_prefix, result)
            else:
                result.append(f"{prefix}: {item}")
    else:
        result.append(f"{prefix}: {obj}")
    return result


def _chunk_text(text: str, max_chars: int = 600) -> list[str]:
    """Split text into chunks of roughly max_chars, breaking at sentence boundaries."""
    sentences = re.split(r'(?<=[.!?])\s+', text)
    chunks = []
    current = ""
    for sentence in sentences:
        if len(current) + len(sentence) > max_chars and current:
            chunks.append(current.strip())
            current = sentence
        else:
            current = current + " " + sentence if current else sentence
    if current.strip():
        chunks.append(current.strip())
    return chunks


def load_knowledge_base():
    """Load all KB JSON files, flatten, and chunk into passages."""
    global _chunks
    _chunks = []

    for json_file in KB_DIR.glob("*.json"):
        with open(json_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        source_name = json_file.stem.replace("_", " ").title()
        flat_lines = _flatten_json(data)

        # Group flat lines into coherent passages
        passage = ""
        for line in flat_lines:
            if len(passage) + len(line) > 500 and passage:
                _chunks.append({"text": passage.strip(), "source": source_name})
                passage = line
            else:
                passage = passage + "\n" + line if passage else line
        if passage.strip():
            _chunks.append({"text": passage.strip(), "source": source_name})

    print(f"[RAG] Loaded {len(_chunks)} chunks from {len(list(KB_DIR.glob('*.json')))} KB files")
    return _chunks


async def build_embeddings():
    """Embed all chunks using Gemini text-embedding-004."""
    global _embeddings
    client = _get_client()

    if client is None:
        print("[RAG] No API key — using random embeddings for demo mode")
        _embeddings = np.random.randn(len(_chunks), 768).astype(np.float32)
        # Normalize
        norms = np.linalg.norm(_embeddings, axis=1, keepdims=True)
        _embeddings = _embeddings / norms
        return

    texts = [c["text"] for c in _chunks]
    # Batch embed (API supports batches)
    batch_size = 50
    all_vecs = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i+batch_size]
        result = client.models.embed_content(
            model=EMBED_MODEL,
            contents=batch,
        )
        for emb in result.embeddings:
            all_vecs.append(emb.values)

    _embeddings = np.array(all_vecs, dtype=np.float32)
    norms = np.linalg.norm(_embeddings, axis=1, keepdims=True)
    _embeddings = _embeddings / (norms + 1e-10)
    print(f"[RAG] Embedded {len(_chunks)} chunks, dim={_embeddings.shape[1]}")


async def _embed_query(text: str) -> np.ndarray:
    """Embed a single query string."""
    client = _get_client()
    if client is None:
        vec = np.random.randn(768).astype(np.float32)
        return vec / np.linalg.norm(vec)

    result = client.models.embed_content(
        model=EMBED_MODEL,
        contents=[text],
    )
    vec = np.array(result.embeddings[0].values, dtype=np.float32)
    return vec / (np.linalg.norm(vec) + 1e-10)


async def retrieve(query: str, top_k: int = TOP_K) -> list[dict]:
    """Retrieve the most relevant KB chunks for a query."""
    if _embeddings is None or len(_chunks) == 0:
        return []

    q_vec = await _embed_query(query)
    scores = _embeddings @ q_vec
    top_indices = np.argsort(scores)[-top_k:][::-1]

    results = []
    for idx in top_indices:
        results.append({
            "text": _chunks[idx]["text"],
            "source": _chunks[idx]["source"],
            "score": float(scores[idx]),
        })
    return results


async def generate_chat_response(message: str, history: list[dict] = None, language: str = None):
    """Generate a RAG-grounded chat response. Yields text chunks for streaming."""
    client = _get_client()

    # Retrieve relevant context
    context_chunks = await retrieve(message)
    context_text = "\n\n---\n\n".join(
        [f"[Source: {c['source']}]\n{c['text']}" for c in context_chunks]
    )

    # Build messages
    system = SYSTEM_PROMPT
    if language:
        system += f"\n\nThe user's preferred language is: {language}. Reply in that language."

    user_msg = f"CONTEXT FROM STADIUM KNOWLEDGE BASE:\n{context_text}\n\n---\n\nUSER QUESTION: {message}"

    if client is None:
        # Demo mode — return a canned response
        yield _demo_response(message)
        return

    # Build conversation history for context
    contents = []
    if history:
        for h in history[-6:]:  # Last 6 messages for context window
            contents.append({
                "role": h.get("role", "user"),
                "parts": [{"text": h.get("content", "")}],
            })

    contents.append({
        "role": "user",
        "parts": [{"text": user_msg}],
    })

    response = client.models.generate_content_stream(
        model=CHAT_MODEL,
        contents=contents,
        config={
            "system_instruction": system,
            "temperature": 0.3,
            "max_output_tokens": 800,
        },
    )

    for chunk in response:
        if chunk.text:
            yield chunk.text


async def generate_matchday_plan(seat: str, kickoff: str, language: str = None):
    """Generate a personalized matchday plan."""
    client = _get_client()
    context_chunks = await retrieve(f"gate sections food court {seat}")
    context_text = "\n\n".join([c["text"] for c in context_chunks])

    prompt = MATCHDAY_PROMPT.format(seat=seat, kickoff=kickoff)
    user_msg = f"CONTEXT:\n{context_text}\n\n---\n\n{prompt}"

    if language:
        user_msg += f"\n\nReply in: {language}"

    if client is None:
        yield _demo_matchday(seat, kickoff)
        return

    response = client.models.generate_content_stream(
        model=CHAT_MODEL,
        contents=[{"role": "user", "parts": [{"text": user_msg}]}],
        config={"system_instruction": SYSTEM_PROMPT, "temperature": 0.4, "max_output_tokens": 1000},
    )
    for chunk in response:
        if chunk.text:
            yield chunk.text


async def generate_navigation(origin: str, destination: str, accessible: bool = False, language: str = None):
    """Generate turn-by-turn navigation."""
    client = _get_client()
    query = f"navigation from {origin} to {destination} step-free accessible elevator"
    context_chunks = await retrieve(query)
    context_text = "\n\n".join([c["text"] for c in context_chunks])

    prompt = NAV_PROMPT.format(origin=origin, destination=destination)
    if accessible:
        prompt += "\n\nACCESSIBILITY MODE: ON — only provide step-free routes."
    user_msg = f"CONTEXT:\n{context_text}\n\n---\n\n{prompt}"
    if language:
        user_msg += f"\n\nReply in: {language}"

    if client is None:
        yield _demo_navigation(origin, destination)
        return

    response = client.models.generate_content_stream(
        model=CHAT_MODEL,
        contents=[{"role": "user", "parts": [{"text": user_msg}]}],
        config={"system_instruction": SYSTEM_PROMPT, "temperature": 0.3, "max_output_tokens": 800},
    )
    for chunk in response:
        if chunk.text:
            yield chunk.text


async def generate_ops_answer(question: str, crowd_state: dict):
    """Answer an ops NL query with crowd state context."""
    client = _get_client()
    context_chunks = await retrieve(question)
    context_text = "\n\n".join([c["text"] for c in context_chunks])

    crowd_text = json.dumps(crowd_state, indent=2)
    user_msg = f"STADIUM CONTEXT:\n{context_text}\n\nCURRENT CROWD STATE:\n{crowd_text}\n\nOPERATOR QUESTION: {question}"

    if client is None:
        yield _demo_ops_answer(question)
        return

    response = client.models.generate_content_stream(
        model=CHAT_MODEL,
        contents=[{"role": "user", "parts": [{"text": user_msg}]}],
        config={"system_instruction": OPS_QUERY_PROMPT, "temperature": 0.3, "max_output_tokens": 800},
    )
    for chunk in response:
        if chunk.text:
            yield chunk.text


async def generate_incident_summary(raw_reports: str):
    """Summarize raw incident reports into structured cards."""
    client = _get_client()
    prompt = INCIDENT_PROMPT.format(reports=raw_reports)

    if client is None:
        yield _demo_incidents()
        return

    response = client.models.generate_content_stream(
        model=CHAT_MODEL,
        contents=[{"role": "user", "parts": [{"text": prompt}]}],
        config={"temperature": 0.2, "max_output_tokens": 1200},
    )
    for chunk in response:
        if chunk.text:
            yield chunk.text


async def generate_recommendation(zone_name: str, density: float, trend: str, throughput: int, nearby_zones: str):
    """Generate an AI ops recommendation for a threshold breach."""
    client = _get_client()
    prompt = RECOMMENDATION_PROMPT.format(
        zone_name=zone_name, density=round(density, 1),
        trend=trend, throughput=throughput, nearby_zones=nearby_zones,
    )

    if client is None:
        return f"⚠️ ALERT: {zone_name} at {density:.0f}% capacity. Recommend opening adjacent gates and redirecting foot traffic via concourse level. Monitor for next 5 minutes."

    response = client.models.generate_content(
        model=CHAT_MODEL,
        contents=[{"role": "user", "parts": [{"text": prompt}]}],
        config={"temperature": 0.4, "max_output_tokens": 300},
    )
    return response.text


# --------------- Demo Mode Responses ---------------

def _demo_response(message: str) -> str:
    msg = message.lower()
    if any(w in msg for w in ["gate c", "puerta c", "porta c", "بوابة", "गेट"]):
        return "🚪 **Gate C** is on the East Side at Ground Level. Enter and you'll find Food Court East 80m to your left. It's wheelchair accessible with a ramp. Nearest sections: 117-124."
    if any(w in msg for w in ["restroom", "bathroom", "baño", "banheiro", "حمام", "शौचालय"]):
        return "🚻 The nearest restroom is on Level 1. There are 4 restrooms on Level 1 (North near Section 104, East near Section 118, South near Section 136, West near Section 152). All Level 1 restrooms are wheelchair accessible."
    if any(w in msg for w in ["food", "eat", "comida", "comer", "طعام", "खाना"]):
        return "🍔 **Food Court East** (Level 1, near Section 120) has Burgers, Pizza, Tacos, Sushi, Halal Kitchen, and Vegan Bites. Opens 2 hours before kickoff. Fully accessible!"
    if any(w in msg for w in ["prayer", "pray", "mosque", "oración", "صلاة", "नमाज़"]):
        return "🕌 **Prayer Room A** is at Level 2, Room 215A (behind Section 215). Capacity: 30. Ablution facility available. Prayer mats and Qibla direction provided. Opens 3 hrs before kickoff."
    if any(w in msg for w in ["wheelchair", "accessible", "accesible", "silla de ruedas", "كرسي متحرك"]):
        return "♿ Gates A, B, C, D, E, G, and H are wheelchair accessible. Gate F has stairs only — use Gate E or G instead. Elevators E1-E4 connect all levels. Free wheelchairs at First Aid stations."
    return "👋 Welcome to MetLife Stadium! I can help you find gates, food, restrooms, prayer rooms, first aid, and navigate the stadium. Ask me anything! For emergencies, text HELP to +1-555-FIFA-26."


def _demo_matchday(seat: str, kickoff: str) -> str:
    return f"""⚽ **Your Matchday Plan — Seat {seat}**

🕐 **{kickoff} Kickoff**

📍 **3 hrs before** — Arrive at MetLife Stadium via NJ Transit (Meadowlands Line from Secaucus Junction)
🚪 **2.5 hrs before** — Enter through **Gate A** (North End) — closest to lower sections, wheelchair accessible
🎪 **2 hrs before** — Visit the **FIFA Family Fan Zone** outside Gate A (face painting, kids area)
🍔 **1.5 hrs before** — Grab food at **Food Court East** (Level 1, near Section 120) — try the Halal Kitchen or Vegan Bites
🪑 **45 min before** — Head to your seat (Section {seat}) — teams warming up!
⚽ **Kickoff!**
🚻 **Halftime** — Restroom at nearest concourse location, or grab snacks at the food court
📱 **Full time** — Exit via **Gate A** (follow staff directions). NJ Transit runs every 10 min post-match.

💡 *Tip: Download the FIFA app for live updates and bring a sealed 500ml water bottle (allowed through security).*"""


def _demo_navigation(origin: str, destination: str) -> str:
    return f"""🧭 **Directions: {origin} → {destination}**

📏 Estimated distance: ~180m | ⏱️ Walking time: ~2.5 minutes

**Step-by-step:**
1. From **{origin}**, head through the main concourse
2. Follow signs along the concourse (well-lit, flat path)
3. Continue straight for approximately 120m
4. Turn left at the intersection
5. **{destination}** will be on your right (60m ahead)

♿ **Accessibility:** This route is fully step-free and wheelchair accessible.

💡 *Need help? Ask any steward in a yellow vest, or text HELP to +1-555-FIFA-26.*"""


def _demo_ops_answer(question: str) -> str:
    return """📊 **Ops Analysis**

Based on current crowd simulation data:

**Answer:** The East Concourse and Gate Plaza A are currently experiencing the highest density levels (72% and 68% respectively). At the current rate of increase, the East Concourse is projected to reach 85% capacity approximately 15 minutes before halftime.

**Recommended Actions:**
1. Pre-position additional stewards at East Concourse junctions
2. Prepare to open auxiliary Gate D for overflow
3. Activate digital signage directing fans to West Concourse food options

**Confidence:** Medium — based on simulated projection models.

**Data Points:**
- East Concourse: 72% ↑ (trending up at +3%/min)
- Gate Plaza A: 68% ↑
- West Concourse: 45% → (stable)
- Gate Plaza B: 38% ↓"""


def _demo_incidents() -> str:
    return """🚨 **Incident Summary — 3 Active Reports**

---

**🔴 P1 — CRITICAL | Medical**
**Title:** Fan collapse near Section 118
**Location:** East Concourse, Level 1, Section 118
**Summary:** Adult male collapsed near food court area. Bystanders providing assistance. No AED deployed yet.
**Action:** Dispatch medical team immediately. Nearest AED at East Concourse Section 120. Clear path for stretcher access.

---

**🟠 P2 — HIGH | Crowd**
**Title:** Congestion building at Gate B entry
**Location:** Gate B, Northeast Corner
**Summary:** Entry queue exceeding 200 people, wait time estimated at 15+ minutes. Fans becoming restless.
**Action:** Open additional screening lane. Redirect overflow to Gate C (140m south, currently at 40% throughput).

---

**🟡 P3 — MEDIUM | Facility**
**Title:** Restroom out of service
**Location:** Level 1, North Concourse (R1, near Section 104)
**Summary:** Plumbing issue reported. Cleaning crew notified.
**Action:** Place out-of-service signage. Direct fans to East Concourse restroom (R2, Section 118, 120m away)."""
