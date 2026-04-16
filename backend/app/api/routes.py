"""
API Routes — production-grade assess pipeline for sea, road, and air.

Design contract:
  1. Shipment master data comes ONLY from Supabase via database.get_shipment().
  2. Congestion intelligence: TomTom (road), FAA NAS (air), AISStream (sea).
  3. LLM (Groq) is used ONLY for explanation and mitigation — never for scoring.
  4. Response includes sub-scores, congestion_risk, data_sources_used.
"""

import asyncio
import time
from datetime import datetime, timezone
from app.services.road_simulation import apply_road_simulation
from fastapi import Header, Depends
from app.models.schemas import AsyncAssessRequest, AssessJobResponse, AsyncAssessAcceptedResponse
from app.core.auth import CurrentUser
from app.core.rbac import require_authenticated_user

from fastapi import APIRouter, HTTPException, Depends
from app.models.schemas import ShipmentSensitiveInfo, ShipmentSensitiveUpsertRequest

from app.models.schemas import (
    AssessmentRequest, AssessmentResponse, ErrorResponse, HealthResponse, ShipmentCreateRequest,
    LiveSignals, RoadSignals, FlightSignals,
    VesselPosition, TruckPosition, FlightPosition,
    ShipmentPublic, ShipmentAdmin,
)
from app.exceptions import ShipmentNotFoundError, DatabaseUnavailableError
from app.core.auth import CurrentUser
from app.core.rbac import require_authenticated_user, require_admin
from app.constants import resolve_port_name
from app.services import parser, database
from app.services.cache import is_cache_connected
from app.services.ml_scorer import predict_base_score, is_model_loaded
from app.services.scoring import calculate_risk
from app.services.road_scorer import calculate_road_risk
from app.services.flight_scorer import calculate_flight_risk
from app.services.llm import synthesize
from app.services.routing import find_alternative_port, build_sea_visual_routes
from app.services.road_routing import get_road_route
from app.services.gps import get_truck_position
from app.services.flight import get_flight_position
from app.services.signals import weather, disasters, news, ais, fx
from app.services.signals.road import fetch_road_events, fetch_road_weather
from app.services.signals.flight import fetch_flight_signals
from app.services.signals.congestion_road import fetch_road_congestion
from app.services.signals.congestion_air import fetch_airport_congestion
from app.services.signals.congestion_sea import fetch_sea_port_congestion
from app.config import get_settings
from app.utils.logger import logger
from fastapi import Header
from app.models.schemas import AsyncAssessRequest, AssessJobResponse, AsyncAssessAcceptedResponse

settings = get_settings()
router = APIRouter()


# ─────────────────────────────────────────────────────────────────────────────
# Shared helpers
# ─────────────────────────────────────────────────────────────────────────────

def _safe_dict(value) -> dict:
    """Return value if it is a dict, else empty dict. Absorbs gather() exceptions."""
    return value if isinstance(value, dict) else {}


def _serialize_assess_job(row: dict) -> AssessJobResponse:
    return AssessJobResponse(
        job_id=str(row.get("job_id")),
        shipment_id=row.get("shipment_id"),
        status=row.get("status"),
        transport_mode=row.get("transport_mode"),
        result_json=row.get("result_json"),
        error_message=row.get("error_message"),
        created_at=str(row.get("created_at")) if row.get("created_at") else None,
        updated_at=str(row.get("updated_at")) if row.get("updated_at") else None,
        idempotency_key=row.get("idempotency_key"),
    )


def _serialize_assess_job(row: dict) -> AssessJobResponse:
    return AssessJobResponse(
        job_id=str(row.get("job_id")),
        shipment_id=row.get("shipment_id"),
        status=row.get("status"),
        transport_mode=row.get("transport_mode"),
        result_json=row.get("result_json"),
        error_message=row.get("error_message"),
        created_at=str(row.get("created_at")) if row.get("created_at") else None,
        updated_at=str(row.get("updated_at")) if row.get("updated_at") else None,
        idempotency_key=row.get("idempotency_key"),
    )


def _count_stale(sources: list[dict], stale_markers=("cache", "error", "mock")) -> int:
    return sum(1 for d in sources if d.get("_source") in stale_markers)


def _collect_data_sources(freshness: dict) -> list[str]:
    """Build a human-readable list of data sources used in this assessment."""
    sources = []
    source_labels = {
        "live": "✓ Live",
        "cache": "↑ Cached",
        "mock": "⚠ Simulated",
        "ors": "✓ ORS",
        "tomtom": "✓ TomTom",
        "faa_nas": "✓ FAA NAS",
        "aisstream_live": "✓ AISStream",
        "error": "✗ Error",
        "unknown": "? Unknown",
        "haversine": "⚠ Estimated",
    }
    for signal, src in freshness.items():
        label = source_labels.get(src, src)
        sources.append(f"{signal}: {label}")
    return sources


async def _resolve_shipment(shipment_id: str):
    if not database.is_db_connected():
        raise DatabaseUnavailableError()
    shipment = await database.get_shipment(shipment_id)
    if shipment is None:
        raise ShipmentNotFoundError(shipment_id)
    return shipment

@router.get("/shipments/{shipment_id}/sensitive", response_model=ShipmentSensitiveInfo)
async def get_sensitive_shipment(
    shipment_id: str,
    _user: CurrentUser = Depends(require_admin),
):
    data = await database.get_shipment_sensitive_info(shipment_id)
    if not data:
        raise HTTPException(
            status_code=404,
            detail={
                "error": "SENSITIVE_INFO_NOT_FOUND",
                "detail": f"No sensitive info found for shipment {shipment_id}.",
            },
        )
    return ShipmentSensitiveInfo(**data)


@router.post("/assess/async", response_model=AsyncAssessAcceptedResponse)
async def assess_async(
    payload: AsyncAssessRequest,
    _user: CurrentUser = Depends(require_authenticated_user),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    shipment = await _resolve_shipment(payload.shipment_id)
    transport_mode = shipment.transport_mode

    request_payload = {
        "shipment_id": payload.shipment_id,
        "query": payload.query or f"Assess shipment #{payload.shipment_id}",
        "transport_mode": transport_mode,
    }

    if idempotency_key:
        existing = await database.get_idempotency_record(
            idempotency_key=idempotency_key,
            endpoint="/assess/async",
            user_id=_user.id,
        )
        if existing and existing.get("job_id"):
            existing_job = await database.get_assess_job(existing["job_id"])
            if existing_job:
                return AsyncAssessAcceptedResponse(
                    message="Existing job reused for this idempotency key.",
                    job=_serialize_assess_job(existing_job),
                    reused_existing=True,
                )

    job = await database.create_assess_job(
        shipment_id=payload.shipment_id,
        requested_by=_user.id,
        transport_mode=transport_mode,
        request_payload=request_payload,
        idempotency_key=idempotency_key,
    )

    if not job:
        raise HTTPException(
            status_code=500,
            detail={"error": "JOB_CREATE_FAILED", "detail": "Unable to create assess job."},
        )

    if idempotency_key:
        await database.create_idempotency_record(
            idempotency_key=idempotency_key,
            endpoint="/assess/async",
            user_id=_user.id,
            request_payload=request_payload,
            job_id=job["job_id"],
        )

    return AsyncAssessAcceptedResponse(
        message="Assess job queued successfully.",
        job=_serialize_assess_job(job),
        reused_existing=False,
    )

@router.post("/assess/async", response_model=AsyncAssessAcceptedResponse)
async def assess_async(
    payload: AsyncAssessRequest,
    _user: CurrentUser = Depends(require_authenticated_user),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    shipment = await _resolve_shipment(payload.shipment_id)
    transport_mode = shipment.transport_mode

    request_payload = {
        "shipment_id": payload.shipment_id,
        "query": payload.query or f"Assess shipment #{payload.shipment_id}",
        "transport_mode": transport_mode,
    }

    if idempotency_key:
        existing = await database.get_idempotency_record(
            idempotency_key=idempotency_key,
            endpoint="/assess/async",
            user_id=_user.id,
        )
        if existing and existing.get("job_id"):
            existing_job = await database.get_assess_job(existing["job_id"])
            if existing_job:
                return AsyncAssessAcceptedResponse(
                    message="Existing job reused for this idempotency key.",
                    job=_serialize_assess_job(existing_job),
                    reused_existing=True,
                )

    job = await database.create_assess_job(
        shipment_id=payload.shipment_id,
        requested_by=_user.id,
        transport_mode=transport_mode,
        request_payload=request_payload,
        idempotency_key=idempotency_key,
    )

    if not job:
        raise HTTPException(
            status_code=500,
            detail={"error": "JOB_CREATE_FAILED", "detail": "Unable to create assess job."},
        )

    if idempotency_key:
        await database.create_idempotency_record(
            idempotency_key=idempotency_key,
            endpoint="/assess/async",
            user_id=_user.id,
            request_payload=request_payload,
            job_id=job["job_id"],
        )

    from app.workers.assess_worker import process_assess_job
    process_assess_job.send(str(job["job_id"]))

    return AsyncAssessAcceptedResponse(
        message="Assess job queued successfully.",
        job=_serialize_assess_job(job),
        reused_existing=False,
    )



@router.get("/jobs/{job_id}", response_model=AssessJobResponse)
async def get_job_status(
    job_id: str,
    _user: CurrentUser = Depends(require_authenticated_user),
):
    job = await database.get_assess_job(job_id)
    if not job:
        raise HTTPException(
            status_code=404,
            detail={"error": "JOB_NOT_FOUND", "detail": f"No job found for {job_id}."},
        )

    is_admin = (_user.role or "").lower() == "admin"
    if not is_admin and str(job.get("requested_by") or "") != _user.id:
        raise HTTPException(
            status_code=403,
            detail={"error": "JOB_ACCESS_DENIED", "detail": "You cannot access this job."},
        )

    return _serialize_assess_job(job)


@router.get("/jobs/{job_id}", response_model=AssessJobResponse)
async def get_job_status(
    job_id: str,
    _user: CurrentUser = Depends(require_authenticated_user),
):
    job = await database.get_assess_job(job_id)
    if not job:
        raise HTTPException(
            status_code=404,
            detail={"error": "JOB_NOT_FOUND", "detail": f"No job found for {job_id}."},
        )

    return _serialize_assess_job(job)


@router.put("/shipments/{shipment_id}/sensitive", response_model=ShipmentSensitiveInfo)
async def put_sensitive_shipment(
    shipment_id: str,
    payload: ShipmentSensitiveUpsertRequest,
    _user: CurrentUser = Depends(require_admin),
):
    payload = payload.model_copy(update={"shipment_id": shipment_id})

    saved = await database.upsert_shipment_sensitive_info(payload)
    if not saved:
        raise HTTPException(
            status_code=500,
            detail={
                "error": "SENSITIVE_INFO_SAVE_FAILED",
                "detail": f"Unable to save sensitive info for shipment {shipment_id}.",
            },
        )

    return ShipmentSensitiveInfo(**saved)


def _to_public_shipment(row: dict) -> ShipmentPublic:
    return ShipmentPublic(
        shipment_id=row.get("shipment_id"),
        transport_mode=row.get("transport_mode"),
        cargo_type=row.get("cargo_type"),
        carrier_name=row.get("carrier_name"),
        origin_port=row.get("origin_port"),
        destination_port=row.get("destination_port"),
        origin_airport=row.get("origin_airport"),
        destination_airport=row.get("destination_airport"),
        origin_lat=row.get("origin_lat"),
        origin_lon=row.get("origin_lon"),
        destination_lat=row.get("destination_lat"),
        destination_lon=row.get("destination_lon"),
        historical_avg_transit_days=row.get("historical_avg_transit_days"),
        route_delay_p95=row.get("route_delay_p95"),
        carrier_reliability_index=row.get("carrier_reliability_index"),
    )


def _to_admin_shipment(row: dict) -> ShipmentAdmin:
    return ShipmentAdmin(
        **_to_public_shipment(row).model_dump(),
        cargo_value_usd=row.get("cargo_value_usd"),
        temp_controlled=row.get("temp_controlled"),
        hazmat_class=row.get("hazmat_class"),
        estimated_arrival=str(row.get("estimated_arrival")) if row.get("estimated_arrival") else None,
        vessel_imo=row.get("vessel_imo"),
        vessel_mmsi=row.get("vessel_mmsi"),
        vessel_name=row.get("vessel_name"),
        vessel_size_teu=row.get("vessel_size_teu"),
        vessel_current_lat=row.get("vessel_current_lat"),
        vessel_current_lon=row.get("vessel_current_lon"),
        truck_current_lat=row.get("truck_current_lat"),
        truck_current_lon=row.get("truck_current_lon"),
        truck_speed_kmh=row.get("truck_speed_kmh"),
        truck_heading=row.get("truck_heading"),
        flight_number=row.get("flight_number"),
        airline=row.get("airline"),
        flight_current_lat=row.get("flight_current_lat"),
        flight_current_lon=row.get("flight_current_lon"),
        flight_altitude_m=row.get("flight_altitude_m"),
        flight_velocity_mps=row.get("flight_velocity_mps"),
        flight_heading=row.get("flight_heading"),
        device_id=row.get("device_id"),
    )


# ─────────────────────────────────────────────────────────────────────────────
# SEA PIPELINE
# ─────────────────────────────────────────────────────────────────────────────

async def _run_sea_pipeline(shipment_id: str, t_start: float, log) -> AssessmentResponse:

    shipment = await _resolve_shipment(shipment_id)
    log.info("sea_shipment_loaded", carrier=shipment.carrier_name, vessel=shipment.vessel_name)

    base_ml_score = predict_base_score(shipment)
    log.info("sea_ml_baseline", score=base_ml_score)

    dest_name = resolve_port_name(shipment.destination_port or "")
    _ctx_lat = shipment.vessel_current_lat or shipment.destination_lat
    _ctx_lon = shipment.vessel_current_lon or shipment.destination_lon

    (
        weather_data, disaster_data, news_data,
        vessel_data, port_ais_data, fx_data, sea_congestion_data,
    ) = await asyncio.gather(
        weather.fetch_weather(shipment.destination_lat, shipment.destination_lon),
        disasters.fetch_disasters(shipment.destination_lat, shipment.destination_lon),
        news.fetch_news(
            shipment.destination_port, dest_name,
            vessel_lat=_ctx_lat,
            vessel_lon=_ctx_lon,
        ),
        ais.get_vessel_position(
            shipment.vessel_mmsi or "0",
            shipment.destination_lat,
            shipment.destination_lon,
        ),
        ais.get_port_congestion(shipment.destination_lat, shipment.destination_lon),
        fx.fetch_fx(),
        fetch_sea_port_congestion(
            shipment.destination_lat,
            shipment.destination_lon,
            port_code=shipment.destination_port or "",
        ),
        return_exceptions=True,
    )

    weather_data       = _safe_dict(weather_data)
    disaster_data      = _safe_dict(disaster_data)
    news_data          = _safe_dict(news_data)
    vessel_data        = _safe_dict(vessel_data)
    port_ais_data      = _safe_dict(port_ais_data)
    fx_data            = _safe_dict(fx_data)
    sea_congestion_data = _safe_dict(sea_congestion_data)

    # Prefer AISStream congestion over legacy AIS port data if available
    port_congestion_level = sea_congestion_data.get("port_congestion_level", 0.0)
    port_congestion_source = sea_congestion_data.get("data_source", "mock")
    # Merge waiting_vessels for legacy compatibility
    vessels_at_anchor = sea_congestion_data.get("waiting_vessels_count") or port_ais_data.get("vessels_at_anchor", 0)
    avg_docking_wait = sea_congestion_data.get("inferred_berth_wait_h") or port_ais_data.get("avg_docking_wait_hours", 0)

    freshness = {
        "weather": weather_data.get("_source", "unknown"),
        "gdacs": disaster_data.get("_source", "unknown"),
        "gdelt": news_data.get("_source", "unknown"),
        "ais": vessel_data.get("_source", "unknown"),
        "port_congestion": sea_congestion_data.get("_source", "unknown"),
        "fx": fx_data.get("_source", "unknown"),
    }
    stale = _count_stale([weather_data, disaster_data, news_data, vessel_data, sea_congestion_data])

    # ── Build vessel position ─────────────────────────────────────────────────
    vp = None
    if shipment.vessel_current_lat is not None and shipment.vessel_current_lon is not None:
        vp = VesselPosition(
            lat=shipment.vessel_current_lat,
            lon=shipment.vessel_current_lon,
            speed_knots=getattr(shipment, "vessel_speed_knots", None),
            heading=getattr(shipment, "vessel_heading", None),
            distance_to_port_nm=getattr(shipment, "distance_to_port_nm", None),
            last_updated=datetime.now(timezone.utc).isoformat(),
            source="db_snapshot",
            fallback_reason="Using stored shipment position snapshot.",
        )
    elif vessel_data.get("lat") is not None and vessel_data.get("lon") is not None:
        vp = VesselPosition(
            lat=vessel_data["lat"],
            lon=vessel_data["lon"],
            speed_knots=vessel_data.get("speed_knots", 0),
            heading=vessel_data.get("heading"),
            distance_to_port_nm=vessel_data.get("distance_to_port_nm"),
            last_updated=vessel_data.get("last_updated", ""),
            source="ais_live",
        )

    signals = LiveSignals(
        max_wind_speed_knots=weather_data.get("max_wind_speed_knots", 0),
        wave_height_m=weather_data.get("wave_height_m", 0),
        precipitation_mm=weather_data.get("precipitation_mm", 0),
        fog_probability=weather_data.get("fog_probability", 0),
        heatwave=weather_data.get("heatwave", False),
        cyclone_proximity_km=disaster_data.get("cyclone_proximity_km", 9999),
        cyclone_category=disaster_data.get("cyclone_category", 0),
        earthquake_magnitude=disaster_data.get("earthquake_magnitude", 0),
        tsunami_warning=disaster_data.get("tsunami_warning", False),
        flood_alert=disaster_data.get("flood_alert", False),
        strike_mentions=news_data.get("strike_mentions", 0),
        port_blockade_score=news_data.get("port_blockade_score", 0),
        piracy_threat_level=news_data.get("piracy_threat_level", 0),
        war_risk_score=news_data.get("war_risk_score", 0.0),
        conflict_threat_level=news_data.get("conflict_threat_level", 0.0),
        tariff_change_flag=news_data.get("tariff_change_flag", False),
        infrastructure_damage=news_data.get("infrastructure_damage", False),
        vessels_at_anchor=vessels_at_anchor,
        avg_docking_wait_hours=avg_docking_wait,
        port_congestion_level=port_congestion_level,
        port_congestion_source=port_congestion_source,
        vessel_position=vp,
        bunker_fuel_index=fx_data.get("bunker_fuel_index", 100),
        currency_volatility=fx_data.get("currency_volatility", 0),
        stale_sources=stale,
        freshness_map=freshness,
    )

    scoring = calculate_risk(base_ml_score, signals, shipment)
    log.info("sea_scoring", final=scoring.score, level=scoring.level,
             congestion_risk=scoring.sub_scores.congestion_risk if scoring.sub_scores else 0)

    # ── Alternative port ──────────────────────────────────────────────────────
    alt_port, alt_dist = None, None
    if scoring.score >= settings.HIGH_RISK_THRESHOLD and vp:
        alt_port, alt_dist = await find_alternative_port(
            vp.lat, vp.lon,
            shipment.destination_port,
            vessel_size_teu=shipment.vessel_size_teu or 0,
        )

    # ── Sea ETA ───────────────────────────────────────────────────────────────
    sea_eta_data = {}
    if vp and shipment.destination_lat is not None and shipment.destination_lon is not None:
        from app.services.scoring import calculate_sea_eta
        sea_eta_data = calculate_sea_eta(
            current_lat=vp.lat,
            current_lon=vp.lon,
            dest_lat=shipment.destination_lat,
            dest_lon=shipment.destination_lon,
            vessel_speed_knots=vp.speed_knots,
            port_blockade_score=signals.port_blockade_score,
            vessels_at_anchor=signals.vessels_at_anchor,
            avg_docking_wait_hours=signals.avg_docking_wait_hours,
            cyclone_proximity_km=signals.cyclone_proximity_km,
            cyclone_category=signals.cyclone_category,
        )

    sea_visual_route = {}
    if vp and shipment.destination_lat is not None and shipment.destination_lon is not None:
        sea_visual_route = await build_sea_visual_routes(
            origin_lat=vp.lat,
            origin_lon=vp.lon,
            dest_lat=shipment.destination_lat,
            dest_lon=shipment.destination_lon,
            alt_port_name=alt_port,
        )

    llm_out = await synthesize(shipment, signals, scoring, alt_port=alt_port, alt_dist=alt_dist)
    latency_ms = round((time.monotonic() - t_start) * 1000)
    log.info("sea_complete", latency_ms=latency_ms)

    ss = scoring.sub_scores

    return AssessmentResponse(
        shipment_id=shipment_id,
        timestamp=datetime.now(timezone.utc).isoformat(),
        transport_mode="sea",
        final_risk_score=scoring.score,
        risk_level=scoring.level,
        score_confidence=scoring.confidence,
        base_ml_score=base_ml_score,
        weather_risk=ss.weather_risk if ss else 0.0,
        news_risk=ss.news_risk if ss else 0.0,
        disaster_risk=ss.disaster_risk if ss else 0.0,
        congestion_risk=ss.congestion_risk if ss else 0.0,
        route_risk=ss.route_risk if ss else 0.0,
        primary_issue=llm_out.get("primary_issue", ""),
        root_cause=llm_out.get("root_cause", ""),
        identified_risks=llm_out.get("identified_risks", []),
        proactive_mitigation_strategies=llm_out.get("proactive_mitigation_strategies", []),
        alternative_port=alt_port,
        alternative_port_distance_nm=alt_dist,
        route_points=sea_visual_route.get("route_points"),
        reroute_route_points=sea_visual_route.get("reroute_route_points"),
        rerouting_active=sea_visual_route.get("rerouting_active"),
        rerouting_label=sea_visual_route.get("rerouting_label"),
        vessel_position=vp.model_dump() if vp else None,
        sea_remaining_distance_nm=sea_eta_data.get("remaining_distance_nm"),
        sea_estimated_arrival_hours=sea_eta_data.get("estimated_arrival_hours"),
        sea_estimated_arrival_formatted=sea_eta_data.get("estimated_arrival_formatted"),
        sea_delay_buffer_hours=sea_eta_data.get("delay_buffer_hours"),
        signals_summary={
            "wind_kn": signals.max_wind_speed_knots,
            "wave_m": signals.wave_height_m,
            "cyclone_cat": signals.cyclone_category,
            "cyclone_km": signals.cyclone_proximity_km,
            "strike_mentions": signals.strike_mentions,
            "vessels_at_anchor": signals.vessels_at_anchor,
            "port_congestion_level": round(port_congestion_level, 2),
            "port_congestion_source": port_congestion_source,
            "war_risk_score": signals.war_risk_score,
            "conflict_threat_level": signals.conflict_threat_level,
            "piracy_threat_level": signals.piracy_threat_level,
            "score_adjustments": scoring.adjustments,
        },
        mode_risk_breakdown={
            "mode": "sea",
            "base_ml_score": base_ml_score,
            "final_score": scoring.score,
            "sub_scores": ss.model_dump() if ss else {},
            "top_adjustments": scoring.adjustments[:5],
            "vessel_at_anchor": signals.vessels_at_anchor,
            "cyclone_threat": signals.cyclone_category > 0,
            "congestion_source": port_congestion_source,
        },
        data_freshness=freshness,
        data_sources_used=_collect_data_sources(freshness),
        pipeline_latency_ms=latency_ms,
    )


# ─────────────────────────────────────────────────────────────────────────────
# ROAD PIPELINE
# ─────────────────────────────────────────────────────────────────────────────

async def _run_road_pipeline(shipment_id: str, t_start: float, log) -> AssessmentResponse:
    shipment = await _resolve_shipment(shipment_id)
    origin_name = resolve_port_name(shipment.origin_port) or shipment.origin_port or "Origin"
    dest_name = resolve_port_name(shipment.destination_port) or shipment.destination_port or "Destination"
    log.info("road_shipment_loaded", carrier=shipment.carrier_name)

    base_ml_score = predict_base_score(shipment)

    (
        congestion_data,
        road_events_data,
        road_weather_data,
        gps_data,
    ) = await asyncio.gather(
        fetch_road_congestion(
            origin_name,
            dest_name,
            shipment.origin_lat or 0.0,
            shipment.origin_lon or 0.0,
            shipment.destination_lat or 0.0,
            shipment.destination_lon or 0.0,
        ),
        fetch_road_events(origin_name, dest_name),
        fetch_road_weather(
            shipment.destination_lat or 0.0,
            shipment.destination_lon or 0.0,
        ),
        get_truck_position(shipment),
        return_exceptions=True,
    )

    congestion_data = _safe_dict(congestion_data)
    road_events_data = _safe_dict(road_events_data)
    road_weather_data = _safe_dict(road_weather_data)
    gps_data = _safe_dict(gps_data)

    closure_detected = road_events_data.get("road_closure_detected", False)

    route_data = await _safe_route(
        shipment.origin_lat or shipment.destination_lat or 0.0,
        shipment.origin_lon or shipment.destination_lon or 0.0,
        shipment.destination_lat or 0.0,
        shipment.destination_lon or 0.0,
        closure_detected=closure_detected,
    )

    freshness = {
        "congestion": congestion_data.get("_source", "unknown"),
        "road_events": road_events_data.get("_source", "unknown"),
        "weather": road_weather_data.get("_source", "unknown"),
        "gps": gps_data.get("_source", "unknown"),
        "routing": route_data.get("_source", "unknown"),
    }
    stale = _count_stale([congestion_data, road_events_data, road_weather_data])

    tp = _build_truck_position(shipment, gps_data)

    signals = RoadSignals(
        traffic_congestion_level=congestion_data.get("traffic_congestion_level", 0),
        congestion_delay_hours=congestion_data.get("congestion_delay_hours", 0),
        traffic_risk_score=congestion_data.get("traffic_risk_score", 0),
        travel_time_ratio=congestion_data.get("travel_time_ratio", 1.0),
        incident_count=congestion_data.get("incident_count", 0),
        congestion_data_source=congestion_data.get("data_source", "mock"),
        road_closure_detected=closure_detected,
        road_block_risk_score=road_events_data.get("road_block_risk_score", 0),
        closure_mentions=road_events_data.get("closure_mentions", 0),
        accident_mentions=road_events_data.get("accident_mentions", 0),
        accident_risk_score=road_events_data.get("accident_risk_score", 0),
        max_wind_speed_kmh=road_weather_data.get("max_wind_speed_kmh", 0),
        precipitation_mm=road_weather_data.get("precipitation_mm", 0),
        fog_probability=road_weather_data.get("fog_probability", 0),
        ice_risk=road_weather_data.get("ice_risk", False),
        heatwave=road_weather_data.get("heatwave", False),
        truck_position=tp,
        stale_sources=stale,
        freshness_map=freshness,
    )

    sim_result = await apply_road_simulation(shipment, signals, route_data)

    tp = signals.truck_position
    rerouting_label = sim_result.get("rerouting_label")
    rerouting_active = sim_result.get("rerouting_active", False)
    support_agencies = sim_result.get("support_agencies", [])
    congestion_percent = sim_result.get("congestion_percent")
    incident_type = sim_result.get("incident_type")

    scoring = calculate_road_risk(base_ml_score, signals, shipment)
    log.info(
        "road_scoring",
        final=scoring.score,
        level=scoring.level,
        congestion_source=congestion_data.get("data_source"),
    )

    route_distance_km = route_data.get("route_distance_km")
    estimated_travel_time = route_data.get("estimated_travel_time")
    alternate_route_note = route_data.get("alternate_route_note")

    road_eta_data = {}
    if tp and shipment.destination_lat is not None and shipment.destination_lon is not None:
        from app.services.road_routing import get_road_route_from_current

        road_eta_data = await get_road_route_from_current(
            current_lat=tp.lat,
            current_lon=tp.lon,
            dest_lat=shipment.destination_lat,
            dest_lon=shipment.destination_lon,
            traffic_congestion_level=signals.traffic_congestion_level,
            congestion_delay_hours=signals.congestion_delay_hours,
            accident_mentions=signals.accident_mentions,
            road_closure_detected=signals.road_closure_detected,
        )

    llm_out = await synthesize(
        shipment,
        signals,
        scoring,
        route_distance_km=route_distance_km,
        estimated_travel_time=estimated_travel_time,
        alternate_route_note=alternate_route_note,
        rerouting_label=rerouting_label,
    )

    if incident_type == "high_congestion":
        llm_out["primary_issue"] = "Severe road congestion is affecting the original route"
        llm_out["root_cause"] = (
            f"Mock road simulation for {shipment_id} forced congestion above 70%, "
            f"which requires route switching to protect ETA."
        )
        llm_out["identified_risks"] = list(
            dict.fromkeys(
                [
                    f"Congestion operating at {congestion_percent}%" if congestion_percent else "Severe congestion",
                    "Extended idle time on the original corridor",
                    "ETA breach risk if reroute is not activated",
                ]
            )
        )
        llm_out["proactive_mitigation_strategies"] = list(
            dict.fromkeys(
                [
                    f"[IMMEDIATE] {rerouting_label}" if rerouting_label else "[IMMEDIATE] Activate alternate route",
                    "[URGENT] Inform consignee and warehouse team about revised ETA",
                    "[MONITOR] Track traffic recovery on the original route every 15 minutes",
                ]
            )
        )

    elif incident_type == "accident":
        agency_lines = [
            f"[IMMEDIATE] Contact {a.get('agency_name')} — {a.get('contact_number')}"
            for a in support_agencies[:3]
            if a.get("agency_name") and a.get("contact_number")
        ]
        llm_out["primary_issue"] = "Accident reported near the truck's current location"
        llm_out["root_cause"] = (
            "The RD002 mock incident engine triggered an accident event, requiring immediate roadside support coordination."
        )
        llm_out["identified_risks"] = [
            "Truck stoppage near incident zone",
            "Delay risk due to emergency response activity",
            "Cargo handoff / transshipment may be required",
        ]
        llm_out["proactive_mitigation_strategies"] = list(
            dict.fromkeys(
                agency_lines
                + [
                    "[URGENT] Coordinate alternate truck handoff if the original vehicle cannot continue",
                    "[MONITOR] Keep consignee updated until movement resumes",
                ]
            )
        )

    elif incident_type == "police_arrest_driver":
        agency_lines = [
            f"[IMMEDIATE] Contact {a.get('agency_name')} — {a.get('contact_number')}"
            for a in support_agencies[:3]
            if a.get("agency_name") and a.get("contact_number")
        ]
        llm_out["primary_issue"] = "Police hold / driver arrest is blocking the shipment"
        llm_out["root_cause"] = (
            "The RD002 mock incident engine triggered a police driver-hold scenario, requiring immediate operational intervention."
        )
        llm_out["identified_risks"] = [
            "Shipment movement halted by driver unavailability",
            "Documentation / authority coordination required",
            "Transshipment risk if a replacement driver is needed",
        ]
        llm_out["proactive_mitigation_strategies"] = list(
            dict.fromkeys(
                agency_lines
                + [
                    "[URGENT] Dispatch replacement driver or standby vehicle",
                    "[URGENT] Coordinate with legal / police liaison before cargo handoff",
                    "[MONITOR] Update consignee every 30 minutes until the route is restored",
                ]
            )
        )

    latency_ms = round((time.monotonic() - t_start) * 1000)
    log.info("road_complete", latency_ms=latency_ms)

    ss = scoring.sub_scores
    agency_contacts_summary = [
        f"{a.get('agency_name')}: {a.get('contact_number')}"
        for a in support_agencies[:3]
        if a.get("agency_name") and a.get("contact_number")
    ]

    return AssessmentResponse(
        shipment_id=shipment_id,
        timestamp=datetime.now(timezone.utc).isoformat(),
        transport_mode="road",
        final_risk_score=scoring.score,
        risk_level=scoring.level,
        score_confidence=scoring.confidence,
        base_ml_score=base_ml_score,
        weather_risk=ss.weather_risk if ss else 0.0,
        news_risk=ss.news_risk if ss else 0.0,
        disaster_risk=0.0,
        congestion_risk=ss.congestion_risk if ss else 0.0,
        route_risk=ss.route_risk if ss else 0.0,
        primary_issue=llm_out.get("primary_issue", ""),
        root_cause=llm_out.get("root_cause", ""),
        identified_risks=llm_out.get("identified_risks", []),
        proactive_mitigation_strategies=llm_out.get("proactive_mitigation_strategies", []),
        truck_position=tp.model_dump() if tp else None,
        route_distance_km=route_distance_km,
        estimated_travel_time=estimated_travel_time,
        alternate_route_note=alternate_route_note,
        rerouting_label=rerouting_label,
        rerouting_active=rerouting_active,
        incident_type=incident_type,
        road_support_agencies=support_agencies,
        road_remaining_distance_km=road_eta_data.get("remaining_distance_km"),
        road_estimated_arrival_hours=road_eta_data.get("estimated_arrival_hours"),
        road_estimated_arrival_formatted=road_eta_data.get("estimated_arrival_formatted"),
        road_delay_buffer_hours=road_eta_data.get("delay_buffer_hours"),
        signals_summary={
            "traffic_congestion": signals.traffic_congestion_level,
            "congestion_percent": congestion_percent if congestion_percent is not None else round(signals.traffic_congestion_level * 100),
            "travel_time_ratio": signals.travel_time_ratio,
            "incident_count": signals.incident_count,
            "congestion_delay_h": signals.congestion_delay_hours,
            "congestion_source": signals.congestion_data_source,
            "road_closure": signals.road_closure_detected,
            "accident_mentions": signals.accident_mentions,
            "fog_probability": signals.fog_probability,
            "ice_risk": signals.ice_risk,
            "incident_type": incident_type,
            "reroute_required": signals.reroute_required,
            "nearby_agency_count": signals.nearby_agency_count,
            "agency_contacts_summary": agency_contacts_summary,
            "score_adjustments": scoring.adjustments,
        },
        mode_risk_breakdown={
            "mode": "road",
            "base_ml_score": base_ml_score,
            "final_score": scoring.score,
            "sub_scores": ss.model_dump() if ss else {},
            "travel_time_ratio": signals.travel_time_ratio,
            "incident_count": signals.incident_count,
            "top_adjustments": scoring.adjustments[:5],
            "congestion_source": signals.congestion_data_source,
        },
        data_freshness=freshness,
        data_sources_used=_collect_data_sources(freshness),
        pipeline_latency_ms=latency_ms,
    )


# ─────────────────────────────────────────────────────────────────────────────
# AIR PIPELINE
# ─────────────────────────────────────────────────────────────────────────────

async def _run_air_pipeline(shipment_id: str, t_start: float, log) -> AssessmentResponse:

    shipment = await _resolve_shipment(shipment_id)
    log.info("air_shipment_loaded", flight=shipment.flight_number, airline=shipment.airline)

    base_ml_score = predict_base_score(shipment)
    log.info("air_ml_baseline", score=base_ml_score)

    dest_airport = shipment.destination_airport or ""
    airport_name = resolve_port_name(dest_airport) or dest_airport

    # STEP 1: fetch flight ops, live position, airport congestion first
    (
        flight_ops_data,
        flight_pos_data,
        airport_congestion_data,
    ) = await asyncio.gather(
        fetch_flight_signals(
            shipment.flight_number or "UNKNOWN",
            shipment.origin_airport or "",
            dest_airport,
            shipment.destination_lat or 0.0,
            shipment.destination_lon or 0.0,
        ),
        get_flight_position(
            shipment.flight_number or "UNKNOWN",
            shipment.destination_lat or 0.0,
            shipment.destination_lon or 0.0,
        ),
        fetch_airport_congestion(
            icao_code=dest_airport,
            airport_name=airport_name,
        ),
        return_exceptions=True,
    )

    flight_ops_data         = _safe_dict(flight_ops_data)
    flight_pos_data         = _safe_dict(flight_pos_data)
    airport_congestion_data = _safe_dict(airport_congestion_data)

    fp = _build_flight_position(shipment, flight_pos_data)

    # STEP 2: use current flight coordinates if available, else destination coordinates
    ref_lat = (
        fp.lat
        if fp and fp.lat is not None
        else (shipment.destination_lat or 0.0)
    )
    ref_lon = (
        fp.lon
        if fp and fp.lon is not None
        else (shipment.destination_lon or 0.0)
    )

    coord_source = "flight_current_position" if fp and fp.lat is not None and fp.lon is not None else "destination_fallback"

    # STEP 3: fetch weather + GDACS + GDELT using current/fallback coordinates
    (
        weather_data,
        disaster_data,
        news_data,
    ) = await asyncio.gather(
        weather.fetch_weather(ref_lat, ref_lon),
        disasters.fetch_disasters(ref_lat, ref_lon),
        news.fetch_news(
            dest_airport,
            airport_name,
            vessel_lat=ref_lat,
            vessel_lon=ref_lon,
        ),
        return_exceptions=True,
    )

    weather_data  = _safe_dict(weather_data)
    disaster_data = _safe_dict(disaster_data)
    news_data     = _safe_dict(news_data)

    # FAA / airport congestion
    faa_congestion_level = airport_congestion_data.get("airport_congestion_level", 0)
    faa_dep_delay        = airport_congestion_data.get("departure_delay_avg_min", 0)
    faa_ground_stop      = airport_congestion_data.get("ground_stop_active", False)
    faa_gdp              = airport_congestion_data.get("gdp_active", False)
    faa_reason           = airport_congestion_data.get("nas_reason", "")
    faa_source           = airport_congestion_data.get("data_source", "mock")

    final_congestion = max(
        faa_congestion_level,
        flight_ops_data.get("airport_congestion_level", 0),
    )
    final_ground_stop = faa_ground_stop or flight_ops_data.get("ground_stop_active", False)

    freshness = {
        "flight_ops": flight_ops_data.get("_source", "unknown"),
        "flight_pos": flight_pos_data.get("_source", "unknown"),
        "airport_congestion": airport_congestion_data.get("_source", "unknown"),
        "weather": weather_data.get("_source", "unknown"),
        "disasters": disaster_data.get("_source", "unknown"),
        "news": news_data.get("_source", "unknown"),
    }
    stale = _count_stale([
        flight_ops_data,
        flight_pos_data,
        airport_congestion_data,
        weather_data,
        disaster_data,
        news_data,
    ])

    wind_kmh = weather_data.get("max_wind_speed_knots", 0) * 1.852

    signals = FlightSignals(
        max_wind_speed_kmh=wind_kmh,
        precipitation_mm=weather_data.get("precipitation_mm", 0),
        fog_probability=weather_data.get("fog_probability", 0),
        thunderstorm_risk=weather_data.get("precipitation_mm", 0) > 20,
        heatwave=weather_data.get("heatwave", False),

        departure_delay_minutes=flight_ops_data.get("departure_delay_minutes", 0),
        arrival_delay_minutes=flight_ops_data.get("arrival_delay_minutes", 0),
        airport_congestion_level=final_congestion,
        congestion_departure_delay_min=faa_dep_delay,
        ground_stop_active=final_ground_stop,
        gdp_active=faa_gdp,
        nas_reason=faa_reason,
        congestion_data_source=faa_source,

        turbulence_risk_level=flight_ops_data.get("turbulence_risk_level", 0),
        volcanic_ash_warning=flight_ops_data.get("volcanic_ash_warning", False),
        airspace_restriction=flight_ops_data.get("airspace_restriction", False),

        strike_mentions=(
            flight_ops_data.get("strike_mentions", 0)
            + news_data.get("strike_mentions", 0)
        ),
        security_incident_mentions=flight_ops_data.get("security_incident_mentions", 0),
        customs_delay_risk=flight_ops_data.get("customs_delay_risk", 0),

        # GDACS from current coordinates
        cyclone_proximity_km=disaster_data.get("cyclone_proximity_km", 9999),
        cyclone_category=disaster_data.get("cyclone_category", 0),
        earthquake_magnitude=disaster_data.get("earthquake_magnitude", 0),
        tsunami_warning=disaster_data.get("tsunami_warning", False),
        flood_alert=disaster_data.get("flood_alert", False),

        cargo_hold_temperature_ok=True,
        flight_position=fp,
        stale_sources=stale,
        freshness_map=freshness,
    )

    scoring = calculate_flight_risk(base_ml_score, signals, shipment)
    log.info(
        "air_scoring",
        final=scoring.score,
        level=scoring.level,
        faa_source=faa_source,
        congestion=final_congestion,
        weather_ref_lat=ref_lat,
        weather_ref_lon=ref_lon,
        coord_source=coord_source,
    )

    air_eta_data = {}
    if fp and shipment.destination_lat is not None and shipment.destination_lon is not None:
        from app.services.flight_scorer import calculate_flight_eta
        air_eta_data = calculate_flight_eta(
            current_lat=fp.lat,
            current_lon=fp.lon,
            dest_lat=shipment.destination_lat,
            dest_lon=shipment.destination_lon,
            velocity_mps=fp.velocity_mps,
            departure_delay_minutes=int(signals.departure_delay_minutes),
            arrival_delay_minutes=int(signals.arrival_delay_minutes),
            airport_congestion_level=signals.airport_congestion_level,
            ground_stop_active=signals.ground_stop_active,
        )

    llm_out = await synthesize(shipment, signals, scoring)
    latency_ms = round((time.monotonic() - t_start) * 1000)
    log.info("air_complete", latency_ms=latency_ms)

    ss = scoring.sub_scores

    return AssessmentResponse(
        shipment_id=shipment_id,
        timestamp=datetime.now(timezone.utc).isoformat(),
        transport_mode="air",
        final_risk_score=scoring.score,
        risk_level=scoring.level,
        score_confidence=scoring.confidence,
        base_ml_score=base_ml_score,
        weather_risk=ss.weather_risk if ss else 0.0,
        news_risk=ss.news_risk if ss else 0.0,
        disaster_risk=ss.disaster_risk if ss else 0.0,
        congestion_risk=ss.congestion_risk if ss else 0.0,
        route_risk=ss.route_risk if ss else 0.0,
        primary_issue=llm_out.get("primary_issue", ""),
        root_cause=llm_out.get("root_cause", ""),
        identified_risks=llm_out.get("identified_risks", []),
        proactive_mitigation_strategies=llm_out.get("proactive_mitigation_strategies", []),
        flight_position=fp.model_dump() if fp else None,
        air_remaining_distance_km=air_eta_data.get("remaining_distance_km"),
        air_estimated_arrival_hours=air_eta_data.get("estimated_arrival_hours"),
        air_estimated_arrival_formatted=air_eta_data.get("estimated_arrival_formatted"),
        air_delay_buffer_hours=air_eta_data.get("delay_buffer_hours"),
        signals_summary={
            "departure_delay_min": signals.departure_delay_minutes,
            "arrival_delay_min": signals.arrival_delay_minutes,
            "airport_congestion": round(final_congestion, 2),
            "faa_dep_delay_min": faa_dep_delay,
            "ground_stop": signals.ground_stop_active,
            "gdp_active": signals.gdp_active,
            "nas_reason": faa_reason,
            "congestion_source": faa_source,
            "turbulence_risk": signals.turbulence_risk_level,
            "fog_probability": signals.fog_probability,
            "thunderstorm": signals.thunderstorm_risk,
            "strike_mentions": signals.strike_mentions,
            "cyclone_km": signals.cyclone_proximity_km,
            "cyclone_category": signals.cyclone_category,
            "earthquake_magnitude": signals.earthquake_magnitude,
            "tsunami_warning": signals.tsunami_warning,
            "flood_alert": signals.flood_alert,
            "news_coord_source": coord_source,
            "news_ref_lat": ref_lat,
            "news_ref_lon": ref_lon,
            "score_adjustments": scoring.adjustments,
        },
        mode_risk_breakdown={
            "mode": "air",
            "base_ml_score": base_ml_score,
            "final_score": scoring.score,
            "sub_scores": ss.model_dump() if ss else {},
            "top_adjustments": scoring.adjustments[:5],
            "ground_stop": signals.ground_stop_active,
            "gdp_active": signals.gdp_active,
            "major_delay": signals.departure_delay_minutes > 60,
            "congestion_source": faa_source,
            "coord_source": coord_source,
        },
        data_freshness=freshness,
        data_sources_used=_collect_data_sources(freshness),
        pipeline_latency_ms=latency_ms,
    )


# ─────────────────────────────────────────────────────────────────────────────
# Position builders (shared helpers)
# ─────────────────────────────────────────────────────────────────────────────

def _build_truck_position(shipment, gps_data: dict) -> TruckPosition | None:
    if (getattr(shipment, "truck_current_lat", None) is not None
            and getattr(shipment, "truck_current_lon", None) is not None):
        return TruckPosition(
            lat=shipment.truck_current_lat,
            lon=shipment.truck_current_lon,
            speed_kmh=getattr(shipment, "truck_speed_kmh", None),
            heading=getattr(shipment, "truck_heading", None),
            distance_to_dest_km=getattr(shipment, "distance_to_dest_km", None),
            estimated_arrival=getattr(shipment, "estimated_arrival", None),
            last_updated=datetime.now(timezone.utc).isoformat(),
            source="db_snapshot",
        )
    if gps_data and gps_data.get("lat") is not None and gps_data.get("lon") is not None:
        return TruckPosition(
            lat=gps_data["lat"],
            lon=gps_data["lon"],
            speed_kmh=gps_data.get("speed_kmh", 0),
            heading=gps_data.get("heading"),
            distance_to_dest_km=gps_data.get("distance_to_dest_km"),
            estimated_arrival=gps_data.get("estimated_arrival"),
            last_updated=datetime.now(timezone.utc).isoformat(),
            source=gps_data.get("_source", "estimated"),
        )
    return None


def _build_flight_position(shipment, flight_pos_data: dict) -> FlightPosition | None:
    if (getattr(shipment, "flight_current_lat", None) is not None
            and getattr(shipment, "flight_current_lon", None) is not None):
        return FlightPosition(
            lat=shipment.flight_current_lat,
            lon=shipment.flight_current_lon,
            altitude_m=getattr(shipment, "flight_altitude_m", None),
            velocity_mps=getattr(shipment, "flight_velocity_mps", None),
            heading=getattr(shipment, "flight_heading", None),
            last_updated=datetime.now(timezone.utc).isoformat(),
            source="db_snapshot",
            fallback_reason="Using stored shipment position snapshot.",
        )
    if flight_pos_data and flight_pos_data.get("lat") is not None and flight_pos_data.get("lon") is not None:
        return FlightPosition(
            lat=flight_pos_data["lat"],
            lon=flight_pos_data["lon"],
            altitude_m=flight_pos_data.get("altitude_m"),
            velocity_mps=flight_pos_data.get("velocity_mps"),
            heading=flight_pos_data.get("heading"),
            last_updated=flight_pos_data.get("last_updated", ""),
            source=flight_pos_data.get("_source"),
            fallback_reason=flight_pos_data.get("fallback_reason"),
        )
    return None


async def _safe_route(
    origin_lat: float, origin_lon: float,
    dest_lat: float, dest_lon: float,
    closure_detected: bool = False,
    high_congestion: bool = False,
) -> dict:
    try:
        result = await get_road_route(
            origin_lat,
            origin_lon,
            dest_lat,
            dest_lon,
            closure_detected=closure_detected,
            high_congestion=high_congestion,
        )
        return result if isinstance(result, dict) else {}
    except Exception:
        return {}


# ─────────────────────────────────────────────────────────────────────────────
# PUBLIC ENDPOINTS
# ─────────────────────────────────────────────────────────────────────────────

@router.post("/assess", response_model=AssessmentResponse)
async def assess_shipment(
    request: AssessmentRequest,
    _user: CurrentUser = Depends(require_authenticated_user),
) -> AssessmentResponse:
    t_start = time.monotonic()
    mode = (request.transport_mode or "sea").lower().strip()
    log = logger.bind(query=request.query[:80], mode=mode)

    parsed = parser.parse_request(request.query, override_id=request.shipment_id)
    shipment_id = parsed.shipment_id or request.shipment_id

    if not shipment_id:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "MISSING_SHIPMENT_ID",
                "detail": (
                    "No shipment ID was provided or detected in your query. "
                    "Include '#<ID>' in your query or pass shipment_id explicitly."
                ),
                "suggestion": "Example: 'Assess risk for shipment #H2001'",
            },
        )

    log = log.bind(shipment_id=shipment_id)

    try:
        if mode == "road":
            return await _run_road_pipeline(shipment_id, t_start, log)
        elif mode == "air":
            return await _run_air_pipeline(shipment_id, t_start, log)
        else:
            return await _run_sea_pipeline(shipment_id, t_start, log)

    except ShipmentNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail={
                "error": "SHIPMENT_NOT_FOUND",
                "detail": str(exc),
                "shipment_id": exc.shipment_id,
                "suggestion": "Use GET /shipments to list available shipment IDs.",
            },
        ) from exc

    except DatabaseUnavailableError as exc:
        raise HTTPException(
            status_code=503,
            detail={
                "error": "DATABASE_UNAVAILABLE",
                "detail": str(exc),
                "suggestion": "Check SUPABASE_URL and SUPABASE_KEY in your environment.",
            },
        ) from exc


@router.post("/shipments")
async def create_shipment(
    payload: ShipmentCreateRequest,
    _user: CurrentUser = Depends(require_admin),
):
    if not database.is_db_connected():
        raise HTTPException(
            status_code=503,
            detail={"error": "DATABASE_UNAVAILABLE", "detail": "Supabase connection is not configured."},
        )

    created = await database.create_shipment(payload)
    if not created:
        raise HTTPException(
            status_code=500,
            detail={"error": "SHIPMENT_CREATE_FAILED", "detail": "Unable to create shipment in Supabase."},
        )
    return {"shipment": created, "message": "Shipment saved successfully."}


@router.get("/shipments")
async def list_shipments(
    user: CurrentUser = Depends(require_authenticated_user),
):
    if not database.is_db_connected():
        raise HTTPException(
            status_code=503,
            detail={"error": "DATABASE_UNAVAILABLE", "detail": "Supabase connection is not configured."},
        )

    shipments = await database.list_shipments()
    is_admin = (user.role or "").lower() == "admin"

    if is_admin:
        safe_rows = [_to_admin_shipment(row).model_dump() for row in shipments]
    else:
        safe_rows = [_to_public_shipment(row).model_dump() for row in shipments]

    return {"shipments": safe_rows, "count": len(safe_rows)}


@router.get("/health", response_model=HealthResponse)
async def health():
    return HealthResponse(
        status="ok",
        ml_model_loaded=is_model_loaded(),
        cache_connected=is_cache_connected(),
        db_connected=database.is_db_connected(),
    )