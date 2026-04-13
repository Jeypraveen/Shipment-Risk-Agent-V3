"""
Unit tests for scoring engines, sub-scores, congestion logic, and fallbacks.
Run with: pytest tests/test_scoring.py -v
"""

import pytest
from app.models.schemas import (
    LiveSignals, RoadSignals, FlightSignals, ShipmentData,
    CargoType, VesselPosition, SubScores,
)
from app.services.scoring import calculate_risk, _compute_weather_risk, _compute_congestion_risk
from app.services.road_scorer import calculate_road_risk, _compute_road_congestion_risk
from app.services.flight_scorer import calculate_flight_risk, _compute_air_congestion_risk


# ─────────────────────────────────────────────────────────────────────────────
# Test fixtures
# ─────────────────────────────────────────────────────────────────────────────

def _sea_shipment(**kw) -> ShipmentData:
    defaults = dict(
        shipment_id="TEST-SEA",
        transport_mode="sea",
        cargo_type=CargoType.GENERAL,
        cargo_value_usd=100_000,
        carrier_reliability_index=0.85,
        historical_avg_transit_days=14,
        route_delay_p95=2.0,
    )
    defaults.update(kw)
    return ShipmentData(**defaults)


def _road_shipment(**kw) -> ShipmentData:
    defaults = dict(
        shipment_id="TEST-ROAD",
        transport_mode="road",
        cargo_type=CargoType.GENERAL,
        cargo_value_usd=100_000,
        carrier_reliability_index=0.85,
        historical_avg_transit_days=3,
        route_delay_p95=1.0,
    )
    defaults.update(kw)
    return ShipmentData(**defaults)


def _air_shipment(**kw) -> ShipmentData:
    defaults = dict(
        shipment_id="TEST-AIR",
        transport_mode="air",
        cargo_type=CargoType.GENERAL,
        cargo_value_usd=100_000,
        carrier_reliability_index=0.90,
        historical_avg_transit_days=1,
        route_delay_p95=0.2,
    )
    defaults.update(kw)
    return ShipmentData(**defaults)


# ─────────────────────────────────────────────────────────────────────────────
# Sea scoring
# ─────────────────────────────────────────────────────────────────────────────

def test_sea_score_is_bounded():
    signals = LiveSignals()
    result = calculate_risk(20, signals, _sea_shipment())
    assert 0 <= result.score <= 100


def test_sea_score_has_sub_scores():
    signals = LiveSignals()
    result = calculate_risk(20, signals, _sea_shipment())
    assert result.sub_scores is not None
    ss = result.sub_scores
    assert isinstance(ss.weather_risk, float)
    assert isinstance(ss.congestion_risk, float)
    assert isinstance(ss.news_risk, float)
    assert isinstance(ss.disaster_risk, float)
    assert isinstance(ss.base_ml_score, float)


def test_sea_tsunami_override():
    signals = LiveSignals(tsunami_warning=True)
    result = calculate_risk(20, signals, _sea_shipment())
    assert result.score >= 95
    assert result.level.value in ("HIGH", "CRITICAL")


def test_sea_war_override():
    signals = LiveSignals(war_risk_score=0.92)
    result = calculate_risk(20, signals, _sea_shipment())
    assert result.score >= 88


def test_sea_congestion_level_used():
    """AISStream-derived congestion_level should add to score."""
    base_signals = LiveSignals(port_congestion_level=0.0, port_congestion_source="mock")
    high_signals = LiveSignals(port_congestion_level=0.85, port_congestion_source="aisstream_live")
    base_result  = calculate_risk(20, base_signals, _sea_shipment())
    high_result  = calculate_risk(20, high_signals, _sea_shipment())
    assert high_result.score > base_result.score


def test_sea_weather_sub_score():
    signals = LiveSignals(max_wind_speed_knots=55, wave_height_m=6)
    risk = _compute_weather_risk(signals)
    assert risk > 0
    assert risk <= 100


def test_sea_congestion_sub_score_from_level():
    signals = LiveSignals(port_congestion_level=0.8)
    risk = _compute_congestion_risk(signals)
    assert risk >= 70


def test_sea_confidence_stale():
    signals = LiveSignals(stale_sources=3)
    result = calculate_risk(20, signals, _sea_shipment())
    assert result.confidence == "LOW"


def test_sea_confidence_partial():
    signals = LiveSignals(stale_sources=1)
    result = calculate_risk(20, signals, _sea_shipment())
    assert result.confidence == "MEDIUM"


def test_sea_confidence_fresh():
    signals = LiveSignals(stale_sources=0)
    result = calculate_risk(20, signals, _sea_shipment())
    assert result.confidence == "HIGH"


def test_sea_high_value_cargo_multiplier():
    low_val  = calculate_risk(40, LiveSignals(), _sea_shipment(cargo_value_usd=50_000))
    high_val = calculate_risk(40, LiveSignals(), _sea_shipment(cargo_value_usd=1_500_000))
    assert high_val.score > low_val.score


# ─────────────────────────────────────────────────────────────────────────────
# Road scoring
# ─────────────────────────────────────────────────────────────────────────────

def test_road_score_is_bounded():
    signals = RoadSignals()
    result = calculate_road_risk(20, signals, _road_shipment())
    assert 0 <= result.score <= 100


def test_road_score_has_sub_scores():
    signals = RoadSignals()
    result = calculate_road_risk(20, signals, _road_shipment())
    assert result.sub_scores is not None
    ss = result.sub_scores
    assert isinstance(ss.congestion_risk, float)
    assert isinstance(ss.weather_risk, float)


def test_road_tomtom_severe_congestion():
    """Travel time ratio ≥ 4.0 → severe congestion override."""
    signals = RoadSignals(
        travel_time_ratio=4.5,
        traffic_congestion_level=0.9,
        congestion_data_source="tomtom_flow",
    )
    result = calculate_road_risk(20, signals, _road_shipment())
    assert result.score > 40
    any_tomtom = any("tomtom" in a.lower() or "congestion" in a.lower() for a in result.adjustments)
    assert any_tomtom


def test_road_tomtom_congestion_risk_sub_score():
    mild = RoadSignals(travel_time_ratio=1.2)
    severe = RoadSignals(travel_time_ratio=5.0)
    assert _compute_road_congestion_risk(severe) > _compute_road_congestion_risk(mild)


def test_road_incident_boost():
    no_incidents = RoadSignals(incident_count=0, traffic_congestion_level=0.3)
    with_incidents = RoadSignals(incident_count=4, traffic_congestion_level=0.3)
    r1 = calculate_road_risk(20, no_incidents, _road_shipment())
    r2 = calculate_road_risk(20, with_incidents, _road_shipment())
    assert r2.score >= r1.score


def test_road_ice_risk_adds_to_score():
    no_ice = RoadSignals(ice_risk=False)
    ice    = RoadSignals(ice_risk=True)
    r1 = calculate_road_risk(20, no_ice, _road_shipment())
    r2 = calculate_road_risk(20, ice, _road_shipment())
    assert r2.score > r1.score


def test_road_closure_override():
    signals = RoadSignals(
        road_closure_detected=True,
        road_block_risk_score=90,
        closure_mentions=3,
    )
    result = calculate_road_risk(20, signals, _road_shipment())
    assert result.score >= 88


# ─────────────────────────────────────────────────────────────────────────────
# Air scoring
# ─────────────────────────────────────────────────────────────────────────────

def test_air_score_is_bounded():
    signals = FlightSignals()
    result = calculate_flight_risk(20, signals, _air_shipment())
    assert 0 <= result.score <= 100


def test_air_score_has_sub_scores():
    signals = FlightSignals()
    result = calculate_flight_risk(20, signals, _air_shipment())
    assert result.sub_scores is not None
    ss = result.sub_scores
    assert isinstance(ss.congestion_risk, float)
    assert isinstance(ss.weather_risk, float)


def test_air_ground_stop_override():
    signals = FlightSignals(ground_stop_active=True)
    result = calculate_flight_risk(20, signals, _air_shipment())
    assert result.score >= 85


def test_air_faa_gdp_adds_to_score():
    no_gdp = FlightSignals(gdp_active=False)
    gdp    = FlightSignals(gdp_active=True)
    r1 = calculate_flight_risk(20, no_gdp, _air_shipment())
    r2 = calculate_flight_risk(20, gdp, _air_shipment())
    assert r2.score > r1.score


def test_air_faa_severe_delay():
    """FAA NAS congestion delay ≥ 120 min → severe congestion penalty."""
    signals = FlightSignals(
        congestion_departure_delay_min=150,
        airport_congestion_level=0.75,
        congestion_data_source="faa_nas",
    )
    result = calculate_flight_risk(20, signals, _air_shipment())
    assert result.score > 40
    any_faa = any("faa" in a.lower() or "congestion" in a.lower() for a in result.adjustments)
    assert any_faa


def test_air_congestion_sub_score():
    low  = FlightSignals(congestion_departure_delay_min=10)
    high = FlightSignals(congestion_departure_delay_min=150, ground_stop_active=False)
    assert _compute_air_congestion_risk(high) > _compute_air_congestion_risk(low)


def test_air_volcanic_ash_override():
    signals = FlightSignals(volcanic_ash_warning=True)
    result = calculate_flight_risk(20, signals, _air_shipment())
    assert result.score >= 92


def test_air_thunderstorm_adds_to_score():
    no_storm = FlightSignals(thunderstorm_risk=False)
    storm    = FlightSignals(thunderstorm_risk=True)
    r1 = calculate_flight_risk(20, no_storm, _air_shipment())
    r2 = calculate_flight_risk(20, storm, _air_shipment())
    assert r2.score > r1.score


# ─────────────────────────────────────────────────────────────────────────────
# Score output shape contract
# ─────────────────────────────────────────────────────────────────────────────

def test_scoring_result_shape_sea():
    result = calculate_risk(30, LiveSignals(), _sea_shipment())
    assert isinstance(result.score, int)
    assert result.level is not None
    assert isinstance(result.confidence, str)
    assert isinstance(result.adjustments, list)
    assert result.sub_scores is not None


def test_scoring_result_shape_road():
    result = calculate_road_risk(30, RoadSignals(), _road_shipment())
    assert isinstance(result.score, int)
    assert result.sub_scores is not None


def test_scoring_result_shape_air():
    result = calculate_flight_risk(30, FlightSignals(), _air_shipment())
    assert isinstance(result.score, int)
    assert result.sub_scores is not None


# ─────────────────────────────────────────────────────────────────────────────
# Fallback behaviour
# ─────────────────────────────────────────────────────────────────────────────

def test_sea_no_signals_produces_valid_result():
    """Zero-value signals should not crash and should return low-medium risk."""
    result = calculate_risk(20, LiveSignals(), _sea_shipment())
    assert isinstance(result.score, int)
    assert result.score >= 0


def test_road_no_signals_produces_valid_result():
    result = calculate_road_risk(20, RoadSignals(), _road_shipment())
    assert isinstance(result.score, int)


def test_air_no_signals_produces_valid_result():
    result = calculate_flight_risk(20, FlightSignals(), _air_shipment())
    assert isinstance(result.score, int)
