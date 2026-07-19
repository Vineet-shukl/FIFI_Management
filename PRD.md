# StadiumPulse AI — Product Requirements Document

**Version:** 1.0 · **Date:** July 19, 2026 · **Status:** Hackathon MVP

---

## 1. Overview

**StadiumPulse AI** is a GenAI-powered operations & fan-experience copilot for FIFA World Cup 2026 venues. It gives fans a multilingual in-stadium assistant and gives organizers a real-time operational intelligence dashboard — navigation, crowd management, accessibility, and decision support in one platform.

### 1.1 Problem Statement

The 2026 World Cup spans 16 stadiums across 3 countries, with 100+ matches and ~6 million attendees speaking 50+ languages. Today:

- Fans get lost in unfamiliar stadiums, miss gates, and can't get help in their language.
- Venue staff are overwhelmed by repetitive questions (gates, parking, food, prayer rooms, accessibility).
- Organizers react to crowd surges *after* they happen instead of predicting them.
- Accessibility info (wheelchair routes, sensory rooms, assisted listening) is buried in PDFs.

### 1.2 Solution

A single web platform with two faces:

1. **Fan Copilot** — a multilingual GenAI chat assistant (text + voice) that answers venue questions, gives turn-by-turn indoor navigation guidance, translates announcements, and personalizes matchday plans.
2. **Ops Command** — a dashboard for staff/organizers with AI-summarized incident feeds, crowd-density heatmap simulation, gate-load predictions, and natural-language querying of operational data ("Which gates will exceed capacity at halftime?").

---

## 2. Goals & Non-Goals

### Goals (MVP — hackathon scope)
- G1: Multilingual fan Q&A grounded on stadium knowledge base (RAG).
- G2: Voice input/output for accessibility.
- G3: Simulated real-time crowd heatmap with AI-generated recommendations.
- G4: Natural-language ops queries with structured AI answers.
- G5: Deployable end-to-end on **Google Cloud free tier**.

### Non-Goals (post-hackathon)
- Real CCTV/computer-vision crowd counting.
- Native mobile apps (responsive web only).
- Ticketing integration.
- Real IoT sensor ingestion (simulated data for demo).

---

## 3. Target Users & Personas

| Persona | Description | Key Needs |
|---|---|---|
| **Fan (Ana, 34, Brazil)** | First time in US stadium, speaks Portuguese | Directions, food, restrooms, in her language |
| **Volunteer (Raj, 21)** | Answers 500 questions/shift | Instant accurate answers to share with fans |
| **Ops Manager (Dana, 45)** | Runs venue command center | Predict congestion, prioritize incidents |
| **Accessible fan (Omar, 60)** | Wheelchair user | Step-free routes, accessible seating info |

---

## 4. Core Features & Requirements

### 4.1 Fan Copilot (P0)
- **FR-1:** Chat UI answering venue questions via Gemini, grounded on a stadium KB (gates, food courts, restrooms, first aid, prayer rooms, parking, transit).
- **FR-2:** Auto-detect and reply in the user's language (50+ languages via Gemini's native multilingual capability).
- **FR-3:** Voice input (Web Speech API) and spoken responses (browser TTS) — zero-cost accessibility.
- **FR-4:** "Plan My Matchday" — generates a personalized timeline (arrival, gate, food, seat) from kickoff time + seat number.

### 4.2 Indoor Navigation Assist (P0)
- **FR-5:** Text-based turn-by-turn guidance between stadium POIs (from KB graph, narrated by Gemini).
- **FR-6:** Accessibility mode: step-free routes only, larger text, screen-reader-friendly.

### 4.3 Ops Command Dashboard (P1)
- **FR-7:** Simulated crowd-density heatmap over stadium zones, updating every few seconds.
- **FR-8:** Gemini-generated operational recommendations when zones exceed thresholds ("Open Gate D, redirect concourse B traffic").
- **FR-9:** Natural-language query box over ops data (gate throughput, incidents) → structured answers with reasoning.
- **FR-10:** AI incident summarizer: raw staff reports → prioritized, tagged incident cards.

### 4.4 Sustainability Insights (P2 — stretch)
- **FR-11:** AI tips on waste/energy shown to fans ("Refill station 40m ahead — skip the bottle").

---

## 5. Architecture (Google Cloud — Free Tier Only)

```
┌──────────────┐     ┌─────────────────────┐     ┌──────────────────────┐
│  Web Client   │────▶│ Cloud Run (backend)  │────▶│ Gemini API           │
│  (React/HTML) │     │  FastAPI / Node      │     │ (Google AI Studio    │
│  Firebase      │     │  - RAG orchestration │     │  free tier)          │
│  Hosting       │     │  - Sim data engine   │     └──────────────────────┘
└──────────────┘     │  - REST + SSE        │     ┌──────────────────────┐
                      └─────────────────────┘────▶│ Firestore (free tier) │
                                                   │  KB + incidents +     │
                                                   │  chat sessions        │
                                                   └──────────────────────┘
```

| Component | Google Service | Free Tier Basis |
|---|---|---|
| LLM (chat, RAG, summarization, translation) | **Gemini API** (`gemini-2.0-flash` via AI Studio key) | Free tier: generous RPM/day quota |
| Embeddings for RAG | **Gemini `text-embedding-004`** | Free tier |
| Backend API | **Cloud Run** | 2M requests/mo free |
| Database (KB, incidents, sessions) | **Firestore** | 1 GiB storage, 50K reads/day free |
| Static hosting + auth | **Firebase Hosting / Auth** | Spark plan (free) |
| Voice in/out | **Web Speech API** (browser) | $0 (client-side) |
| Maps context (venue location, transit) | **Google Maps Embed API** | Embed API is free unlimited |


**MVP simplification (90-min build):** the demo skips Cloud Run — the client calls the Gemini AI Studio key directly and simulates crowd data in-browser. Cloud Run/Firestore remain the target architecture post-hackathon. Build steps: `ANTIGRAVITY_BUILD_PROMPT.md`.

**Key design choice:** all AI calls route through the free AI Studio Gemini key; crowd data is simulated server-side so no paid sensor/vision APIs are needed. Entire demo runs at **$0**.

### 5.1 RAG Flow
1. Stadium KB (markdown/JSON docs: gates, POIs, policies, accessibility) → chunked → embedded with `text-embedding-004` → stored in Firestore (in-memory cosine search at this scale).
2. User query → embed → top-k chunks → Gemini with grounding prompt → answer in user's language.

### 5.2 Ops Simulation
- Deterministic + noise crowd model per zone (arrival curve, halftime surge, exit wave) keyed to match clock.
- Threshold breach → Gemini prompt with zone stats → actionable recommendation card.

---

## 6. UX Requirements

- **Landing page:** animated hero (stadium/pulse motif), two CTAs — "Fan Copilot" and "Ops Command".
- Mobile-first fan UI; desktop-first ops dashboard.
- Dark theme, high-contrast; WCAG 2.1 AA targets (focus states, aria labels, reduced-motion support).
- Language switcher + auto-detect; RTL support for Arabic.

---

## 7. Success Metrics

| Metric | Target (demo) |
|---|---|
| Fan question answered correctly from KB | ≥ 90% on 25-question eval set |
| Response latency (chat) | < 3s p50 |
| Languages demonstrated | ≥ 5 (EN, ES, PT, AR, HI) |
| Ops recommendation generated on surge | < 5s after threshold breach |
| Cloud cost | $0 (free tier only) |

---

## 8. Risks & Mitigations

| Risk | Mitigation |
|---|---|
| Gemini free-tier rate limits during demo | Cache common Q&A; exponential backoff; pre-warm answers |
| Hallucinated venue facts | Strict RAG grounding + "I don't know, ask staff at Gate A" fallback |
| No real crowd data | Clearly labeled high-fidelity simulation with realistic match-day curves |
| Time (hackathon) | P0 first: chat + RAG + heatmap sim; P1/P2 only if time remains |

---

## 9. Milestones (Hackathon Timeline)

1. **T+0:20** — Repo, landing page with hero animation, KB seeded.
2. **T+0:50** — Fan Copilot chat with Gemini RAG + multilingual.
3. **T+1:10** — Ops heatmap sim + AI recommendations.
4. **T+1:25** — Deploy to Firebase/Cloud Run, record demo flow.

---

## 10. Future Roadmap

- Vertex AI Vision on CCTV for real crowd counting.
- Live transit APIs + parking guidance.
- Wearable/queue-sensor ingestion via Pub/Sub.
- Organizer post-match AI reports (attendance, incidents, sustainability).
