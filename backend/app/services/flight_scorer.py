"""
Deterministic flight risk scoring engine.
Integrates FAA NAS / airport congestion via FlightSignals.
Sub-scores: base_ml, congestion_risk, weather_risk, news_risk, route_risk.
"""

import math
from app.models.schemas import FlightSignals, ShipmentData, ScoringResult, SubScores, RiskLevel, CargoType
from app.config import get_settings
from app.constants import AIR_WEIGHTS

settings = get_settings()

AVG_FLIGHT_SPEED_MPS = 220.0


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _format_duration_hours(hours: float) -> str:
    h = int(hours)
    m = int((hours % 1) * 60)
    return f"{h}h {m:02d}m"


def calculate_flight_eta(
    current_lat: float,
    current_lon: float,
    dest_lat: float,
    dest_lon: float,
    velocity_mps: float | None = None,
    departure_delay_minutes: int = 0,
    arrival_delay_minutes: int = 0,
    airport_congestion_level: float = 0.0,
    ground_stop_active: bool = False,
) -> dict:
    if velocity_mps is None or velocity_mps <= 0:
        velocity_mps = AVG_FLIGHT_SPEED_MPS

    remaining_km = round(_haversine_km(current_lat, current_lon, dest_lat, dest_lon), 1)
    velocity_kmh = velocity_mps * 3.6
    base_hours = remaining_km / velocity_kmh if velocity_kmh > 0 else remaining_km / (AVG_FLIGHT_SPEED_MPS * 3.6)
    delay_hours = (departure_delay_minutes + arrival_delay_minutes) / 60.0

    if ground_stop_active:
        delay_hours += 2.0

    if airport_congestion_level > 0.8:
        delay_hours += 1.5
    elif airport_congestion_level > 0.5:
        delay_hours += 0.75
    elif airport_congestion_level > 0.3:
        delay_hours += 0.25

    total_hours = base_hours + delay_hours

    return {
        "remaining_distance_km": remaining_km,
        "estimated_arrival_hours": round(total_hours, 2),
        "estimated_arrival_formatted": _format_duration_hours(total_hours),
        "delay_buffer_hours": round(delay_hours, 2),
    }


def _compute_air_congestion_risk(signals: FlightSignals) -> float:
    """Airport congestion sub-score 0–100 from FAA NAS or mock data."""
    base = 0.0
    dep_delay = signals.congestion_departure_delay_min or signals.departure_delay_minutes

    if signals.ground_stop_active:
        base = 90.0
    elif dep_delay >= AIR_WEIGHTS["faa_severe_delay_mins"]:
        base = 75.0
    elif dep_delay >= AIR_WEIGHTS["faa_moderate_delay_mins"]:
        base = 50.0
    elif dep_delay > 15:
        base = 25.0

    # Supplement with congestion level
    base = max(base, signals.airport_congestion_level * 80)

    if signals.gdp_active:
        base = max(base, 55.0)

    return min(round(base, 1), 100)


def _compute_air_weather_risk(signals: FlightSignals) -> float:
    """Air weather sub-score 0–100."""
    score = 0.0
    if signals.thunderstorm_risk:
        score += 35
    if signals.fog_probability > 0.7:
        score += 30
    elif signals.fog_probability > 0.5:
        score += 18
    if signals.max_wind_speed_kmh > 100:
        score += 30
    elif signals.max_wind_speed_kmh > 65:
        score += 15
    if signals.precipitation_mm > 60:
        score += 15
    if signals.turbulence_risk_level > 0.7:
        score += 20
    elif signals.turbulence_risk_level > 0.4:
        score += 10
    if signals.volcanic_ash_warning:
        score += 50
    return min(round(score, 1), 100)


def _compute_air_disaster_risk(signals: FlightSignals) -> float:
    score = 0.0

    if signals.cyclone_category >= 3 and signals.cyclone_proximity_km < 400:
        score += 40
    elif signals.cyclone_category >= 2 and signals.cyclone_proximity_km < 700:
        score += 25
    elif signals.cyclone_category >= 1 and signals.cyclone_proximity_km < 1000:
        score += 12

    if signals.earthquake_magnitude >= 6.5:
        score += 18
    elif signals.earthquake_magnitude >= 5.5:
        score += 10

    if signals.tsunami_warning:
        score += 35

    if signals.flood_alert:
        score += 15

    if signals.volcanic_ash_warning:
        score += 50

    return min(round(score, 1), 100)

 


def _compute_air_disruption_risk(signals: FlightSignals) -> float:
    """Air disruption / news sub-score 0–100."""
    score = 0.0
    if signals.airspace_restriction:
        score += 40
    score += min(signals.strike_mentions * 15, 35)
    score += min(signals.security_incident_mentions * 20, 30)
    score += signals.customs_delay_risk * 25
    return min(round(score, 1), 100)


def calculate_flight_risk(
    base_ml_score: float,
    signals: FlightSignals,
    cargo: ShipmentData,
) -> ScoringResult:
    score = float(base_ml_score)
    adjustments: list[str] = []

    # ── Hard overrides ────────────────────────────────────────────────────────
    if signals.ground_stop_active:
        score = max(score, AIR_WEIGHTS["ground_stop_override"])
        adjustments.append("Override: Ground stop active — all departures halted")

    if signals.volcanic_ash_warning:
        score = max(score, AIR_WEIGHTS["volcanic_ash_override"])
        adjustments.append("Override: Volcanic ash advisory — airspace closure imminent")

    if signals.airspace_restriction:
        score = max(score, AIR_WEIGHTS["airspace_restriction_override"])
        adjustments.append("Override: Airspace restriction on route")

    # ── FAA NAS / airport congestion ─────────────────────────────────────────
    # Use FAA-derived congestion delay if available, else fall back to ops data
    congestion_delay = signals.congestion_departure_delay_min or signals.departure_delay_minutes
    nas_label = f" (FAA: {signals.nas_reason})" if signals.nas_reason and signals.nas_reason not in ("mock", "") else f" ({signals.congestion_data_source})"

    if signals.gdp_active:
        score += 20
        adjustments.append(f"+20: Ground Delay Program active{nas_label}")

    if congestion_delay > AIR_WEIGHTS["faa_severe_delay_mins"]:
        score += AIR_WEIGHTS["congestion_severe_add"]
        adjustments.append(
            f"+{AIR_WEIGHTS['congestion_severe_add']}: Severe airport congestion delay "
            f"({congestion_delay:.0f} min{nas_label})"
        )
    elif signals.airport_congestion_level >= 0.8:
        score += AIR_WEIGHTS["congestion_severe_add"]
        adjustments.append(f"+{AIR_WEIGHTS['congestion_severe_add']}: Severe airport congestion ({signals.airport_congestion_level:.0%})")
    elif signals.airport_congestion_level >= 0.5:
        inc = round((signals.airport_congestion_level - 0.5) * AIR_WEIGHTS["congestion_moderate_multiplier"])
        score += inc
        adjustments.append(f"+{inc}: Moderate airport congestion ({signals.airport_congestion_level:.0%})")
    elif signals.airport_congestion_level >= 0.3:
        score += 5
        adjustments.append("+5: Light airport congestion")

    # ── Departure / arrival delays ────────────────────────────────────────────
    if signals.departure_delay_minutes > 180:
        score += 30
        adjustments.append(f"+30: Severe departure delay {signals.departure_delay_minutes:.0f} min")
    elif signals.departure_delay_minutes > 120:
        score += 22
        adjustments.append(f"+22: Major departure delay {signals.departure_delay_minutes:.0f} min")
    elif signals.departure_delay_minutes > 60:
        score += 14
        adjustments.append(f"+14: Significant departure delay {signals.departure_delay_minutes:.0f} min")
    elif signals.departure_delay_minutes > 30:
        score += 6
        adjustments.append(f"+6: Minor departure delay {signals.departure_delay_minutes:.0f} min")

    if signals.arrival_delay_minutes > 90:
        score += 10
        adjustments.append(f"+10: Arrival delay {signals.arrival_delay_minutes:.0f} min projected")


        # ── GDACS / disaster signals ─────────────────────────────────────────────
    if signals.cyclone_category >= 3 and signals.cyclone_proximity_km < 400:
        score += 24
        adjustments.append(
            f"+24: Severe cyclone risk near flight corridor ({signals.cyclone_proximity_km:.0f} km)"
        )
    elif signals.cyclone_category >= 2 and signals.cyclone_proximity_km < 700:
        score += 14
        adjustments.append(
            f"+14: Cyclone risk near flight corridor ({signals.cyclone_proximity_km:.0f} km)"
        )
    elif signals.cyclone_category >= 1 and signals.cyclone_proximity_km < 1000:
        score += 6
        adjustments.append(
            f"+6: Elevated storm system near flight corridor ({signals.cyclone_proximity_km:.0f} km)"
        )

    if signals.earthquake_magnitude >= 6.5:
        score += 10
        adjustments.append(f"+10: Major earthquake near operational region ({signals.earthquake_magnitude:.1f}M)")
    elif signals.earthquake_magnitude >= 5.5:
        score += 5
        adjustments.append(f"+5: Regional earthquake activity ({signals.earthquake_magnitude:.1f}M)")

    if signals.tsunami_warning:
        score += 18
        adjustments.append("+18: Tsunami warning affecting regional airport/airspace operations")

    if signals.flood_alert:
        score += 10
        adjustments.append("+10: Flood alert near operational area")

    # ── Weather at destination ────────────────────────────────────────────────
    if signals.thunderstorm_risk:
        score += 24
        adjustments.append("+24: Thunderstorm risk at destination airport")

    if signals.fog_probability > 0.7:
        score += 20
        adjustments.append(f"+20: Dense fog ({signals.fog_probability:.0%}) — CAT-III approach required")
    elif signals.fog_probability > 0.5:
        score += 12
        adjustments.append(f"+12: Significant fog risk ({signals.fog_probability:.0%})")
    elif signals.fog_probability > 0.3:
        score += 5
        adjustments.append("+5: Moderate fog risk")

    if signals.max_wind_speed_kmh > 100:
        score += 22
        adjustments.append(f"+22: Extreme crosswind {signals.max_wind_speed_kmh:.0f} km/h — landing risk")
    elif signals.max_wind_speed_kmh > 65:
        score += 12
        adjustments.append(f"+12: Strong wind {signals.max_wind_speed_kmh:.0f} km/h")
    elif signals.max_wind_speed_kmh > 45:
        score += 5
        adjustments.append(f"+5: Elevated wind {signals.max_wind_speed_kmh:.0f} km/h")

    if signals.precipitation_mm > 60:
        score += 12
        adjustments.append(f"+12: Heavy precipitation {signals.precipitation_mm:.0f}mm")
    elif signals.precipitation_mm > 30:
        score += 5
        adjustments.append(f"+5: Moderate precipitation {signals.precipitation_mm:.0f}mm")

    # ── Turbulence ────────────────────────────────────────────────────────────
    if signals.turbulence_risk_level > 0.7:
        score += 18
        adjustments.append(f"+18: High turbulence risk ({signals.turbulence_risk_level:.0%})")
    elif signals.turbulence_risk_level > 0.45:
        score += 9
        adjustments.append(f"+9: Moderate turbulence on route ({signals.turbulence_risk_level:.0%})")
    elif signals.turbulence_risk_level > 0.25:
        score += 4
        adjustments.append("+4: Light turbulence forecast")

    # ── Airspace ──────────────────────────────────────────────────────────────
    if signals.airspace_restriction:
        score += 16
        adjustments.append("+16: Active airspace restriction — reroute required")

    # ── Disruption signals ────────────────────────────────────────────────────
    if signals.strike_mentions >= 3:
        score += 25
        adjustments.append(f"+25: Major strike activity ({signals.strike_mentions} reports)")
    elif signals.strike_mentions >= 2:
        score += 18
        adjustments.append(f"+18: Strike activity ({signals.strike_mentions} mentions)")
    elif signals.strike_mentions == 1:
        score += 9
        adjustments.append("+9: Strike mention detected at airport")

    if signals.security_incident_mentions >= 2:
        score += 20
        adjustments.append(f"+20: Security incidents ({signals.security_incident_mentions})")
    elif signals.security_incident_mentions == 1:
        score += 12
        adjustments.append("+12: Security incident at airport")

    if signals.customs_delay_risk > 0.7:
        score += 14
        adjustments.append(f"+14: High customs delay risk ({signals.customs_delay_risk:.0%})")
    elif signals.customs_delay_risk > 0.4:
        score += 7
        adjustments.append(f"+7: Moderate customs delay risk ({signals.customs_delay_risk:.0%})")

    # ── Cargo multipliers ─────────────────────────────────────────────────────
    if cargo.temp_controlled and not signals.cargo_hold_temperature_ok:
        score *= 1.35
        adjustments.append("×1.35: Temp-controlled cargo + hold temperature excursion")
    elif cargo.temp_controlled and signals.departure_delay_minutes > 90:
        score *= 1.22
        adjustments.append(f"×1.22: Perishable cargo + {signals.departure_delay_minutes:.0f}min ground delay")

    if cargo.hazmat_class and signals.airspace_restriction:
        score *= 1.30
        adjustments.append(f"×1.30: Hazmat {cargo.hazmat_class} + active airspace restriction")
    elif cargo.hazmat_class and signals.ground_stop_active:
        score *= 1.25
        adjustments.append(f"×1.25: Hazmat {cargo.hazmat_class} + ground stop")

    if cargo.cargo_value_usd > 1_000_000:
        score *= 1.10
        adjustments.append("×1.10: High-value cargo (>$1M)")
    elif cargo.cargo_value_usd > 500_000:
        score *= 1.05
        adjustments.append("×1.05: High-value cargo (>$500K)")

    if cargo.carrier_reliability_index and cargo.carrier_reliability_index < 0.75:
        score += 8
        adjustments.append(f"+8: Below-average carrier reliability ({cargo.carrier_reliability_index:.0%})")

    final = min(round(score), 100)

    # ── Sub-scores ────────────────────────────────────────────────────────────
    sub_scores = SubScores(
        base_ml_score=round(float(base_ml_score), 1),
        weather_risk=_compute_air_weather_risk(signals),
        news_risk=_compute_air_disruption_risk(signals),
        disaster_risk=_compute_air_disaster_risk(signals),
        congestion_risk=_compute_air_congestion_risk(signals),
        route_risk=50.0 if signals.airspace_restriction else 0.0,
        cargo_sensitivity=round(min(
            (1.0 if cargo.hazmat_class else 0.0) * 30
            + (1.0 if cargo.cargo_value_usd > 1_000_000 else 0.0) * 25
            + (1.0 if cargo.temp_controlled else 0.0) * 20,
            100
        ), 1),
    )

    # ── Confidence ────────────────────────────────────────────────────────────
    stale = signals.stale_sources
    if stale >= 2:
        confidence = "LOW"
    elif stale >= 1:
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
