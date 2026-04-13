"""
API integration tests — uses new v2 shipment IDs.

Run with:  pytest tests/test_api.py -v

These tests hit the real FastAPI app (not Supabase) using TestClient.
Supabase calls are mocked so tests run offline.
"""

import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from fastapi.testclient import TestClient

from app.main import app
from app.models.schemas import ShipmentData, CargoType

client = TestClient(app)


# ── Fixtures ─────────────────────────────────────────────────────────────────

def _make_shipment(
    shipment_id="H2001",
    transport_mode="sea",
    cargo_type=CargoType.LNG,
    cargo_value_usd=5200000.0,
    destination_lat=18.9499,
    destination_lon=72.9510,
    **kwargs,
) -> ShipmentData:
    return ShipmentData(
        shipment_id=shipment_id,
        transport_mode=transport_mode,
        cargo_type=cargo_type,
        cargo_value_usd=cargo_value_usd,
        temp_controlled=False,
        hazmat_class="Class 2.1",
        carrier_name="Nakilat",
        vessel_imo="9397315",
        vessel_mmsi="538004383",
        vessel_name="Al Huwaila",
        origin_port="QAHMD",
        origin_lat=24.9538,
        origin_lon=51.5815,
        destination_port="INNSA",
        destination_lat=destination_lat,
        destination_lon=destination_lon,
        vessel_current_lat=26.556,
        vessel_current_lon=56.29,
        carrier_reliability_index=0.91,
        historical_avg_transit_days=6,
        route_delay_p95=1.4,
        **kwargs,
    )


def _make_road_shipment() -> ShipmentData:
    return ShipmentData(
        shipment_id="RD001",
        transport_mode="road",
        cargo_type=CargoType.AUTO_PARTS,
        cargo_value_usd=185000.0,
        temp_controlled=False,
        carrier_name="SafeMove Freight Carriers",
        origin_port="INDEL",
        origin_lat=28.6139,
        origin_lon=77.2090,
        destination_port="INMAA",
        destination_lat=13.0827,
        destination_lon=80.2707,
        carrier_reliability_index=0.84,
        historical_avg_transit_days=4,
        route_delay_p95=1.6,
    )


def _make_air_shipment() -> ShipmentData:
    return ShipmentData(
        shipment_id="AIR001",
        transport_mode="air",
        cargo_type=CargoType.ELECTRONICS,
        cargo_value_usd=1240000.0,
        temp_controlled=False,
        carrier_name="FedEx Express",
        airline="FedEx",
        flight_number="FX9010",
        origin_airport="KMIA",
        destination_airport="KMEM",
        origin_port="KMIA",
        origin_lat=25.7959,
        origin_lon=-80.2870,
        destination_port="KMEM",
        destination_lat=35.0421,
        destination_lon=-89.9767,
        carrier_reliability_index=0.93,
        historical_avg_transit_days=1,
        route_delay_p95=0.2,
    )


LLM_STUB = {
    "primary_issue": "Stub primary issue",
    "root_cause": "Stub root cause",
    "identified_risks": ["Risk A", "Risk B"],
    "proactive_mitigation_strategies": ["[IMMEDIATE] Action 1", "[URGENT] Action 2"],
}

EMPTY_SIGNALS = {}


# ── Health ────────────────────────────────────────────────────────────────────

def test_health():
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "ml_model_loaded" in data
    assert "db_connected" in data


# ── Missing shipment_id → 422 ─────────────────────────────────────────────────

def test_assess_no_shipment_id_returns_422():
    """Query with no shipment ID and no explicit shipment_id should return 422."""
    resp = client.post("/assess", json={
        "query": "What is the risk level?",
        "transport_mode": "sea",
    })
    assert resp.status_code == 422
    body = resp.json()
    assert body["detail"]["error"] == "MISSING_SHIPMENT_ID"


# ── Shipment not found → 404 ──────────────────────────────────────────────────

@patch("app.services.database.is_db_connected", return_value=True)
@patch("app.services.database.get_shipment", new_callable=AsyncMock, return_value=None)
def test_assess_unknown_id_returns_404(mock_get, mock_connected):
    resp = client.post("/assess", json={
        "query": "Assess shipment #ZZZBAD999",
        "shipment_id": "ZZZBAD999",
        "transport_mode": "sea",
    })
    assert resp.status_code == 404
    body = resp.json()
    assert body["detail"]["error"] == "SHIPMENT_NOT_FOUND"
    assert body["detail"]["shipment_id"] == "ZZZBAD999"


# ── Database unavailable → 503 ────────────────────────────────────────────────

@patch("app.services.database.is_db_connected", return_value=False)
def test_assess_no_db_returns_503(mock_connected):
    resp = client.post("/assess", json={
        "query": "Assess shipment #H2001",
        "shipment_id": "H2001",
        "transport_mode": "sea",
    })
    assert resp.status_code == 503
    body = resp.json()
    assert body["detail"]["error"] == "DATABASE_UNAVAILABLE"


# ── Sea pipeline — H2001 (Hormuz) ─────────────────────────────────────────────

@patch("app.api.routes.synthesize", new_callable=AsyncMock, return_value=LLM_STUB)
@patch("app.api.routes.find_alternative_port", new_callable=AsyncMock, return_value=(None, None))
@patch("app.api.routes.ais.get_port_congestion", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.ais.get_vessel_position", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.fx.fetch_fx", new_callable=AsyncMock, return_value={"bunker_fuel_index": 105, "_source": "live"})
@patch("app.api.routes.news.fetch_news", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.disasters.fetch_disasters", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.weather.fetch_weather", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.services.database.is_db_connected", return_value=True)
@patch("app.services.database.get_shipment", new_callable=AsyncMock)
def test_sea_assess_h2001_uses_db_snapshot_position(
    mock_get, mock_connected,
    mock_weather, mock_disasters, mock_news,
    mock_fx, mock_vessel, mock_port,
    mock_alt, mock_llm,
):
    mock_get.return_value = _make_shipment()

    resp = client.post("/assess", json={
        "query": "Assess shipment #H2001",
        "shipment_id": "H2001",
        "transport_mode": "sea",
    })
    assert resp.status_code == 200
    data = resp.json()

    assert data["shipment_id"] == "H2001"
    assert data["transport_mode"] == "sea"
    assert isinstance(data["final_risk_score"], int)

    # With no live AIS, should fall back to db_snapshot position
    vp = data["vessel_position"]
    assert vp is not None
    assert vp["lat"] == pytest.approx(26.556, abs=0.01)
    assert vp["source"] == "db_snapshot"


# ── Sea pipeline — position None when no AIS and no snapshot ──────────────────

@patch("app.api.routes.synthesize", new_callable=AsyncMock, return_value=LLM_STUB)
@patch("app.api.routes.find_alternative_port", new_callable=AsyncMock, return_value=(None, None))
@patch("app.api.routes.ais.get_port_congestion", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.ais.get_vessel_position", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.fx.fetch_fx", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.news.fetch_news", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.disasters.fetch_disasters", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.weather.fetch_weather", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.services.database.is_db_connected", return_value=True)
@patch("app.services.database.get_shipment", new_callable=AsyncMock)
def test_sea_assess_no_position_returns_null(
    mock_get, mock_connected,
    mock_weather, mock_disasters, mock_news,
    mock_fx, mock_vessel, mock_port,
    mock_alt, mock_llm,
):
    # Shipment with no snapshot position
    shipment = _make_shipment()
    shipment = shipment.model_copy(update={"vessel_current_lat": None, "vessel_current_lon": None})
    mock_get.return_value = shipment

    resp = client.post("/assess", json={
        "query": "Assess shipment #SEA001",
        "shipment_id": "SEA001",
        "transport_mode": "sea",
    })
    assert resp.status_code == 200
    data = resp.json()
    # No live AIS, no DB snapshot → vessel_position must be null
    assert data["vessel_position"] is None


# ── Road pipeline — RD001 (Delhi → Chennai) ───────────────────────────────────

@patch("app.api.routes.synthesize", new_callable=AsyncMock, return_value=LLM_STUB)
@patch("app.api.routes.get_road_route", new_callable=AsyncMock, return_value={
    "route_distance_km": 2180, "estimated_travel_time": "42h", "_source": "estimated"
})
@patch("app.api.routes.get_truck_position", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.fetch_road_weather", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.fetch_road_events", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.fetch_traffic", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.services.database.is_db_connected", return_value=True)
@patch("app.services.database.get_shipment", new_callable=AsyncMock)
def test_road_assess_rd001(
    mock_get, mock_connected,
    mock_traffic, mock_events, mock_weather, mock_gps, mock_route,
    mock_llm,
):
    mock_get.return_value = _make_road_shipment()

    resp = client.post("/assess", json={
        "query": "Assess road shipment #RD001",
        "shipment_id": "RD001",
        "transport_mode": "road",
    })
    assert resp.status_code == 200
    data = resp.json()

    assert data["shipment_id"] == "RD001"
    assert data["transport_mode"] == "road"
    # transport_mode must NOT be overridden
    assert data["transport_mode"] == "road"
    assert data["route_distance_km"] == 2180
    assert isinstance(data["final_risk_score"], int)


# ── Air pipeline — AIR001 (Miami → Memphis) ───────────────────────────────────

@patch("app.api.routes.synthesize", new_callable=AsyncMock, return_value=LLM_STUB)
@patch("app.api.routes.get_flight_position", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.news.fetch_news", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.weather.fetch_weather", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.fetch_flight_signals", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.services.database.is_db_connected", return_value=True)
@patch("app.services.database.get_shipment", new_callable=AsyncMock)
def test_air_assess_air001(
    mock_get, mock_connected,
    mock_flight_signals, mock_weather, mock_news, mock_flight_pos,
    mock_llm,
):
    mock_get.return_value = _make_air_shipment()

    resp = client.post("/assess", json={
        "query": "Assess air shipment #AIR001",
        "shipment_id": "AIR001",
        "transport_mode": "air",
    })
    assert resp.status_code == 200
    data = resp.json()

    assert data["shipment_id"] == "AIR001"
    assert data["transport_mode"] == "air"
    assert data["flight_position"] is None  # empty signal → no position
    assert isinstance(data["final_risk_score"], int)


# ── Response structure contract ───────────────────────────────────────────────

@patch("app.api.routes.synthesize", new_callable=AsyncMock, return_value=LLM_STUB)
@patch("app.api.routes.find_alternative_port", new_callable=AsyncMock, return_value=(None, None))
@patch("app.api.routes.ais.get_port_congestion", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.ais.get_vessel_position", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.fx.fetch_fx", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.news.fetch_news", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.disasters.fetch_disasters", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.api.routes.weather.fetch_weather", new_callable=AsyncMock, return_value=EMPTY_SIGNALS)
@patch("app.services.database.is_db_connected", return_value=True)
@patch("app.services.database.get_shipment", new_callable=AsyncMock)
def test_response_has_required_fields(
    mock_get, mock_connected,
    mock_weather, mock_disasters, mock_news, mock_fx,
    mock_vessel, mock_port, mock_alt, mock_llm,
):
    mock_get.return_value = _make_shipment()

    resp = client.post("/assess", json={
        "query": "Check risk for #H2001",
        "shipment_id": "H2001",
        "transport_mode": "sea",
    })
    assert resp.status_code == 200
    data = resp.json()

    required_fields = [
        "shipment_id", "transport_mode", "timestamp",
        "final_risk_score", "risk_level", "score_confidence",
        "base_ml_score", "primary_issue", "root_cause",
        "identified_risks", "proactive_mitigation_strategies",
        "signals_summary", "mode_risk_breakdown",
        "data_freshness", "pipeline_latency_ms",
    ]
    for field in required_fields:
        assert field in data, f"Missing required field: {field}"

    assert 0 <= data["final_risk_score"] <= 100
    assert data["risk_level"] in ("LOW", "MEDIUM", "HIGH", "CRITICAL")


# ── /shipments list ───────────────────────────────────────────────────────────

@patch("app.services.database.is_db_connected", return_value=True)
@patch("app.services.database.list_shipments", new_callable=AsyncMock, return_value=[
    {"shipment_id": "H2001", "transport_mode": "sea", "cargo_type": "LNG"},
    {"shipment_id": "RD001", "transport_mode": "road", "cargo_type": "auto_parts"},
    {"shipment_id": "AIR001", "transport_mode": "air", "cargo_type": "electronics"},
])
def test_list_shipments(mock_list, mock_connected):
    resp = client.get("/shipments")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 3
    ids = [s["shipment_id"] for s in data["shipments"]]
    assert "H2001" in ids
    assert "RD001" in ids
    assert "AIR001" in ids


@patch("app.services.database.is_db_connected", return_value=False)
def test_list_shipments_no_db_returns_503(mock_connected):
    resp = client.get("/shipments")
    assert resp.status_code == 503
