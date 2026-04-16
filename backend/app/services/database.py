"""
Database service — Supabase ONLY.
"""

import hashlib
import json
import logging
import math
import uuid
from datetime import datetime, timezone
from typing import Optional
import math
from typing import Any

from app.config import get_settings
from app.models.schemas import CargoType, ShipmentCreateRequest, ShipmentData, ShipmentSensitiveUpsertRequest

logger = logging.getLogger(__name__)
settings = get_settings()

_supabase = None


def _get_supabase():
    global _supabase
    if _supabase is not None:
        return _supabase

    url = settings.SUPABASE_URL
    key = settings.supabase_admin_key
    if not url or not key:
        logger.warning("SUPABASE_URL or Supabase key not configured — database unavailable.")
        return None

    try:
        from supabase import create_client
        _supabase = create_client(url, key)
        logger.info("Supabase client initialised.")
    except Exception as exc:
        logger.error("Failed to initialise Supabase client: %s", exc)

    return _supabase

def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1))
        * math.cos(math.radians(lat2))
        * math.sin(dlon / 2) ** 2
    )
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))



def _stable_request_hash(payload: dict) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _normalize_row(raw: dict) -> dict:
    raw = dict(raw)

    try:
        raw["cargo_type"] = CargoType(raw.get("cargo_type") or CargoType.GENERAL)
    except ValueError:
        raw["cargo_type"] = CargoType.GENERAL

    optional_strings = [
        "vessel_imo", "vessel_mmsi", "vessel_name",
        "flight_number", "airline", "origin_airport", "destination_airport",
        "origin_port", "destination_port", "hazmat_class", "carrier_name", "device_id",
    ]
    for field in optional_strings:
        raw.setdefault(field, None)

    optional_numbers = [
        "vessel_size_teu", "origin_lat", "origin_lon", "destination_lat", "destination_lon",
        "vessel_current_lat", "vessel_current_lon", "vessel_speed_knots", "vessel_heading", "distance_to_port_nm",
        "truck_current_lat", "truck_current_lon", "truck_speed_kmh", "truck_heading", "distance_to_dest_km",
        "flight_current_lat", "flight_current_lon", "flight_altitude_m", "flight_velocity_mps", "flight_heading",
    ]
    for field in optional_numbers:
        raw.setdefault(field, None)

    raw.setdefault("temp_controlled", False)
    raw.setdefault("carrier_reliability_index", 0.75)
    raw.setdefault("historical_avg_transit_days", 0)
    raw.setdefault("route_delay_p95", 0.0)
    raw.setdefault("cargo_value_usd", 0)
    raw.setdefault("estimated_arrival", None)

    raw.pop("created_at", None)
    raw.pop("updated_at", None)
    return raw


def _prepare_insert_row(payload: ShipmentCreateRequest) -> dict:
    row = payload.model_dump(mode="json", exclude_none=True)
    row["transport_mode"] = payload.transport_mode.value if hasattr(payload.transport_mode, "value") else str(payload.transport_mode)
    row["cargo_type"] = payload.cargo_type.value if hasattr(payload.cargo_type, "value") else str(payload.cargo_type)
    return row


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


async def get_shipment(shipment_id: str) -> Optional[ShipmentData]:
    client = _get_supabase()
    if client is None:
        logger.error("get_shipment called but Supabase client is not available.")
        return None

    try:
        result = client.table("shipments").select("*").eq("shipment_id", shipment_id).single().execute()
        if not result.data:
            logger.warning("Shipment '%s' not found in Supabase.", shipment_id)
            return None
        return ShipmentData(**_normalize_row(result.data))
    except Exception as exc:
        logger.error("Supabase error fetching shipment '%s': %s", shipment_id, exc)
        return None
    
async def list_road_simulation_scenarios(shipment_id: str) -> list[dict]:
    supabase = _get_supabase()
    if supabase is None:
        return []

    result = (
        supabase.table("road_simulation_scenarios")
        .select("*")
        .eq("shipment_id", shipment_id)
        .eq("is_active", True)
        .order("run_order")
        .execute()
    )
    return result.data or []


async def advance_road_simulation_state(shipment_id: str, scenario_count: int) -> int:
    supabase = _get_supabase()
    if supabase is None or scenario_count <= 0:
        return 1

    now_iso = datetime.now(timezone.utc).isoformat()

    result = (
        supabase.table("road_simulation_state")
        .select("shipment_id, run_count")
        .eq("shipment_id", shipment_id)
        .execute()
    )
    rows = result.data or []

    if rows:
        current_count = int(rows[0].get("run_count", 0))
        new_count = current_count + 1

        (
            supabase.table("road_simulation_state")
            .update(
                {
                    "run_count": new_count,
                    "updated_at": now_iso,
                }
            )
            .eq("shipment_id", shipment_id)
            .execute()
        )
    else:
        new_count = 1
        (
            supabase.table("road_simulation_state")
            .insert(
                {
                    "shipment_id": shipment_id,
                    "run_count": new_count,
                    "updated_at": now_iso,
                }
            )
            .execute()
        )

    selected_order = ((new_count - 1) % scenario_count) + 1
    return selected_order


async def list_road_support_agencies(
    shipment_id: str,
    current_lat: float | None,
    current_lon: float | None,
) -> list[dict]:
    supabase = _get_supabase()
    if supabase is None:
        return []

    result = (
        supabase.table("road_support_agencies")
        .select("*")
        .eq("shipment_id", shipment_id)
        .eq("is_active", True)
        .execute()
    )
    rows = result.data or []

    if current_lat is not None and current_lon is not None:
        for row in rows:
            lat = row.get("lat")
            lon = row.get("lon")
            if lat is not None and lon is not None:
                row["distance_km"] = round(
                    _haversine_km(current_lat, current_lon, lat, lon), 1
                )
            else:
                row["distance_km"] = None

        rows.sort(
            key=lambda item: item.get("distance_km")
            if item.get("distance_km") is not None
            else 999999
        )

    return rows[:3]


async def list_shipments() -> list[dict]:
    client = _get_supabase()
    if client is None:
        logger.error("list_shipments called but Supabase client is not available.")
        return []

    try:
        result = (
            client.table("shipments")
            .select(
                "shipment_id, transport_mode, "
                "origin_port, origin_lat, origin_lon, "
                "destination_port, destination_lat, destination_lon, "
                "destination_airport, cargo_type, carrier_name, "
                "flight_number, airline, cargo_value_usd, "
                "truck_current_lat, truck_current_lon, truck_speed_kmh, truck_heading, "
                "estimated_arrival"
            )
            .order("transport_mode")
            .order("shipment_id")
            .execute()
        )
        return result.data or []
    except Exception as exc:
        logger.error("Supabase error listing shipments: %s", exc)
        return []


async def create_shipment(payload: ShipmentCreateRequest) -> Optional[dict]:
    client = _get_supabase()
    if client is None:
        logger.error("create_shipment called but Supabase client is not available.")
        return None

    row = _prepare_insert_row(payload)
    try:
        result = client.table("shipments").upsert(row, on_conflict="shipment_id").execute()
        data = (result.data or [{}])[0]
        return data
    except Exception as exc:
        logger.error("Supabase error creating shipment '%s': %s", payload.shipment_id, exc)
        return None


async def get_shipment_sensitive_info(shipment_id: str) -> dict | None:
    supabase = _get_supabase()
    if supabase is None:
        return None

    if not settings.PII_ENCRYPTION_KEY:
        logger.warning("PII_ENCRYPTION_KEY not configured.")
        return None

    result = supabase.rpc(
        "get_shipment_sensitive_info",
        {
            "p_shipment_id": shipment_id,
            "p_key": settings.PII_ENCRYPTION_KEY,
        },
    ).execute()

    rows = result.data or []
    return rows[0] if rows else None


async def upsert_shipment_sensitive_info(payload: ShipmentSensitiveUpsertRequest) -> dict | None:
    supabase = _get_supabase()
    if supabase is None:
        return None

    if not settings.PII_ENCRYPTION_KEY:
        logger.warning("PII_ENCRYPTION_KEY not configured.")
        return None

    supabase.rpc(
        "upsert_shipment_sensitive_info",
        {
            "p_shipment_id": payload.shipment_id,
            "p_contact_name": payload.contact_name,
            "p_contact_email": payload.contact_email,
            "p_contact_phone": payload.contact_phone,
            "p_billing_address": payload.billing_address,
            "p_consignee_name": payload.consignee_name,
            "p_driver_phone": payload.driver_phone,
            "p_customer_notes": payload.customer_notes,
            "p_key": settings.PII_ENCRYPTION_KEY,
        },
    ).execute()

    return await get_shipment_sensitive_info(payload.shipment_id)


async def get_assess_job(job_id: str) -> dict | None:
    supabase = _get_supabase()
    if supabase is None:
        return None

    result = supabase.table("assess_jobs").select("*").eq("job_id", job_id).execute()
    rows = result.data or []
    return rows[0] if rows else None


async def get_idempotency_record(idempotency_key: str, endpoint: str, user_id: str | None) -> dict | None:
    supabase = _get_supabase()
    if supabase is None:
        return None

    query = (
        supabase.table("idempotency_records")
        .select("*")
        .eq("idempotency_key", idempotency_key)
        .eq("endpoint", endpoint)
    )

    if user_id:
        query = query.eq("user_id", user_id)
    else:
        query = query.is_("user_id", "null")

    result = query.execute()
    rows = result.data or []
    return rows[0] if rows else None


async def create_assess_job(
    shipment_id: str,
    requested_by: str | None,
    transport_mode: str | None,
    request_payload: dict,
    idempotency_key: str | None,
) -> dict | None:
    supabase = _get_supabase()
    if supabase is None:
        return None

    job_id = str(uuid.uuid4())
    now_iso = datetime.now(timezone.utc).isoformat()

    payload = {
        "job_id": job_id,
        "shipment_id": shipment_id,
        "requested_by": requested_by,
        "transport_mode": transport_mode,
        "status": "queued",
        "request_payload": request_payload,
        "result_json": None,
        "error_message": None,
        "idempotency_key": idempotency_key,
        "created_at": now_iso,
        "updated_at": now_iso,
    }

    result = supabase.table("assess_jobs").insert(payload).execute()
    rows = result.data or []
    return rows[0] if rows else None


async def create_idempotency_record(
    idempotency_key: str,
    endpoint: str,
    user_id: str | None,
    request_payload: dict,
    job_id: str,
) -> dict | None:
    supabase = _get_supabase()
    if supabase is None:
        return None

    now_iso = datetime.now(timezone.utc).isoformat()
    payload = {
        "idempotency_key": idempotency_key,
        "endpoint": endpoint,
        "user_id": user_id,
        "request_hash": _stable_request_hash(request_payload),
        "job_id": job_id,
        "status": "processing",
        "response_json": None,
        "created_at": now_iso,
        "updated_at": now_iso,
    }

    result = supabase.table("idempotency_records").insert(payload).execute()
    rows = result.data or []
    return rows[0] if rows else None


async def mark_assess_job_processing(job_id: str) -> dict | None:
    supabase = _get_supabase()
    if supabase is None:
        return None

    now_iso = datetime.now(timezone.utc).isoformat()
    result = (
        supabase.table("assess_jobs")
        .update({"status": "processing", "updated_at": now_iso})
        .eq("job_id", job_id)
        .execute()
    )
    rows = result.data or []
    return rows[0] if rows else None


async def mark_assess_job_completed(job_id: str, result_json: dict) -> dict | None:
    supabase = _get_supabase()
    if supabase is None:
        return None

    now_iso = datetime.now(timezone.utc).isoformat()
    result = (
        supabase.table("assess_jobs")
        .update(
            {
                "status": "completed",
                "result_json": result_json,
                "error_message": None,
                "updated_at": now_iso,
            }
        )
        .eq("job_id", job_id)
        .execute()
    )
    rows = result.data or []
    return rows[0] if rows else None


async def mark_assess_job_failed(job_id: str, error_message: str) -> dict | None:
    supabase = _get_supabase()
    if supabase is None:
        return None

    now_iso = datetime.now(timezone.utc).isoformat()
    result = (
        supabase.table("assess_jobs")
        .update({"status": "failed", "error_message": error_message, "updated_at": now_iso})
        .eq("job_id", job_id)
        .execute()
    )
    rows = result.data or []
    return rows[0] if rows else None


async def mark_idempotency_completed(job_id: str, response_json: dict) -> None:
    supabase = _get_supabase()
    if supabase is None:
        return

    now_iso = datetime.now(timezone.utc).isoformat()
    (
        supabase.table("idempotency_records")
        .update({"status": "completed", "response_json": response_json, "updated_at": now_iso})
        .eq("job_id", job_id)
        .execute()
    )


async def mark_idempotency_failed(job_id: str, response_json: dict | None = None) -> None:
    supabase = _get_supabase()
    if supabase is None:
        return

    now_iso = datetime.now(timezone.utc).isoformat()
    (
        supabase.table("idempotency_records")
        .update({"status": "failed", "response_json": response_json, "updated_at": now_iso})
        .eq("job_id", job_id)
        .execute()
    )


async def get_road_simulation_state(shipment_id: str) -> dict | None:
    supabase = _get_supabase()
    if supabase is None:
        return None

    try:
        result = (
            supabase.table("road_simulation_state")
            .select("*")
            .eq("shipment_id", shipment_id)
            .eq("enabled", True)
            .execute()
        )
        rows = result.data or []
        return rows[0] if rows else None
    except Exception as exc:
        logger.warning("road simulation state fetch failed for %s: %s", shipment_id, exc)
        return None


async def advance_road_incident_cycle(shipment_id: str) -> dict | None:
    supabase = _get_supabase()
    if supabase is None:
        return None

    current = await get_road_simulation_state(shipment_id)
    if not current:
        return None

    trigger_count = int(current.get("incident_trigger_count") or 0)
    first_incident = current.get("first_incident_type") or "accident"
    second_incident = current.get("second_incident_type") or "police"
    emitted = first_incident if trigger_count % 2 == 0 else second_incident

    now_iso = datetime.now(timezone.utc).isoformat()
    updates = {
        "incident_trigger_count": trigger_count + 1,
        "last_emitted_incident": emitted,
        "updated_at": now_iso,
    }

    try:
        result = (
            supabase.table("road_simulation_state")
            .update(updates)
            .eq("shipment_id", shipment_id)
            .execute()
        )
        rows = result.data or []
        merged = rows[0] if rows else current
        merged["current_incident_type"] = emitted
        return merged
    except Exception as exc:
        logger.warning("advance road incident cycle failed for %s: %s", shipment_id, exc)
        current["current_incident_type"] = emitted
        return current


async def get_support_agencies_for_shipment(shipment_id: str, current_lat: float | None, current_lon: float | None, limit: int = 3) -> list[dict]:
    supabase = _get_supabase()
    if supabase is None:
        return []

    try:
        map_result = (
            supabase.table("shipment_support_agency_map")
            .select("*")
            .eq("shipment_id", shipment_id)
            .order("priority_rank")
            .execute()
        )
        mappings = map_result.data or []
        if not mappings:
            return []

        agency_ids = [m.get("agency_id") for m in mappings if m.get("agency_id")]
        agency_result = (
            supabase.table("transit_support_agencies")
            .select("*")
            .in_("agency_id", agency_ids)
            .execute()
        )
        agencies = agency_result.data or []
        by_id = {a["agency_id"]: a for a in agencies}

        enriched = []
        for mapping in mappings:
            agency = dict(by_id.get(mapping.get("agency_id")) or {})
            if not agency:
                continue
            agency["priority_rank"] = mapping.get("priority_rank")
            agency["relation_type"] = mapping.get("relation_type")
            agency["recommended_use"] = mapping.get("recommended_use")

            if current_lat is not None and current_lon is not None and agency.get("lat") is not None and agency.get("lon") is not None:
                agency["distance_km"] = round(_haversine_km(current_lat, current_lon, agency["lat"], agency["lon"]), 2)
            else:
                agency["distance_km"] = None

            enriched.append(agency)

        enriched.sort(key=lambda x: ((x.get("priority_rank") or 999), (x.get("distance_km") or 999999)))
        return enriched[:limit]
    except Exception as exc:
        logger.warning("support agency lookup failed for %s: %s", shipment_id, exc)
        return []


def is_db_connected() -> bool:
    return _get_supabase() is not None
