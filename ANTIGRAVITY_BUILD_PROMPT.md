# StadiumPulse AI — Antigravity Master Build Prompts

Paste these into the Antigravity agent in order. Prompt 1 builds the whole app, Prompt 2 deploys. Google free tier only (AI Studio Gemini key + Firebase Spark — no card needed).

**Before you start (2 min):**
1. Free Gemini key -> https://aistudio.google.com/apikey
2. Open THIS repo folder as the Antigravity workspace (it already contains `PRD.md` + `index.html`).

---

## PROMPT 1 — Build the full MVP (paste everything below)

You are building **StadiumPulse AI**, a GenAI stadium-operations platform for World Cup 2026, in THIS workspace. `PRD.md` is the spec. `index.html` is the FINISHED landing page — do not modify it; serve it as the site root. Work autonomously, do not stop to ask questions, make sensible choices and keep going. Must be demo-ready in under 60 minutes.

### Stack (free tier only — hard constraint)
- Vite + React + Tailwind. Routes: `/` (serve existing `index.html` as static landing), `/fan`, `/ops`.
- Gemini via `@google/genai` SDK, model `gemini-2.5-flash` (fallback `gemini-2.0-flash`). Key from `import.meta.env.VITE_GEMINI_API_KEY` (create `.env` placeholder + `.env.example`; never hardcode).
- `gemini-2.5-flash-lite` for ticker/summaries.
- No backend: call Gemini from the client (hackathon scope). All crowd data simulated client-side. No paid APIs, no Maps billing — venue map is inline SVG.

### App 1 — Fan Copilot (`/fan`, mobile-first)
1. Streaming chat. System prompt: official matchday assistant for "Estadio Azteca Demo Venue"; ALWAYS reply in the user's language (auto-detect); ground answers ONLY in the venue KB JSON; if unknown say so and point to nearest info desk; never route fans through zones with status `critical`; answers < 60 words.
2. `src/data/venue.json`: 8 zones (Gates A-D, North/South Concourse, Food Court, Medical) with id, name, type, capacity, density 0-1, status, neighbors[]; POIs: restrooms, prayer room, first aid, water refill, accessible lifts, info desks; 10 seeded FAQs.
3. Gemini function calling tools: `get_route(from,to)` (BFS over zone graph, skip critical zones, ETA at 60 m/min), `get_wait_times(zoneType)`, `get_zone_status(zoneId)`, `report_incident(category,text)`.
4. Inline SVG stadium map (oval + labeled zones); on `get_route`, highlight path + animate a dot along it.
5. Quick chips: "Nearest restroom" / "Food with shortest queue" / "Route to Gate C" / "Prayer room" / "Step-free route".
6. Accessibility toggle: high contrast, larger text, Web Speech API voice in/out (feature-detected, graceful fallback).
7. Multilingual suggestion chips: Spanish, French, Arabic, Japanese.

### App 2 — Ops Command (`/ops`, desktop dark)
1. Simulator: every 2 s random-walk each zone density; "Trigger Gate B surge" button ramps Gate B to 0.9 over ~10 s. Status: ok<0.6, warn<0.8, else critical.
2. Zone grid: green/amber/red density cards + 30-point sparkline each.
3. Zone critical -> alert banner -> auto-call Gemini with zone snapshot -> STRICT JSON `{"actions":[{"title","rationale","confidence","risk"}]}` (top 3, responseMimeType application/json) -> recommendation cards with **Apply** button.
4. Apply -> Action Log entry (timestamp, action, confidence, "Operator 1") -> decay that zone to ~0.5 over 8 s (visible cause-and-effect).
5. Ticker: every 20 s summarize recent sim events with the lite model into one line; scrolling ticker bar.
6. Incident triage: text (+ optional image, Gemini vision) -> strict JSON `{category, severity(1-3), zone, dispatchTeam, etaMin}` -> Incidents panel sorted by severity.
7. NL query box: "Which zones exceed 70%?" -> Gemini answers from live snapshot.

### Resilience (demo-critical)
- Wrap ALL Gemini calls: on error/quota -> labeled canned fallbacks per feature with a small "demo mode" badge. The demo must NEVER visibly break.
- In-memory cache for identical prompts; debounce; keep call volume inside free-tier RPM.

### Definition of done
- `npm run dev` clean; landing `/` CTAs link to `/fan` and `/ops`.
- Test A: "¿Dónde está la Puerta C?" -> Spanish reply + animated route.
- Test B: surge button -> critical alert -> 3 AI actions -> Apply -> density drops + log entry.
- Voice works in Chrome; `npm run build` passes.
- `README-DEV.md`: run + deploy in <= 5 steps.
Run these tests in the browser preview yourself and fix failures before declaring done.

---

## PROMPT 2 — Deploy (paste after Prompt 1 finishes)

Deploy this Vite app to Firebase Hosting (free Spark plan):
1. `npm run build`
2. `firebase init hosting` (public dir `dist`, SPA rewrites yes). If not logged in, give me the exact `firebase login` command and wait.
3. `firebase deploy --only hosting` -> give me the public URL.
4. Verify deployed URL: landing loads, `/fan` chat responds, `/ops` surge demo works. Fix and redeploy if not.
Fallback if Firebase auth is blocked: `npx vercel --prod` or netlify — whichever has least auth friction. A public URL is the only acceptable end state.

---

## Quick fixes

| Symptom | Fix |
|---|---|
| 429 / quota | Switch chat to `gemini-2.5-flash-lite`; demo-mode fallbacks cover the stage |
| Voice dead | Chrome + https/localhost only; else hide mic button |
| Deploy auth stuck | Screen-record local demo NOW, deploy after |

## Demo script (3 min)
1. Landing hero (10 s) -> 2. `/fan` Spanish gate question, route animates -> 3. Voice + accessibility -> 4. `/ops` surge -> AI actions -> Apply -> density falls -> 5. Incident triage -> 6. Close on $0 free-tier architecture.

**Record a backup video before demoing live.**
