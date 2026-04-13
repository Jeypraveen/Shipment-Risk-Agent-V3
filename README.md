# Shipment Risk Platform — Updated Project

A full-stack shipment risk intelligence system: FastAPI backend + React/Vite frontend.

---

## Architecture

```
DB shipment snapshot → External API signal retrieval → Risk scoring → LLM synthesis → Frontend display
```

All three transport modes are supported: **sea**, **road**, **air**.

---

## How to Run

### Backend (Python 3.11+)

```bash
cd backend/
pip install -r requirements.txt

# Copy and fill in your credentials
cp .env.example .env   # (or edit .env directly)

# Required env vars:
# SUPABASE_URL=https://xxxxx.supabase.co
# SUPABASE_KEY=your-anon-key
# GROQ_API_KEY=your-groq-key           (optional — uses rule-based fallback if absent)
# REDIS_URL=redis://localhost:6379      (optional — disables caching if absent)

uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**DB setup**: Run `supabase_schema.sql` then `supabase_seed_v2.sql` in your Supabase SQL editor.

### Frontend (Node 18+)

```bash
cd frontend/
cp .env.example .env   # set VITE_API_BASE_URL if backend is not on 127.0.0.1:8000

npm install
npm run dev
# Open http://localhost:5173
```

---

## Changelog — Files Modified

### Backend

| File | Change |
|------|--------|
| `app/models/schemas.py` | Added `war_risk_score`, `conflict_threat_level` to `LiveSignals`; added truck/flight snapshot fields to `ShipmentData`; added `model_config = {"extra": "ignore"}` so future DB columns don't crash Pydantic |
| `app/services/scoring.py` | Added war/conflict risk hard-override and additive scoring logic. Vessels in active conflict zones (score ≥ 0.7) now floor the risk at 88; scores ≥ 0.5 floor at 75 |
| `app/services/llm.py` | Sea prompt now includes: explicit current vessel position block, geopolitical/conflict signal block (war risk %, conflict threat %, piracy %). LLM receives full context to generate Hormuz-aware reasoning |
| `app/api/routes.py` | Sea pipeline: (1) resolves current vessel lat/lon from DB snapshot to pass as context to news fetch; (2) populates `war_risk_score` and `conflict_threat_level` on `LiveSignals`; (3) exposes both in `signals_summary` for the frontend |
| `app/services/signals/news.py` | Added `_is_in_hormuz()` bounding-box helper; `fetch_news()` now accepts optional `vessel_lat`/`vessel_lon` — Hormuz enrichment triggers when the **vessel's current position** is in the strait, not just when the destination port code matches; all fallback return paths now include `conflict_threat_level` |
| `app/services/database.py` | `_normalize_row()` now sets safe `None` defaults for all truck/flight snapshot fields so they deserialise cleanly regardless of whether the DB column exists yet |
| `app/services/flight_scorer.py` | Fixed broken conditional `signals.cargo.hazmat_class if hasattr(signals, 'cargo')` that would raise `AttributeError`; replaced with clean `if signals.airspace_restriction:` |

### Frontend

| File | Change |
|------|--------|
| `src/types/shipment.ts` | Added `war_risk_score`, `conflict_threat_level`, `piracy_threat_level` to `SignalsSummary` interface |
| `src/components/SignalsPanel.tsx` | Sea mode now conditionally renders War Risk, Conflict Threat, and Piracy signal cards when values are > 0 |
| `src/lib/api.ts` | `BASE_URL` now reads from `VITE_API_BASE_URL` env var with fallback to `127.0.0.1:8000` |
| `.env.example` | New file — documents `VITE_API_BASE_URL` variable |

---

## Pipeline Correctness — Hormuz Case (H2001)

For shipment **H2001** (LNG carrier at lat=26.556, lon=56.290 — Strait of Hormuz):

1. DB snapshot position `(26.556, 56.290)` is loaded → used as `vessel_position` with `source=db_snapshot`
2. `_is_in_hormuz(26.556, 56.290)` returns `True` → news query switches to Hormuz/naval-conflict terms
3. `war_risk_score ≥ 0.7` returned by news → sea scorer overrides final score to ≥ 88 (HIGH/CRITICAL)
4. LLM prompt receives: explicit current position, war risk %, conflict threat %, geopolitical block → generates Hormuz-specific narrative
5. Frontend map: ship 🚢 marker placed at `(26.556, 56.290)` → polyline drawn to INNSA Mumbai destination
6. Signals panel: **War Risk** and **Conflict Threat** cards appear in the sea signals block

---

## Key Design Principles Preserved

- Shipment master data: **DB only** — no hardcoding, no mock fallback for shipment records
- Position priority: **DB snapshot → live API → None** for all three modes
- LLM synthesis: receives full pipeline context, generates mode-specific and location-specific output
- Frontend: renders backend output directly — no override of coordinates at the component level
