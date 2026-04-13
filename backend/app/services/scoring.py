"""
Sea risk scoring engine — deterministic, transparent, mode-aware.

Architecture:
  base_ml_score (LightGBM) → live signal adjustments → final_score (0–100)
  LLM is NEVER called here. Only ScoringResult is produced.

Sub-scores are computed independently so the response can expose them:
  weather_risk, disaster_risk, news_risk, congestion_risk, route_risk
"""

import math
from app.models.schemas import LiveSignals, ShipmentData, ScoringResult, SubScores, RiskLevel, CargoType
from app.config import get_settings
from app.constants import SEA_WEIGHTS

settings = get_settings()

_CYCLONE_MATERIAL_KM = {1: 300, 2: 600, 3: 1500, 4: 2500, 5: 9999}

_HORMUZ_LAT_MIN = 25.0
_HORMUZ_LAT_MAX = 27.5
_HORMUZ_LON_MIN = 55.0
_HORMUZ_LON_MAX = 57.5

AVG_VESSEL_SPEED_KNOTS = 12.0


def _haversine_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    R = 3440.065
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dl / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def _format_duration_hours(hours: float) -> str:
    h = int(hours)
    m = int((hours % 1) * 60)
    return f"{h}h {m:02d}m"


def calculate_sea_eta(
    current_lat: float,
    current_lon: float,
    dest_lat: float,
    dest_lon: float,
    vessel_speed_knots: float | None = None,
    port_blockade_score: float = 0.0,
    vessels_at_anchor: int = 0,
    avg_docking_wait_hours: float = 0.0,
    cyclone_proximity_km: float = 9999,
    cyclone_category: int = 0,
) -> dict:
    if vessel_speed_knots is None or vessel_speed_knots <= 0:
        vessel_speed_knots = AVG_VESSEL_SPEED_KNOTS

    remaining_nm = round(_haversine_nm(current_lat, current_lon, dest_lat, dest_lon), 1)
    base_hours = remaining_nm / vessel_speed_knots
    delay_hours = avg_docking_wait_hours

    if port_blockade_score > 0.85:
        delay_hours += 24
    elif port_blockade_score > 0.5:
        delay_hours += 12
    elif port_blockade_score > 0.3:
        delay_hours += 6

    if vessels_at_anchor > 20:
        delay_hours += 18
    elif vessels_at_anchor > 10:
        delay_hours += 12
    elif vessels_at_anchor > 5:
        delay_hours += 6

    if cyclone_category >= 3 and cyclone_proximity_km < 500:
        base_hours *= 1.5
        delay_hours += 12

    total_hours = base_hours + delay_hours

    return {
        "remaining_distance_nm": remaining_nm,
        "estimated_arrival_hours": round(total_hours, 2),
        "estimated_arrival_formatted": _format_duration_hours(total_hours),
        "delay_buffer_hours": round(delay_hours, 2),
    }


def _cyclone_is_material(category: int, proximity_km: float) -> bool:
    if category == 0:
        return False
    threshold = _CYCLONE_MATERIAL_KM.get(category, 300)
    return proximity_km <= threshold


def _in_hormuz_region(signals: LiveSignals) -> bool:
    vp = getattr(signals, "vessel_position", None)
    if not vp:
        return False
    lat = getattr(vp, "lat", None)
    lon = getattr(vp, "lon", None)
    if lat is None or lon is None:
        return False
    return (
        _HORMUZ_LAT_MIN <= lat <= _HORMUZ_LAT_MAX
        and _HORMUZ_LON_MIN <= lon <= _HORMUZ_LON_MAX
    )


def _compute_weather_risk(signals: LiveSignals) -> float:
    """Return weather sub-score 0–100."""
    score = 0.0
    if signals.max_wind_speed_knots > 40:
        score += min((signals.max_wind_speed_knots - 40) * 0.5, 20)
    elif signals.max_wind_speed_knots > 25:
        score += (signals.max_wind_speed_knots - 25) * 0.35
    if signals.wave_height_m > 4:
        score += min((signals.wave_height_m - 4) * 4, 14)
    if signals.fog_probability > 0.6:
        score += 6
    if signals.flood_alert:
        score += 8
    if signals.heatwave:
        score += 5
    return min(round(score, 1), 100)


def _compute_disaster_risk(signals: LiveSignals) -> float:
    """Return disaster sub-score 0–100."""
    score = 0.0
    if signals.tsunami_warning:
        score = 95
    elif signals.earthquake_magnitude >= 7.0:
        score = max(score, 70)
    elif signals.earthquake_magnitude >= 5.0:
        score = max(score, 30)
    if _cyclone_is_material(signals.cyclone_category, signals.cyclone_proximity_km):
        cat_score = {1: 15, 2: 45, 3: 75, 4: 90, 5: 100}.get(signals.cyclone_category, 0)
        score = max(score, cat_score)
    return min(round(score, 1), 100)


def _compute_news_risk(signals: LiveSignals) -> float:
    """Return news/geopolitical sub-score 0–100."""
    score = 0.0
    score += signals.war_risk_score * 50
    score += signals.conflict_threat_level * 30
    score += signals.piracy_threat_level * 20
    score += signals.port_blockade_score * 25
    score += min(signals.strike_mentions * 5, 20)
    if signals.infrastructure_damage:
        score += 15
    if signals.tariff_change_flag:
        score += 8
    return min(round(score, 1), 100)


def _compute_congestion_risk(signals: LiveSignals) -> float:
    """Return sea port congestion sub-score 0–100."""
    # Use port_congestion_level (from AISStream) if available, else infer from vessels_at_anchor
    if signals.port_congestion_level > 0:
        base = signals.port_congestion_level * 100
    else:
        if signals.vessels_at_anchor > 30:
            base = 80
        elif signals.vessels_at_anchor > 20:
            base = 60
        elif signals.vessels_at_anchor > 10:
            base = 40
        elif signals.vessels_at_anchor > 5:
            base = 20
        else:
            base = 0
    # Add wait time component
    if signals.avg_docking_wait_hours > 48:
        base += 15
    elif signals.avg_docking_wait_hours > 24:
        base += 8
    return min(round(base, 1), 100)


def calculate_risk(
    base_ml_score: float,
    signals: LiveSignals,
    cargo: ShipmentData,
) -> ScoringResult:
    score = float(base_ml_score)
    adjustments: list[str] = []

    in_hormuz = _in_hormuz_region(signals)
    high_value = cargo.cargo_value_usd > 1_000_000
    hazmat_present = bool(cargo.hazmat_class)

    war = float(getattr(signals, "war_risk_score", 0.0) or 0.0)
    conflict = float(getattr(signals, "conflict_threat_level", 0.0) or 0.0)
    blockade = float(getattr(signals, "port_blockade_score", 0.0) or 0.0)
    piracy = float(getattr(signals, "piracy_threat_level", 0.0) or 0.0)

    # ── 1. Geopolitical / conflict overrides ────────────────────────────────
    if war >= 0.90:
        score = max(score, SEA_WEIGHTS["war_hard_override_score"])
        adjustments.append(f"Override: Extreme war/conflict risk ({war:.0%}) — maritime zone threat")
    elif war >= 0.75:
        score = max(score, SEA_WEIGHTS["war_severe_override_score"])
        adjustments.append(f"Override: Severe conflict risk ({war:.0%}) in shipping corridor")

    if conflict >= 0.80:
        inc = min(conflict * 14, 14)
        score += inc
        adjustments.append(f"+{inc:.0f}: High geopolitical conflict threat ({conflict:.0%})")
    elif conflict >= 0.20:
        inc = min(conflict * 10, 8)
        score += inc
        adjustments.append(f"+{inc:.0f}: Regional conflict threat ({conflict:.0%})")

    if blockade > 0.85:
        score = max(score, SEA_WEIGHTS["blockade_override_score"])
        adjustments.append(f"Override: Severe port/blockade score {blockade:.0%}")
    elif blockade >= 0.30:
        inc = min(blockade * 12, 8)
        score += inc
        adjustments.append(f"+{inc:.0f}: Maritime disruption / blockade risk ({blockade:.0%})")

    if piracy > 0.60:
        score += 8
        adjustments.append(f"+8: Elevated piracy threat ({piracy:.0%})")
    elif piracy >= 0.20:
        inc = min(piracy * 8, 4)
        score += inc
        adjustments.append(f"+{inc:.0f}: Maritime security threat ({piracy:.0%})")

    # ── 2. Chokepoint / Hormuz exposure ─────────────────────────────────────
    if in_hormuz:
        if war >= 0.20 or conflict >= 0.20 or blockade >= 0.20:
            score += 8
            adjustments.append("+8: Strait of Hormuz chokepoint exposure with instability")
        else:
            score += 4
            adjustments.append("+4: Strait of Hormuz chokepoint exposure")

    # ── 3. Critical natural-disaster overrides ──────────────────────────────
    if signals.tsunami_warning:
        score = max(score, 95)
        adjustments.append("Override: Tsunami warning active")

    if signals.earthquake_magnitude >= 7.0:
        score = max(score, 80)
        adjustments.append(f"Override: M{signals.earthquake_magnitude} earthquake near corridor")

    if _cyclone_is_material(signals.cyclone_category, signals.cyclone_proximity_km):
        if signals.cyclone_category >= 3:
            score = max(score, SEA_WEIGHTS["cyclone_cat3_override_score"])
            adjustments.append(
                f"Override: Category {signals.cyclone_category} cyclone "
                f"({signals.cyclone_proximity_km:.0f} km away — within threat range)"
            )
        elif signals.cyclone_category == 2:
            score = max(score, SEA_WEIGHTS["cyclone_cat2_override_score"])
            adjustments.append(
                f"Override: Cat-2 cyclone within {signals.cyclone_proximity_km:.0f} km — on approach vector"
            )
        elif signals.cyclone_category == 1 and signals.cyclone_proximity_km <= 300:
            score += 10
            adjustments.append(f"+10: Cat-1 cyclone at {signals.cyclone_proximity_km:.0f} km — monitor closely")

    # ── 4. Weather additive adjustments ────────────────────────────────────
    if signals.max_wind_speed_knots > 40:
        inc = min((signals.max_wind_speed_knots - 40) * 0.5, 20)
        score += inc
        adjustments.append(f"+{inc:.0f}: Wind {signals.max_wind_speed_knots:.0f} kn")
    elif signals.max_wind_speed_knots > 25:
        inc = (signals.max_wind_speed_knots - 25) * 0.35
        score += inc
        adjustments.append(f"+{inc:.0f}: Elevated wind {signals.max_wind_speed_knots:.0f} kn")

    if signals.wave_height_m > 4:
        inc = min((signals.wave_height_m - 4) * 4, 14)
        score += inc
        adjustments.append(f"+{inc:.0f}: Wave height {signals.wave_height_m:.1f} m")

    if signals.fog_probability > 0.6:
        score += 6
        adjustments.append("+6: High fog probability")

    if signals.flood_alert:
        score += 6
        adjustments.append("+6: Flood alert near port")

    # ── 5. Port congestion (AISStream / AIS-inferred) ────────────────────────
    congestion_lvl = signals.port_congestion_level
    if congestion_lvl > 0:
        # Use normalized congestion level
        if congestion_lvl >= 0.8:
            score += 14
            adjustments.append(f"+14: Severe port congestion ({congestion_lvl:.0%}, source: {signals.port_congestion_source})")
        elif congestion_lvl >= 0.5:
            inc = round(congestion_lvl * 12)
            score += inc
            adjustments.append(f"+{inc}: Moderate port congestion ({congestion_lvl:.0%})")
        elif congestion_lvl >= 0.25:
            score += 5
            adjustments.append(f"+5: Light port congestion ({congestion_lvl:.0%})")
    else:
        # Legacy: fallback to raw vessel count
        if signals.vessels_at_anchor > SEA_WEIGHTS["vessels_anchor_severe"]:
            score += SEA_WEIGHTS["congestion_severe_add"]
            adjustments.append(f"+{SEA_WEIGHTS['congestion_severe_add']}: Severe congestion ({signals.vessels_at_anchor} vessels at anchor)")
        elif signals.vessels_at_anchor > SEA_WEIGHTS["vessels_anchor_moderate"]:
            score += SEA_WEIGHTS["congestion_moderate_add"]
            adjustments.append(f"+{SEA_WEIGHTS['congestion_moderate_add']}: Moderate congestion ({signals.vessels_at_anchor} vessels at anchor)")

    if signals.strike_mentions >= 5:
        score += 12
        adjustments.append(f"+12: Strong strike/labour action signals ({signals.strike_mentions} mentions)")
    elif signals.strike_mentions >= 2:
        score += 7
        adjustments.append(f"+7: Strike mentions detected ({signals.strike_mentions})")

    if signals.tariff_change_flag:
        score += 4
        adjustments.append("+4: Tariff or trade restriction change detected")

    if signals.infrastructure_damage:
        score += 8
        adjustments.append("+8: Port infrastructure damage reported")

    if signals.bunker_fuel_index > 115:
        score += 4
        adjustments.append("+4: Bunker fuel index elevated (carrier surcharge risk)")

    if signals.currency_volatility > 0.05:
        score += 3
        adjustments.append("+3: FX volatility >5% (cost uncertainty)")

    # ── 6. Cargo vulnerability multipliers ─────────────────────────────────
    if cargo.temp_controlled and signals.heatwave:
        score *= 1.25
        adjustments.append("×1.25: Temp-controlled cargo + heatwave")

    if cargo.hazmat_class and war >= 0.5:
        score *= 1.10
        adjustments.append(f"×1.10: Hazmat class {cargo.hazmat_class} in conflict-risk zone")
    elif cargo.hazmat_class and signals.wave_height_m > 3:
        score *= 1.10
        adjustments.append("×1.10: Hazmat + rough sea conditions")
    elif cargo.hazmat_class and in_hormuz:
        score *= 1.08
        adjustments.append(f"×1.08: Hazmat class {cargo.hazmat_class} in Strait of Hormuz chokepoint")

    if cargo.cargo_value_usd > 1_000_000:
        score *= 1.06
        adjustments.append("×1.06: High-value cargo (>$1M), sensitivity raised")
    elif cargo.cargo_value_usd > 500_000:
        score *= 1.03
        adjustments.append("×1.03: High-value cargo (>$500K)")

    if cargo.cargo_type == CargoType.PERISHABLES and signals.avg_docking_wait_hours > 48:
        score += 10
        adjustments.append(f"+10: Perishables + {signals.avg_docking_wait_hours:.0f}h wait risk")

    if cargo.carrier_reliability_index and cargo.carrier_reliability_index < 0.7 and signals.vessels_at_anchor > 10:
        score += 6
        adjustments.append("+6: Low carrier reliability + port congestion")

    # ── 7. Operational seriousness lift ─────────────────────────────────────
    if in_hormuz and high_value and hazmat_present:
        score += 5
        adjustments.append("+5: High-value hazmat cargo in strategic maritime chokepoint")
    elif in_hormuz and (high_value or hazmat_present):
        score += 3
        adjustments.append("+3: Sensitive cargo exposure in strategic maritime chokepoint")

    if war >= 0.2 and high_value:
        score += 3
        adjustments.append("+3: High-value cargo exposed to regional conflict volatility")

    final = min(round(score), 100)

    # ── Sub-scores ────────────────────────────────────────────────────────────
    sub_scores = SubScores(
        base_ml_score=round(float(base_ml_score), 1),
        weather_risk=_compute_weather_risk(signals),
        news_risk=_compute_news_risk(signals),
        disaster_risk=_compute_disaster_risk(signals),
        congestion_risk=_compute_congestion_risk(signals),
        route_risk=round(min(float(blockade) * 100, 100), 1),
        cargo_sensitivity=round(min(
            (1.0 if hazmat_present else 0.0) * 30
            + (1.0 if high_value else 0.0) * 25
            + (1.0 if cargo.temp_controlled else 0.0) * 20,
            100
        ), 1),
    )

    # ── Confidence ─────────────────────────────────────────────────────────────
    if signals.stale_sources >= 3:
        confidence = "LOW"
    elif signals.stale_sources >= 1:
        confidence = "MEDIUM"
    else:
        confidence = "HIGH"

    # ── Risk level ─────────────────────────────────────────────────────────────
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
