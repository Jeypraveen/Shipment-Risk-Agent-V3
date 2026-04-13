"""
Database service — Supabase ONLY.

Design contract:
  - get_shipment()   → ShipmentData | None
  - list_shipments() → list[dict]
  - create_shipment() → dict | None
  - is_db_connected() → bool
"""

import logging
from typing import Optional

from app.config import get_settings
from app.models.schemas import CargoType, ShipmentCreateRequest, ShipmentData

logger = logging.getLogger(__name__)
settings = get_settings()

_supabase = None


def _get_supabase():
    global _supabase
    if _supabase is not None:
        return _supabase

    url = settings.SUPABASE_URL
    key = settings.supabase_service_role_key or settings.SUPABASE_KEY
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
                "flight_number, airline, cargo_value_usd"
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


def is_db_connected() -> bool:
    return _get_supabase() is not None
