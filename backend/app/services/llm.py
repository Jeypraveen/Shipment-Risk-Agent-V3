"""
LLM synthesis service — Sea, Road, and Air modes.
Uses Groq (llama-3.3-70b) with JSON mode.
Falls back to rule-based synthesis when Groq is unavailable.
"""

import json
import re
from app.models.schemas import (
    ShipmentData, LiveSignals, RoadSignals, FlightSignals,
    ScoringResult, TransportMode, VesselPosition
)
from app.config import get_settings

settings = get_settings()


# ── Hormuz bounding box (matches news.py) ─────────────────────────────────────
_HORMUZ_LAT_MIN, _HORMUZ_LAT_MAX = 25.0, 27.5
_HORMUZ_LON_MIN, _HORMUZ_LON_MAX = 55.5, 58.5

# Extended Gulf / Arabian Sea chokepoint band
_GULF_LAT_MIN, _GULF_LAT_MAX = 22.0, 30.0
_GULF_LON_MIN, _GULF_LON_MAX = 50.0, 62.0


def _vessel_in_hormuz(vp: VesselPosition | None) -> bool:
    if vp is None or vp.lat is None or vp.lon is None:
        return False
    return (
        _HORMUZ_LAT_MIN <= vp.lat <= _HORMUZ_LAT_MAX
        and _HORMUZ_LON_MIN <= vp.lon <= _HORMUZ_LON_MAX
    )


def _vessel_in_gulf(vp: VesselPosition | None) -> bool:
    if vp is None or vp.lat is None or vp.lon is None:
        return False
    return (
        _GULF_LAT_MIN <= vp.lat <= _GULF_LAT_MAX
        and _GULF_LON_MIN <= vp.lon <= _GULF_LON_MAX
    )


# ── System Prompts ────────────────────────────────────────────────────────────

SEA_SYSTEM_PROMPT = """You are the Head of Risk Operations at a global freight company.
A logistics manager needs your decision in the next 30 minutes.
Return a JSON object with EXACTLY these keys:
- primary_issue: string (1 sentence — the single most operationally critical threat right now)
- root_cause: string (1-2 sentences — the underlying reason, specific with names, distances, context)
- identified_risks: array of 2-4 strings (each risk distinct and factual)
- proactive_mitigation_strategies: array of 3-5 strings

For mitigation_strategies, prefix each item with its urgency:
  [IMMEDIATE] — must act within 4 hours
  [URGENT] — act within 24 hours
  [MONITOR] — watch and reassess

THREAT RANKING RULES — follow these strictly:
1. If the vessel is in or near the Strait of Hormuz AND war/conflict/geopolitical signals are present,
   geopolitical and maritime disruption risk IS the primary issue. Name the chokepoint explicitly.
2. Hazardous or high-value cargo (LNG, hazmat, >$1M) in a conflict zone multiplies operational seriousness —
   mention this in root_cause.
3. No viable diversion port means the vessel cannot escape — that must appear in identified_risks.
4. Weather is only primary if: cyclone cat 2+ within 600 km, OR active severe weather at the port.
   A cyclone that is more than 1000 km away and cat 1 is background noise — mention it in identified_risks
   at most, never as primary_issue.
5. Do not say position data is unavailable if a vessel position is provided — use it.
6. Rank identified_risks by operational impact, not by order they appear in the signal data.

Additional rules:
- Name specific ports, vessels, carriers, distances where given
- If vessel will arrive BEFORE a threat peaks, state it — it changes the recommendation
- No filler, no markdown, no explanation outside the JSON
- Return ONLY valid JSON, nothing else"""


ROAD_SYSTEM_PROMPT = """You are the Head of Fleet Risk Operations at a logistics company.
A dispatcher needs your decision in the next 15 minutes.
Return a JSON object with EXACTLY these keys:
- primary_issue: string (1 sentence — the single most critical threat on this route right now)
- root_cause: string (1-2 sentences — specific cause with road names or locations where known)
- identified_risks: array of 2-4 strings
- proactive_mitigation_strategies: array of 3-5 strings

For mitigation_strategies, prefix each item with its urgency:
  [IMMEDIATE] — driver/dispatcher must act now
  [URGENT] — act before next rest stop
  [MONITOR] — watch conditions and reassess

Rules:
- Be specific: name highways, cities, distances, driver rest times where given
- If an alternate route is available, name it explicitly
- No filler text, no markdown, no explanation outside the JSON
- Return ONLY valid JSON, nothing else"""


AIR_SYSTEM_PROMPT = """You are the Head of Air Cargo Risk Operations at a global freight forwarder.
A cargo manager needs your decision before the next dispatch window.
Return a JSON object with EXACTLY these keys:
- primary_issue: string (1 sentence — the single most critical threat to this air shipment right now)
- root_cause: string (1-2 sentences — specific cause with airport codes, delays, weather, or airspace details)
- identified_risks: array of 2-4 strings
- proactive_mitigation_strategies: array of 3-5 strings

For mitigation_strategies, prefix each item with its urgency:
  [IMMEDIATE] — act before flight departure / within 1 hour
  [URGENT] — act within 4 hours
  [MONITOR] — watch and reassess at next checkpoint

Rules:
- Name specific airports (IATA codes), airlines, flight numbers, and delay minutes where given
- If cargo is temp-controlled, address cold-chain exposure window explicitly
- If there is a ground stop or airspace restriction, state the impact on schedule directly
- No filler text, no markdown, no explanation outside the JSON
- Return ONLY valid JSON, nothing else"""


# ── Prompt Builders ───────────────────────────────────────────────────────────

def _compute_timing_context(signals: LiveSignals) -> str:
    """
    Compute a timing narrative for the vessel.

    Deliberately does NOT return "unavailable" just because speed or distance
    are missing — DB snapshot positions often lack those fields, but the position
    itself is valid and should be described.
    """
    vp = signals.vessel_position
    if vp is None or vp.lat is None or vp.lon is None:
        return "Vessel position: not available in current data."

    # Build base location string
    pos_str = f"Vessel is at lat={vp.lat:.4f}, lon={vp.lon:.4f}"
    if vp.source:
        pos_str += f" (source: {vp.source})"

    # Timing estimate if we have speed + distance
    eta_str = None
    if vp.speed_knots and vp.distance_to_port_nm:
        speed = vp.speed_knots or 14.0
        dist = vp.distance_to_port_nm
        eta_hours = dist / speed if speed > 0 else dist / 14.0
        eta_str = f"{int(eta_hours)}h {int((eta_hours % 1) * 60)}m"

    # Cyclone materiality check — only flag if genuinely on approach
    cyclone_material = (
        signals.cyclone_category >= 2 and signals.cyclone_proximity_km <= 600
    ) or (
        signals.cyclone_category >= 3 and signals.cyclone_proximity_km <= 1500
    )

    if eta_str and cyclone_material:
        cyclone_hours = signals.cyclone_proximity_km / 50
        if eta_hours < cyclone_hours:
            return (
                f"CRITICAL TIMING: {pos_str}. Vessel arrives in {eta_str} but "
                f"cat-{signals.cyclone_category} cyclone expected in ~{int(cyclone_hours)}h. "
                f"Vessel will be at sea during peak conditions."
            )
        return (
            f"{pos_str}. ETA {eta_str}. Cat-{signals.cyclone_category} cyclone "
            f"at {signals.cyclone_proximity_km:.0f} km — vessel may reach port "
            f"before worst conditions if speed is maintained."
        )

    if eta_str:
        return (
            f"{pos_str}. Distance to port: {vp.distance_to_port_nm:.0f} NM. "
            f"ETA: {eta_str} at {vp.speed_knots:.0f} kn."
        )

    return pos_str + "."


def _build_threat_priority_block(
    signals: LiveSignals,
    cargo: ShipmentData,
    alt_port: str | None,
    vp: VesselPosition | None,
) -> str:
    """
    Build an explicit threat priority assessment that the LLM reads BEFORE
    the raw signal data. This prevents the LLM from elevating background
    signals (like a distant cat-1 cyclone) over dominant operational risks.
    """
    lines = ["THREAT PRIORITY ASSESSMENT (ranked by operational impact):"]
    rank = 1

    # Geopolitical / conflict — highest priority if present
    if signals.war_risk_score >= 0.5 or signals.conflict_threat_level >= 0.5:
        in_hormuz = _vessel_in_hormuz(vp)
        in_gulf = _vessel_in_gulf(vp)
        zone = "Strait of Hormuz" if in_hormuz else ("Arabian Gulf / Persian Gulf region" if in_gulf else "active conflict zone")
        lines.append(
            f"  [{rank}] DOMINANT — Geopolitical/conflict risk: war_risk={signals.war_risk_score:.0%}, "
            f"conflict_threat={signals.conflict_threat_level:.0%}. "
            f"Vessel is positioned in the {zone}. This is the primary operational threat."
        )
        rank += 1

    if signals.port_blockade_score > 0.4:
        lines.append(
            f"  [{rank}] HIGH — Port blockade/maritime disruption: {signals.port_blockade_score:.0%} score."
        )
        rank += 1

    if signals.piracy_threat_level > 0.3:
        lines.append(
            f"  [{rank}] HIGH — Piracy/security threat: {signals.piracy_threat_level:.0%}."
        )
        rank += 1

    # Cargo sensitivity
    is_hazmat_in_conflict = cargo.hazmat_class and signals.war_risk_score >= 0.5
    is_high_value = cargo.cargo_value_usd > 1_000_000
    if is_hazmat_in_conflict or is_high_value:
        lines.append(
            f"  [{rank}] HIGH — Cargo sensitivity: "
            + (f"hazmat class {cargo.hazmat_class} in conflict zone, " if is_hazmat_in_conflict else "")
            + (f"value ${cargo.cargo_value_usd:,.0f} (>$1M multiplier applies)." if is_high_value else "")
        )
        rank += 1

    # Diversion
    if not alt_port:
        lines.append(
            f"  [{rank}] HIGH — No viable diversion port within range. "
            f"Vessel cannot reroute if primary route is blocked."
        )
        rank += 1
    else:
        lines.append(f"  [{rank}] NOTE — Diversion option available: {alt_port}.")
        rank += 1

    # Strike / labour disruption
    if signals.strike_mentions >= 2:
        lines.append(
            f"  [{rank}] MEDIUM — Strike/labour disruption: {signals.strike_mentions} mentions."
        )
        rank += 1

    # Cyclone — only flag if materially close
    if signals.cyclone_category > 0:
        from app.services.scoring import _cyclone_is_material
        if _cyclone_is_material(signals.cyclone_category, signals.cyclone_proximity_km):
            lines.append(
                f"  [{rank}] MEDIUM — Cat-{signals.cyclone_category} cyclone at "
                f"{signals.cyclone_proximity_km:.0f} km — within material threat range."
            )
        else:
            lines.append(
                f"  [BACKGROUND] LOW MATERIALITY — Cat-{signals.cyclone_category} cyclone at "
                f"{signals.cyclone_proximity_km:.0f} km. Too distant to be primary issue. "
                f"Include in identified_risks only, never as primary_issue."
            )
        rank += 1

    # Severe local weather
    if signals.max_wind_speed_knots > 40 or signals.wave_height_m > 4:
        lines.append(
            f"  [{rank}] MEDIUM — Severe local weather: wind {signals.max_wind_speed_knots:.0f} kn, "
            f"waves {signals.wave_height_m:.1f} m."
        )
        rank += 1

    if rank == 1:
        lines.append("  No dominant risk signals detected — low baseline risk.")

    return "\n".join(lines)


def _build_sea_prompt(
    shipment: ShipmentData,
    signals: LiveSignals,
    scoring: ScoringResult,
    alt_port: str | None,
    alt_dist: float | None,
) -> str:
    vp = signals.vessel_position

    # Position line — always show coordinates if available
    if vp and vp.lat is not None and vp.lon is not None:
        position_line = f"lat={vp.lat:.4f}, lon={vp.lon:.4f}"
        if vp.speed_knots:
            position_line += f" | Speed: {vp.speed_knots:.1f} kn"
        if vp.heading:
            position_line += f" | Heading: {vp.heading:.0f}°"
        position_line += f" | Source: {vp.source or 'unknown'}"
        in_hormuz = _vessel_in_hormuz(vp)
        in_gulf = _vessel_in_gulf(vp)
        if in_hormuz:
            position_line += " ⚠ VESSEL IS IN STRAIT OF HORMUZ"
        elif in_gulf:
            position_line += " ⚠ VESSEL IS IN ARABIAN/PERSIAN GULF REGION"
    else:
        position_line = "Coordinates not available"

    timing_context = _compute_timing_context(signals)
    reliability = f"{shipment.carrier_reliability_index:.0%}" if shipment.carrier_reliability_index else "N/A"
    vessel_teu = f"{shipment.vessel_size_teu:,}" if shipment.vessel_size_teu else "N/A"
    threat_priority = _build_threat_priority_block(signals, shipment, alt_port, vp)

    # Cyclone materiality label for the raw signal line
    from app.services.scoring import _cyclone_is_material
    if signals.cyclone_category > 0:
        cyclone_materiality = (
            "MATERIAL — within threat range"
            if _cyclone_is_material(signals.cyclone_category, signals.cyclone_proximity_km)
            else f"LOW MATERIALITY — {signals.cyclone_proximity_km:.0f} km away, not operationally relevant as primary issue"
        )
    else:
        cyclone_materiality = "none"

    return f"""
SHIPMENT: {shipment.shipment_id}
Cargo: {shipment.cargo_type.value}, ${shipment.cargo_value_usd:,.0f}, temp_controlled={shipment.temp_controlled}, hazmat={shipment.hazmat_class or 'none'}
Carrier: {shipment.carrier_name} (reliability {reliability})
Vessel: {shipment.vessel_name or 'Unknown'} ({vessel_teu} TEU)
Route: {shipment.origin_port} → {shipment.destination_port}

CURRENT VESSEL POSITION:
{position_line}

POSITION TIMING:
{timing_context}

{threat_priority}

RISK SCORE: {scoring.score}/100 ({scoring.level.value}) — Confidence: {scoring.confidence}
Score drivers (ordered by weight): {', '.join(scoring.adjustments[:6]) or 'none significant'}

RAW SIGNAL DATA (use threat priority assessment above to rank, not signal order below):
- Weather: Wind {signals.max_wind_speed_knots:.0f} kn | Waves {signals.wave_height_m:.1f} m | Fog {signals.fog_probability:.0%} | Heatwave: {signals.heatwave}
- Cyclone: cat {signals.cyclone_category} at {signals.cyclone_proximity_km:.0f} km — {cyclone_materiality}
- Other disasters: Tsunami warning={signals.tsunami_warning} | Earthquake M{signals.earthquake_magnitude:.1f} | Flood alert={signals.flood_alert}
- Port intel: {signals.vessels_at_anchor} vessels at anchor | Avg wait {signals.avg_docking_wait_hours:.0f}h | Blockade score {signals.port_blockade_score:.0%}
- Disruption: {signals.strike_mentions} strike mentions | Infra damage: {signals.infrastructure_damage}
- Market: Bunker index {signals.bunker_fuel_index:.0f} | FX volatility {signals.currency_volatility:.2%} | Tariff change: {signals.tariff_change_flag}
- Geopolitical: War/conflict risk {signals.war_risk_score:.0%} | Conflict threat {signals.conflict_threat_level:.0%} | Piracy {signals.piracy_threat_level:.0%}
{f'- DIVERSION: {alt_port} ({alt_dist:.0f} NM from current position, TEU-compatible)' if alt_port else '- DIVERSION: None available within range'}

Cargo note: {'Reefer containers lose cooling after 72h of power interruption — vessel idle time is critical.' if shipment.temp_controlled else ''}{'Hazmat class ' + shipment.hazmat_class + ' requires port authority pre-clearance at any diversion port.' if shipment.hazmat_class else ''}

Return JSON only.
"""


def _build_road_prompt(
    shipment: ShipmentData,
    signals: RoadSignals,
    scoring: ScoringResult,
    route_distance_km: float | None,
    estimated_travel_time: str | None,
    alternate_route_note: str | None,
) -> str:
    tp = signals.truck_position
    position_str = ""
    if tp and tp.distance_to_dest_km:
        position_str = f"Truck is {tp.distance_to_dest_km:.0f} km from destination, ETA {tp.estimated_arrival or 'unknown'}."
    reliability = f"{shipment.carrier_reliability_index:.0%}" if shipment.carrier_reliability_index else "N/A"
    return f"""
SHIPMENT: {shipment.shipment_id}  [ROAD / TRUCK]
Cargo: {shipment.cargo_type.value}, ${shipment.cargo_value_usd:,.0f}, temp_controlled={shipment.temp_controlled}, hazmat={shipment.hazmat_class or 'none'}
Carrier: {shipment.carrier_name} (reliability {reliability})
Route: {shipment.origin_port} → {shipment.destination_port}
{f'Total distance: {route_distance_km:.0f} km | Normal ETA: {estimated_travel_time}' if route_distance_km else ''}
{position_str}

RISK SCORE: {scoring.score}/100 ({scoring.level.value}) — Confidence: {scoring.confidence}
Key risk drivers: {', '.join(scoring.adjustments[:5]) or 'none significant'}

LIVE THREAT DATA:
- Traffic: Congestion {signals.traffic_congestion_level:.0%} | Extra delay {signals.congestion_delay_hours:.1f}h
- Road events: Closure detected={signals.road_closure_detected} ({signals.closure_mentions} reports) | Accidents: {signals.accident_mentions}
- Weather: Wind {signals.max_wind_speed_kmh:.0f} km/h | Precip {signals.precipitation_mm:.0f}mm | Fog {signals.fog_probability:.0%} | Ice: {signals.ice_risk} | Heatwave: {signals.heatwave}
{f'- ALTERNATE ROUTE: {alternate_route_note}' if alternate_route_note else '- No active road closure — primary route clear'}

Cargo note: {'Reefer unit runtime on primary power — extended delays risk cargo temperature breach.' if shipment.temp_controlled else ''}{'Hazmat class ' + shipment.hazmat_class + ' — driver must notify authorities immediately if route changes.' if shipment.hazmat_class else ''}

Return JSON only.
"""


def _build_air_prompt(
    shipment: ShipmentData,
    signals: FlightSignals,
    scoring: ScoringResult,
) -> str:
    fp = signals.flight_position
    pos_str = (
        f"In-flight: lat={fp.lat:.2f}, lon={fp.lon:.2f}, alt={fp.altitude_m:.0f}m, "
        f"speed={fp.velocity_mps:.0f}m/s, heading={fp.heading:.0f}°"
        if fp and fp.lat else "Position: Pre-departure or tracking unavailable"
    )
    reliability = f"{shipment.carrier_reliability_index:.0%}" if shipment.carrier_reliability_index else "N/A"
    return f"""
SHIPMENT: {shipment.shipment_id}  [AIR CARGO]
Flight: {shipment.flight_number} | Airline: {shipment.airline}
Route: {shipment.origin_airport} → {shipment.destination_airport}
{pos_str}
Cargo: {shipment.cargo_type.value}, ${shipment.cargo_value_usd:,.0f}, temp_controlled={shipment.temp_controlled}, hazmat={shipment.hazmat_class or 'none'}
Carrier reliability: {reliability}

RISK SCORE: {scoring.score}/100 ({scoring.level.value}) — Confidence: {scoring.confidence}
Key risk drivers: {', '.join(scoring.adjustments[:5]) or 'none significant'}

AIRPORT & ROUTE SIGNALS:
- Departure delay: {signals.departure_delay_minutes:.0f} min | Arrival delay: {signals.arrival_delay_minutes:.0f} min
- Airport congestion: {signals.airport_congestion_level:.0%} | Ground stop: {signals.ground_stop_active}
- Turbulence risk: {signals.turbulence_risk_level:.0%} | Volcanic ash: {signals.volcanic_ash_warning}
- Airspace restriction: {signals.airspace_restriction}
- Strike mentions: {signals.strike_mentions} | Security incidents: {signals.security_incident_mentions}
- Customs delay risk: {signals.customs_delay_risk:.0%}

WEATHER AT DESTINATION ({shipment.destination_airport}):
- Wind: {signals.max_wind_speed_kmh:.0f} km/h | Precip: {signals.precipitation_mm:.1f}mm
- Fog: {signals.fog_probability:.0%} | Thunderstorm: {signals.thunderstorm_risk} | Heatwave: {signals.heatwave}

Cargo note: {'Cold-chain: ground delay beyond 90min risks cargo temperature excursion — monitor hold power status.' if shipment.temp_controlled else ''}{'Hazmat ' + shipment.hazmat_class + ' — requires NOTOC and pre-clearance with destination customs.' if shipment.hazmat_class else ''}

Return JSON only.
"""


# ── Main synthesize function ──────────────────────────────────────────────────

async def synthesize(
    shipment: ShipmentData,
    signals,
    scoring: ScoringResult,
    alt_port: str | None = None,
    alt_dist: float | None = None,
    route_distance_km: float | None = None,
    estimated_travel_time: str | None = None,
    alternate_route_note: str | None = None,
) -> dict:
    is_road = shipment.transport_mode == TransportMode.ROAD
    is_air  = shipment.transport_mode == TransportMode.AIR

    if not settings.GROQ_API_KEY:
        return _fallback_synthesis(scoring, signals, is_road, is_air)

    try:
        from groq import AsyncGroq
        client = AsyncGroq(api_key=settings.GROQ_API_KEY)

        if is_air:
            system  = AIR_SYSTEM_PROMPT
            content = _build_air_prompt(shipment, signals, scoring)
        elif is_road:
            system  = ROAD_SYSTEM_PROMPT
            content = _build_road_prompt(
                shipment, signals, scoring,
                route_distance_km, estimated_travel_time, alternate_route_note,
            )
        else:
            system  = SEA_SYSTEM_PROMPT
            content = _build_sea_prompt(shipment, signals, scoring, alt_port, alt_dist)

        resp = await client.chat.completions.create(
            model=settings.GROQ_MODEL,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system},
                {"role": "user",   "content": content},
            ],
            max_tokens=800,
            temperature=0.2,
        )
        return json.loads(resp.choices[0].message.content)

    except Exception:
        return _fallback_synthesis(scoring, signals, is_road, is_air)


# ── Fallback (no Groq) ────────────────────────────────────────────────────────

def _clean_adjustment(adj: str) -> str:
    cleaned = re.sub(r'^[\+×xX]?[\d.]+[×x]?:\s*', '', adj)
    cleaned = re.sub(r'^Override:\s*', '', cleaned)
    return cleaned.strip()


def _fallback_synthesis(scoring: ScoringResult, signals, is_road: bool, is_air: bool = False) -> dict:
    adjustments = scoring.adjustments
    cleaned     = [_clean_adjustment(a) for a in adjustments]

    if not cleaned:
        return {
            "primary_issue": "No significant threats detected on the current route.",
            "root_cause": "Historical ML model indicates low baseline risk for this corridor.",
            "identified_risks": ["Minor seasonal delays remain possible"],
            "proactive_mitigation_strategies": [
                "[MONITOR] Check conditions every 6 hours",
                "[MONITOR] Confirm carrier ETA 24h before arrival",
            ],
        }

    primary = cleaned[0]
    root    = f"Risk elevated by: {'; '.join(cleaned[:3])}."
    risks   = cleaned[:4]

    if is_air:
        strategies = [
            "[IMMEDIATE] Contact airline cargo ops team and confirm flight departure status",
            "[URGENT] Verify cargo hold power status for temperature-sensitive shipments",
            "[URGENT] Check customs pre-clearance documents for destination airport",
            "[MONITOR] Monitor airport ATIS for weather and runway status",
        ]
        if hasattr(signals, "ground_stop_active") and signals.ground_stop_active:
            strategies.insert(0, "[IMMEDIATE] Ground stop confirmed — rebook next available slot and notify consignee")
        if hasattr(signals, "strike_mentions") and signals.strike_mentions >= 2:
            strategies.insert(0, "[IMMEDIATE] Strike activity detected — contact alternative airline for contingency")
        if hasattr(signals, "turbulence_risk_level") and signals.turbulence_risk_level > 0.6:
            strategies.append("[URGENT] Notify shipper — fragile cargo may require additional securing")

    elif is_road:
        strategies = [
            "[IMMEDIATE] Contact fleet dispatcher and confirm current road conditions",
            "[URGENT] Check navigation app for real-time routing around incidents",
            "[URGENT] Review cargo insurance and activate delay clauses if applicable",
            "[MONITOR] Update ETA with consignee and warehouse team",
        ]
        if hasattr(signals, "road_closure_detected") and signals.road_closure_detected:
            strategies.insert(0, "[IMMEDIATE] Reroute via alternate highway — closure confirmed on primary route")
        if hasattr(signals, "ice_risk") and signals.ice_risk:
            strategies.insert(0, "[IMMEDIATE] Reduce to 45 km/h maximum — ice confirmed on road surface")

    else:
        # Sea fallback — check geopolitical signals first
        vp = getattr(signals, "vessel_position", None)
        in_hormuz = _vessel_in_hormuz(vp)
        war_risk = getattr(signals, "war_risk_score", 0.0)
        conflict = getattr(signals, "conflict_threat_level", 0.0)

        if in_hormuz or war_risk >= 0.5 or conflict >= 0.5:
            zone = "Strait of Hormuz" if in_hormuz else "active conflict zone"
            primary = (
                f"Vessel faces elevated operational risk due to geopolitical instability "
                f"and maritime disruption exposure in the {zone}"
            )
            root = (
                f"The vessel is positioned in the {zone}, where conflict-related maritime "
                f"instability, constrained shipping passage, and limited diversion options "
                f"create a more significant operational threat than any distant weather activity."
            )
            strategies = [
                "[IMMEDIATE] Alert carrier operations and Nakilat — confirm vessel is monitoring "
                "maritime security broadcasts on VHF 16 and following coalition naval guidance",
                "[IMMEDIATE] Verify hazmat pre-clearance status at INNSA before transit continues",
                "[URGENT] Confirm no active naval blockade or passage restriction advisory "
                "from UKMTO (United Kingdom Maritime Trade Operations) for Hormuz corridor",
                "[URGENT] Review war-risk insurance clause activation threshold — "
                "current geopolitical score may breach policy trigger",
                "[MONITOR] Track conflict escalation signals and reassess diversion options "
                "every 4 hours — no viable alternate port currently identified",
            ]
        else:
            strategies = [
                "[IMMEDIATE] Contact carrier operations team and flag risk level",
                "[URGENT] Review cargo insurance coverage and activate relevant clauses",
                "[URGENT] Monitor port authority advisories every 6 hours",
                "[MONITOR] Confirm vessel speed maintained to beat approaching weather window",
            ]
            if hasattr(signals, "cyclone_category") and signals.cyclone_category >= 2:
                strategies.insert(
                    0, "[IMMEDIATE] Evaluate port diversion — cyclone on approach vector, time-critical decision"
                )
            if hasattr(signals, "strike_mentions") and signals.strike_mentions >= 3:
                strategies.append(
                    "[URGENT] Arrange alternate inland freight routing in case of port shutdown"
                )

    return {
        "primary_issue": primary,
        "root_cause": root,
        "identified_risks": risks,
        "proactive_mitigation_strategies": strategies,
    }