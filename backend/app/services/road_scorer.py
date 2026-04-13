"""
Deterministic road risk scoring engine.
Integrates TomTom/ORS/mock congestion via RoadSignals.
Sub-scores: base_ml, congestion_risk, weather_risk, news_risk, route_risk.
"""

from app.models.schemas import RoadSignals, ShipmentData, ScoringResult, SubScores, RiskLevel, CargoType
from app.config import get_settings
from app.constants import ROAD_WEIGHTS

settings = get_settings()


def _compute_road_congestion_risk(signals: RoadSignals) -> float:
    """Road congestion sub-score 0–100 from TomTom/ORS/mock data."""
    base = 0.0
    ratio = signals.travel_time_ratio  # 1.0 = free flow, 4.0+ = gridlock

    if ratio >= ROAD_WEIGHTS["tomtom_severe_threshold"]:
        base = 90.0
    elif ratio >= ROAD_WEIGHTS["tomtom_moderate_threshold"]:
        base = (ratio - 1.0) / (ROAD_WEIGHTS["tomtom_severe_threshold"] - 1.0) * 80
    elif ratio > 1.0:
        base = (ratio - 1.0) * 20

    # Boost for incidents
    incident_boost = min(signals.incident_count * 5, 20)
    base = min(base + incident_boost, 100)

    return round(base, 1)


def _compute_road_weather_risk(signals: RoadSignals) -> float:
    """Road weather sub-score 0–100."""
    score = 0.0
    if signals.ice_risk:
        score += 40
    if signals.fog_probability > 0.7:
        score += 25
    elif signals.fog_probability > 0.4:
        score += 12
    if signals.precipitation_mm > 30:
        score += min((signals.precipitation_mm - 30) * 0.4, 20)
    if signals.max_wind_speed_kmh > 80:
        score += 20
    elif signals.max_wind_speed_kmh > 55:
        score += 10
    if signals.heatwave:
        score += 5
    return min(round(score, 1), 100)


def _compute_road_event_risk(signals: RoadSignals) -> float:
    """Road event / news risk sub-score 0–100."""
    score = 0.0
    if signals.road_closure_detected:
        score += min(signals.road_block_risk_score * 0.5, 40)
    score += min(signals.accident_mentions * 10, 30)
    return min(round(score, 1), 100)


def calculate_road_risk(
    base_ml_score: float,
    signals: RoadSignals,
    cargo: ShipmentData,
) -> ScoringResult:
    score = float(base_ml_score)
    adjustments: list[str] = []

    # ── Hard overrides ────────────────────────────────────────────────────────
    if signals.road_closure_detected and signals.road_block_risk_score >= 80:
        score = max(score, ROAD_WEIGHTS["closure_hard_override"])
        adjustments.append("Override: Major road closure on route")

    if signals.accident_risk_score >= 80:
        score = max(score, ROAD_WEIGHTS["accident_hard_override"])
        adjustments.append(f"Override: High accident risk ({signals.accident_mentions} incidents)")

    # ── Traffic congestion (TomTom/ORS-aware) ────────────────────────────────
    ratio = signals.travel_time_ratio
    if ratio >= ROAD_WEIGHTS["tomtom_severe_threshold"]:
        score += ROAD_WEIGHTS["congestion_severe_add"]
        adjustments.append(
            f"+{ROAD_WEIGHTS['congestion_severe_add']}: Severe congestion "
            f"(travel time {ratio:.1f}x normal, source: {signals.congestion_data_source})"
        )
    elif signals.traffic_congestion_level >= 0.8:
        score += ROAD_WEIGHTS["congestion_severe_add"]
        adjustments.append(f"+{ROAD_WEIGHTS['congestion_severe_add']}: Severe congestion (level {signals.traffic_congestion_level:.0%})")
    elif signals.traffic_congestion_level >= 0.5:
        inc = round((signals.traffic_congestion_level - 0.5) * ROAD_WEIGHTS["congestion_moderate_multiplier"], 1)
        score += inc
        adjustments.append(f"+{inc:.0f}: Moderate congestion ({signals.congestion_delay_hours:.1f}h delay)")
    elif signals.traffic_congestion_level >= 0.3:
        score += ROAD_WEIGHTS["congestion_light_add"]
        adjustments.append("+8: Light congestion detected")

    # Incident boost
    if signals.incident_count >= 3:
        score += 10
        adjustments.append(f"+10: {signals.incident_count} active incidents on route ({signals.congestion_data_source})")
    elif signals.incident_count >= 1:
        score += 5
        adjustments.append(f"+5: {signals.incident_count} active incident(s) on route")

    # ── Road closures ─────────────────────────────────────────────────────────
    if signals.road_closure_detected:
        inc = min(signals.road_block_risk_score * 0.3, 25)
        score += inc
        adjustments.append(f"+{inc:.0f}: Road closure detected ({signals.closure_mentions} mentions)")

    # ── Accidents ─────────────────────────────────────────────────────────────
    if signals.accident_mentions >= 3:
        score += 18
        adjustments.append(f"+18: Multiple accident reports ({signals.accident_mentions})")
    elif signals.accident_mentions >= 1:
        score += 9
        adjustments.append(f"+9: Accident reported on route ({signals.accident_mentions})")

    # ── Weather ────────────────────────────────────────────────────────────────
    if signals.ice_risk:
        score += 20
        adjustments.append("+20: Ice risk on road surface")

    if signals.fog_probability > 0.7:
        score += 14
        adjustments.append(f"+14: Dense fog ({signals.fog_probability:.0%} probability)")
    elif signals.fog_probability > 0.4:
        score += 7
        adjustments.append("+7: Moderate fog risk")

    if signals.precipitation_mm > 30:
        inc = min((signals.precipitation_mm - 30) * 0.3, 15)
        score += inc
        adjustments.append(f"+{inc:.0f}: Heavy precipitation ({signals.precipitation_mm:.0f}mm)")

    if signals.max_wind_speed_kmh > 80:
        score += 12
        adjustments.append(f"+12: Strong crosswind ({signals.max_wind_speed_kmh:.0f} km/h)")
    elif signals.max_wind_speed_kmh > 55:
        score += 6
        adjustments.append(f"+6: Elevated wind ({signals.max_wind_speed_kmh:.0f} km/h)")

    # ── Cargo multipliers ─────────────────────────────────────────────────────
    if cargo.temp_controlled and signals.heatwave:
        score *= 1.30
        adjustments.append("×1.30: Temp-controlled cargo + heatwave (road exposure)")

    if cargo.hazmat_class and (signals.road_closure_detected or signals.accident_mentions > 0):
        score *= 1.25
        adjustments.append("×1.25: Hazmat cargo + road incident risk")

    if cargo.cargo_value_usd > 1_000_000:
        score *= 1.10
        adjustments.append("×1.10: High-value cargo (>$1M)")
    elif cargo.cargo_value_usd > 500_000:
        score *= 1.05
        adjustments.append("×1.05: High-value cargo (>$500K)")

    if cargo.cargo_type == CargoType.PERISHABLES and signals.congestion_delay_hours > 4:
        score += 15
        adjustments.append(f"+15: Perishables + {signals.congestion_delay_hours:.0f}h congestion delay")

    if cargo.carrier_reliability_index and cargo.carrier_reliability_index < 0.7 and signals.traffic_congestion_level > 0.5:
        score += 8
        adjustments.append("+8: Low carrier reliability + congested route")

    final = min(round(score), 100)

    # ── Sub-scores ────────────────────────────────────────────────────────────
    sub_scores = SubScores(
        base_ml_score=round(float(base_ml_score), 1),
        weather_risk=_compute_road_weather_risk(signals),
        news_risk=_compute_road_event_risk(signals),
        disaster_risk=0.0,
        congestion_risk=_compute_road_congestion_risk(signals),
        route_risk=round(min(signals.road_block_risk_score, 100), 1),
        cargo_sensitivity=round(min(
            (1.0 if cargo.hazmat_class else 0.0) * 30
            + (1.0 if cargo.cargo_value_usd > 1_000_000 else 0.0) * 25
            + (1.0 if cargo.temp_controlled else 0.0) * 20,
            100
        ), 1),
    )

    # ── Confidence ────────────────────────────────────────────────────────────
    if signals.stale_sources >= 3:
        confidence = "LOW"
    elif signals.stale_sources >= 1:
        confidence = "MEDIUM"
    else:
        confidence = "HIGH"

    # ── Risk level ────────────────────────────────────────────────────────────
    if final >= settings.CRITICAL_RISK_THRESHOLD:
        level = RiskLevel.CRITICAL
    elif final >= settings.HIGH_RISK_THRESHOLD:
        level = RiskLevel.HIGH
    elif final >= 40:
        level = RiskLevel.MEDIUM
    else:
        level = RiskLevel.LOW

    return ScoringResult(
        score=final,
        level=level,
        confidence=confidence,
        adjustments=adjustments,
        sub_scores=sub_scores,
    )
