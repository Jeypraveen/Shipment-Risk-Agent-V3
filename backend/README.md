# Shipment Risk Intelligence Platform — Backend

> **Predictive Delay and Risk Intelligence Agent**
> Hackathon track: deterministic risk scoring + LLM explanation + live signals + congestion intelligence.

---

## Architecture

```
Supabase (shipment DB)
    │
    ▼
Feature Engineering  ──▶  LightGBM (base_ml_score)
                                  │
Live Signals (parallel fetch)     │
  ├─ Open-Meteo (weather)         │
  ├─ GDACS (disasters)            │
  ├─ GDELT (news/geopolitical)    │
  ├─ AISStream (sea congestion)   │
  ├─ TomTom (road congestion)     │
  ├─ FAA NAS (air congestion)     │
  ├─ ORS (routing)                │
  ├─ AviationStack (flights)      │
  └─ Frankfurter (FX/bunker)      │
                                  ▼
                    Deterministic Scoring Engine
                    (mode-aware: sea / road / air)
                    Produces sub-scores:
                      base_ml_score, weather_risk,
                      news_risk, disaster_risk,
                      congestion_risk, route_risk
                                  │
                                  ▼
                         Groq LLM (Llama-3.3-70b)
                    Explanation + Mitigation only
                    NEVER invents the numeric score
                                  │
                                  ▼
                         AssessmentResponse
```

---

## Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure environment
cp .env.example .env
# Edit .env — fill in SUPABASE_URL, SUPABASE_KEY, GROQ_API_KEY at minimum

# 3. Set up database
# Run supabase_schema.sql in your Supabase SQL editor
# Run supabase_seed_v2.sql to populate sample shipments

# 4. (Optional) Train ML model
python ml/train.py

# 5. Start server
uvicorn app.main:app --reload --port 8000

# 6. Test
curl -X POST http://localhost:8000/assess \
  -H "Content-Type: application/json" \
  -d '{"query": "Assess risk for shipment #H2001", "transport_mode": "sea"}'
```

---

## Congestion Intelligence — Setup

### Road Congestion (TomTom — Free 2500 req/day)
1. Sign up at https://developer.tomtom.com
2. Create a new application
3. Copy the API key to `TOMTOM_API_KEY` in `.env`
4. The system uses: Flow Segment Data API + Incident Details API
5. **Fallback**: ORS travel-time inflation → deterministic mock

### Air Congestion (FAA NAS — Free, No Key)
- US airports: automatic live FAA NAS status (Ground Stop, GDP, delays)
- Non-US airports: deterministic mock with time-of-day variation
- No configuration needed

### Sea Congestion (AISStream — Free Tier)
1. Sign up at https://aisstream.io
2. Copy API key to `AISSTREAM_API_KEY` in `.env`
3. System samples vessels within 15nm of destination port for 10 seconds
4. **Fallback**: deterministic seed mock (stable for demos)

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/assess` | Run full risk assessment pipeline |
| GET | `/shipments` | List all shipments from Supabase |
| GET | `/health` | System health check |

### Example Request
```json
POST /assess
{
  "query": "Assess risk for shipment #H2001",
  "shipment_id": "H2001",
  "transport_mode": "sea"
}
```

### Example Response
```json
{
  "shipment_id": "H2001",
  "transport_mode": "sea",
  "final_risk_score": 87,
  "risk_level": "CRITICAL",
  "score_confidence": "HIGH",
  "base_ml_score": 42,
  "weather_risk": 12.5,
  "news_risk": 68.0,
  "disaster_risk": 0.0,
  "congestion_risk": 45.0,
  "route_risk": 30.0,
  "primary_issue": "...",
  "root_cause": "...",
  "identified_risks": ["...", "..."],
  "proactive_mitigation_strategies": ["[IMMEDIATE] ...", "[URGENT] ..."],
  "data_sources_used": ["weather: ✓ Live", "port_congestion: ✓ AISStream", ...],
  ...
}
```

---

## Scoring Design

| Principle | Implementation |
|-----------|---------------|
| LLM never scores | Groq only generates explanation and mitigation text |
| Deterministic | Same inputs → same score, every time |
| Transparent | `adjustments[]` list explains every score delta |
| Mode-aware | Sea / Road / Air have separate scoring engines |
| Sub-scores | `weather_risk`, `news_risk`, `disaster_risk`, `congestion_risk`, `route_risk` |
| Confidence | Based on data freshness: HIGH / MEDIUM / LOW |

---

## Running Tests

```bash
# All tests
pytest tests/ -v

# Scoring unit tests
pytest tests/test_scoring.py -v

# API integration tests (mocked Supabase)
pytest tests/test_api.py -v
```

---

## Free API Summary

| API | Used For | Limit | Auth |
|-----|----------|-------|------|
| Open-Meteo | Weather | Unlimited | None |
| GDACS | Disasters | Unlimited | None |
| GDELT | News/Geopolitical | Unlimited | None |
| FAA NAS | US airport congestion | Unlimited | None |
| Frankfurter | FX rates | Unlimited | None |
| OpenSky | Flight positions | ~500/day | None |
| TomTom | Road traffic | 2,500/day | API key |
| AISStream | Sea vessel positions | 1 WS conn | API key |
| ORS | Road routing | 2,000/day | API key |
| AviationStack | Live flight delays | 100/month | API key |
| Groq (Llama-3.3) | LLM narration | 14,400/day | API key |
