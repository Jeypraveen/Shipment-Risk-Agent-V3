from enum import Enum
from typing import Optional, List, Any
from pydantic import BaseModel
from typing import Optional, Literal
from pydantic import BaseModel
from typing import Optional, Any
from pydantic import BaseModel, Field


class RiskLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class CargoType(str, Enum):
    PERISHABLES = "perishables"
    ELECTRONICS = "electronics"
    HAZMAT = "hazmat"
    BULK = "bulk"
    LNG = "LNG"
    AUTO_PARTS = "auto_parts"
    PHARMACEUTICALS = "pharmaceuticals"
    SEAFOOD = "seafood"
    GENERAL = "general"


class TransportMode(str, Enum):
    SEA = "sea"
    ROAD = "road"
    AIR = "air"


# ─────────────────────────────────────────────────────────────────────────────
# Core domain model — sourced EXCLUSIVELY from Supabase
# ─────────────────────────────────────────────────────────────────────────────

class ShipmentData(BaseModel):
    """
    Canonical shipment master record.
    Every field maps directly to a column in the Supabase `shipments` table.
    Extra columns from Supabase are silently ignored.
    """
    model_config = {"extra": "ignore"}
    shipment_id: str
    transport_mode: str
    cargo_type: CargoType
    cargo_value_usd: float
    temp_controlled: bool = False
    hazmat_class: Optional[str] = None
    carrier_name: Optional[str] = None

    # ── Sea fields ────────────────────────────────────────────────────────────
    vessel_imo: Optional[str] = None
    vessel_mmsi: Optional[str] = None
    vessel_name: Optional[str] = None
    vessel_size_teu: Optional[int] = None
    vessel_current_lat: Optional[float] = None
    vessel_current_lon: Optional[float] = None
    vessel_speed_knots: Optional[float] = None
    vessel_heading: Optional[float] = None
    distance_to_port_nm: Optional[float] = None

    # ── Road snapshot fields ──────────────────────────────────────────────────
    truck_current_lat: Optional[float] = None
    truck_current_lon: Optional[float] = None
    truck_speed_kmh: Optional[float] = None
    truck_heading: Optional[float] = None
    distance_to_dest_km: Optional[float] = None
    estimated_arrival: Optional[str] = None

    # ── Air snapshot fields ───────────────────────────────────────────────────
    flight_current_lat: Optional[float] = None
    flight_current_lon: Optional[float] = None
    flight_altitude_m: Optional[float] = None
    flight_velocity_mps: Optional[float] = None
    flight_heading: Optional[float] = None

    # ── Air fields ────────────────────────────────────────────────────────────
    flight_number: Optional[str] = None
    airline: Optional[str] = None
    origin_airport: Optional[str] = None
    destination_airport: Optional[str] = None

    # ── Shared location ───────────────────────────────────────────────────────
    origin_port: Optional[str] = None
    origin_lat: Optional[float] = None
    origin_lon: Optional[float] = None
    destination_port: Optional[str] = None
    destination_lat: Optional[float] = None
    destination_lon: Optional[float] = None

    # ── Reliability / history ─────────────────────────────────────────────────
    carrier_reliability_index: Optional[float] = None
    historical_avg_transit_days: Optional[float] = None
    route_delay_p95: Optional[float] = None

    


# ─────────────────────────────────────────────────────────────────────────────
# Request / Response
# ─────────────────────────────────────────────────────────────────────────────

class AssessmentRequest(BaseModel):
    query: str
    shipment_id: Optional[str] = None
    transport_mode: Optional[str] = None


class ShipmentCreateRequest(BaseModel):
    """Create/update-friendly shipment payload for UI data entry."""
    model_config = {"extra": "ignore"}

    shipment_id: str
    transport_mode: TransportMode
    cargo_type: CargoType = CargoType.GENERAL
    cargo_value_usd: float = 0
    temp_controlled: bool = False
    hazmat_class: Optional[str] = None
    carrier_name: Optional[str] = None

    vessel_imo: Optional[str] = None
    vessel_mmsi: Optional[str] = None
    vessel_name: Optional[str] = None
    vessel_size_teu: Optional[int] = None
    vessel_current_lat: Optional[float] = None
    vessel_current_lon: Optional[float] = None

    truck_current_lat: Optional[float] = None
    truck_current_lon: Optional[float] = None
    truck_speed_kmh: Optional[float] = None
    truck_heading: Optional[float] = None
    device_id: Optional[str] = None

    flight_current_lat: Optional[float] = None
    flight_current_lon: Optional[float] = None
    flight_altitude_m: Optional[float] = None
    flight_velocity_mps: Optional[float] = None
    flight_heading: Optional[float] = None
    flight_number: Optional[str] = None
    airline: Optional[str] = None
    origin_airport: Optional[str] = None
    destination_airport: Optional[str] = None

    origin_port: Optional[str] = None
    origin_lat: Optional[float] = None
    origin_lon: Optional[float] = None
    destination_port: Optional[str] = None
    destination_lat: Optional[float] = None
    destination_lon: Optional[float] = None

    carrier_reliability_index: Optional[float] = 0.75
    historical_avg_transit_days: Optional[float] = 0
    route_delay_p95: Optional[float] = 0.0
    estimated_arrival: Optional[str] = None



RoleLiteral = Literal["general_user", "admin"]


class ShipmentPublic(BaseModel):
    shipment_id: str
    transport_mode: str
    cargo_type: Optional[str] = None
    carrier_name: Optional[str] = None
    origin_port: Optional[str] = None
    destination_port: Optional[str] = None
    origin_airport: Optional[str] = None
    destination_airport: Optional[str] = None
    origin_lat: Optional[float] = None
    origin_lon: Optional[float] = None
    destination_lat: Optional[float] = None
    destination_lon: Optional[float] = None
    historical_avg_transit_days: Optional[float] = None
    route_delay_p95: Optional[float] = None
    carrier_reliability_index: Optional[float] = None


class ShipmentAdmin(ShipmentPublic):
    cargo_value_usd: Optional[float] = None
    temp_controlled: Optional[bool] = None
    hazmat_class: Optional[str] = None
    estimated_arrival: Optional[str] = None
    vessel_imo: Optional[str] = None
    vessel_mmsi: Optional[str] = None
    vessel_name: Optional[str] = None
    vessel_size_teu: Optional[int] = None
    vessel_current_lat: Optional[float] = None
    vessel_current_lon: Optional[float] = None
    truck_current_lat: Optional[float] = None
    truck_current_lon: Optional[float] = None
    truck_speed_kmh: Optional[float] = None
    truck_heading: Optional[float] = None
    flight_number: Optional[str] = None
    airline: Optional[str] = None
    flight_current_lat: Optional[float] = None
    flight_current_lon: Optional[float] = None
    flight_altitude_m: Optional[float] = None
    flight_velocity_mps: Optional[float] = None
    flight_heading: Optional[float] = None
    device_id: Optional[str] = None


class ParsedRequest(BaseModel):
    shipment_id: Optional[str] = None
    destination_port: Optional[str] = None
    arrival_date: Optional[str] = None
    cargo_hint: Optional[str] = None
    urgency: bool = False


class SubScores(BaseModel):
    """
    Transparent sub-score breakdown for all risk dimensions.
    All scores are 0–100. Present in every response for traceability.
    """
    base_ml_score: float = 0.0
    weather_risk: float = 0.0
    news_risk: float = 0.0
    disaster_risk: float = 0.0
    congestion_risk: float = 0.0
    route_risk: float = 0.0
    cargo_sensitivity: float = 0.0


class ScoringResult(BaseModel):
    score: int
    level: RiskLevel
    confidence: str
    adjustments: List[str] = []
    sub_scores: Optional[SubScores] = None





# ─────────────────────────────────────────────────────────────────────────────
# Live position models (dynamic, NOT stored in Supabase)
# ─────────────────────────────────────────────────────────────────────────────

class VesselPosition(BaseModel):
    lat: Optional[float] = None
    lon: Optional[float] = None
    speed_knots: Optional[float] = None
    heading: Optional[float] = None
    distance_to_port_nm: Optional[float] = None
    last_updated: Optional[str] = None
    source: Optional[str] = None        # "ais_live" | "db_snapshot" | "estimated"
    fallback_reason: Optional[str] = None


class TruckPosition(BaseModel):
    lat: Optional[float] = None
    lon: Optional[float] = None
    speed_kmh: Optional[float] = None
    heading: Optional[float] = None
    distance_to_dest_km: Optional[float] = None
    estimated_arrival: Optional[str] = None
    last_updated: Optional[str] = None
    source: Optional[str] = None


class FlightPosition(BaseModel):
    lat: Optional[float] = None
    lon: Optional[float] = None
    altitude_m: Optional[float] = None
    velocity_mps: Optional[float] = None
    heading: Optional[float] = None
    last_updated: Optional[str] = None
    source: Optional[str] = None
    fallback_reason: Optional[str] = None


# ─────────────────────────────────────────────────────────────────────────────
# Signal models — per mode
# ─────────────────────────────────────────────────────────────────────────────

class LiveSignals(BaseModel):
    """Sea mode signals."""
    max_wind_speed_knots: float = 0
    wave_height_m: float = 0
    precipitation_mm: float = 0
    fog_probability: float = 0
    heatwave: bool = False

    cyclone_proximity_km: float = 9999
    cyclone_category: int = 0
    earthquake_magnitude: float = 0
    tsunami_warning: bool = False
    flood_alert: bool = False

    strike_mentions: int = 0
    port_blockade_score: float = 0
    piracy_threat_level: float = 0
    tariff_change_flag: bool = False
    infrastructure_damage: bool = False

    # Port congestion (AISStream-derived)
    vessels_at_anchor: int = 0
    avg_docking_wait_hours: float = 0
    port_congestion_level: float = 0.0       # 0–1 normalized
    port_congestion_source: str = "mock"

    vessel_position: Optional[VesselPosition] = None

    # Geopolitical signals (from news service)
    war_risk_score: float = 0.0
    conflict_threat_level: float = 0.0

    bunker_fuel_index: float = 100
    currency_volatility: float = 0

    stale_sources: int = 0
    freshness_map: dict = {}


class RoadSignals(BaseModel):
    """Road mode signals."""
    traffic_congestion_level: float = 0
    congestion_delay_hours: float = 0
    traffic_risk_score: float = 0
    travel_time_ratio: float = 1.0          # actual / free-flow (TomTom/ORS)
    incident_count: int = 0                 # incidents on route (TomTom)
    congestion_data_source: str = "mock"

    road_closure_detected: bool = False
    road_block_risk_score: float = 0
    closure_mentions: int = 0

    accident_mentions: int = 0
    accident_risk_score: float = 0

    max_wind_speed_kmh: float = 0
    precipitation_mm: float = 0
    fog_probability: float = 0
    ice_risk: bool = False
    heatwave: bool = False

    truck_position: Optional[TruckPosition] = None

    stale_sources: int = 0
    freshness_map: dict = {}


class FlightSignals(BaseModel):
    """Air mode signals."""
    max_wind_speed_kmh: float = 0
    precipitation_mm: float = 0
    fog_probability: float = 0
    thunderstorm_risk: bool = False
    heatwave: bool = False

    departure_delay_minutes: float = 0
    arrival_delay_minutes: float = 0
    airport_congestion_level: float = 0
    congestion_departure_delay_min: float = 0
    ground_stop_active: bool = False
    gdp_active: bool = False
    nas_reason: str = ""
    congestion_data_source: str = "mock"

    turbulence_risk_level: float = 0
    volcanic_ash_warning: bool = False
    airspace_restriction: bool = False

    strike_mentions: int = 0
    security_incident_mentions: int = 0
    customs_delay_risk: float = 0

    # ADD THESE
    cyclone_proximity_km: float = 9999
    cyclone_category: int = 0
    earthquake_magnitude: float = 0
    tsunami_warning: bool = False
    flood_alert: bool = False

    cargo_hold_temperature_ok: bool = True

    flight_position: Optional[FlightPosition] = None

    stale_sources: int = 0
    freshness_map: dict = {}


# ─────────────────────────────────────────────────────────────────────────────
# API Response model
# ─────────────────────────────────────────────────────────────────────────────

class AssessmentResponse(BaseModel):
    """
    Final response contract sent to the frontend.
    Includes all required fields per the hackathon spec.
    """
    shipment_id: str
    transport_mode: str
    timestamp: str

    # ── Risk output ───────────────────────────────────────────────────────────
    final_risk_score: int
    risk_level: RiskLevel
    score_confidence: str
    base_ml_score: int

    rerouting_label: Optional[str] = None
    rerouting_active: Optional[bool] = None
    road_support_agencies: Optional[List[dict]] = None
    incident_type: Optional[str] = None

    # ── Sub-scores (transparent breakdown) ────────────────────────────────────
    weather_risk: float = 0.0
    news_risk: float = 0.0
    disaster_risk: float = 0.0
    congestion_risk: float = 0.0
    route_risk: float = 0.0

    # ── LLM narrative ─────────────────────────────────────────────────────────
    primary_issue: str
    root_cause: str
    identified_risks: List[str]
    proactive_mitigation_strategies: List[str]

    # ── Mode-specific live position (None if unavailable) ─────────────────────
    vessel_position: Optional[dict] = None
    truck_position: Optional[dict] = None
    flight_position: Optional[dict] = None

    # ── Signal summary for UI cards ───────────────────────────────────────────
    signals_summary: Optional[dict] = None
    mode_risk_breakdown: Optional[dict] = None

    # ── Route / logistics extras ──────────────────────────────────────────────
    alternative_port: Optional[str] = None
    alternative_port_distance_nm: Optional[float] = None
    route_distance_km: Optional[float] = None
    estimated_travel_time: Optional[str] = None
    alternate_route_note: Optional[str] = None
    route_points: Optional[List[List[float]]] = None
    reroute_route_points: Optional[List[List[float]]] = None
    rerouting_active: Optional[bool] = None
    rerouting_label: Optional[str] = None

    # ── Road mode ETA (from current position) ─────────────────────────────────
    road_remaining_distance_km: Optional[float] = None
    road_estimated_arrival_hours: Optional[float] = None
    road_estimated_arrival_formatted: Optional[str] = None
    road_delay_buffer_hours: Optional[float] = None

    # ── Sea mode ETA (from current position) ──────────────────────────────────
    sea_remaining_distance_nm: Optional[float] = None
    sea_estimated_arrival_hours: Optional[float] = None
    sea_estimated_arrival_formatted: Optional[str] = None
    sea_delay_buffer_hours: Optional[float] = None

    # ── Air mode ETA (from current position) ──────────────────────────────────
    air_remaining_distance_km: Optional[float] = None
    air_estimated_arrival_hours: Optional[float] = None
    air_estimated_arrival_formatted: Optional[str] = None
    air_delay_buffer_hours: Optional[float] = None

    # ── Meta ──────────────────────────────────────────────────────────────────
    data_freshness: Optional[dict] = None
    data_sources_used: Optional[List[str]] = None
    pipeline_latency_ms: Optional[int] = None
    parse_warning: Optional[str] = None

class RoadSupportAgency(BaseModel):
    agency_name: str
    service_type: Optional[str] = None
    contact_person: Optional[str] = None
    contact_number: Optional[str] = None
    lat: Optional[float] = None
    lon: Optional[float] = None
    distance_km: Optional[float] = None


class ErrorResponse(BaseModel):
    """Standardised error body returned for all HTTP error responses."""
    error: str
    detail: str
    shipment_id: Optional[str] = None
    suggestion: Optional[str] = None
    
class ShipmentSensitiveInfo(BaseModel):
    shipment_id: str
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    billing_address: Optional[str] = None
    consignee_name: Optional[str] = None
    driver_phone: Optional[str] = None
    customer_notes: Optional[str] = None
    updated_at: Optional[str] = None


class ShipmentSensitiveUpsertRequest(BaseModel):
    shipment_id: str
    contact_name: Optional[str] = None
    contact_email: Optional[str] = None
    contact_phone: Optional[str] = None
    billing_address: Optional[str] = None
    consignee_name: Optional[str] = None
    driver_phone: Optional[str] = None
    customer_notes: Optional[str] = None




class AsyncAssessRequest(BaseModel):
    shipment_id: str
    query: Optional[str] = None


class AssessJobResponse(BaseModel):
    job_id: str
    shipment_id: str
    status: str
    transport_mode: Optional[str] = None
    result_json: Optional[dict[str, Any]] = None
    error_message: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    idempotency_key: Optional[str] = None

class RoadSignals(BaseModel):
    """Road mode signals."""
    traffic_congestion_level: float = 0
    congestion_delay_hours: float = 0
    traffic_risk_score: float = 0
    travel_time_ratio: float = 1.0
    incident_count: int = 0
    congestion_data_source: str = "mock"

    road_closure_detected: bool = False
    road_block_risk_score: float = 0
    closure_mentions: int = 0

    accident_mentions: int = 0
    accident_risk_score: float = 0

    max_wind_speed_kmh: float = 0
    precipitation_mm: float = 0
    fog_probability: float = 0
    ice_risk: bool = False
    heatwave: bool = False

    truck_position: Optional[TruckPosition] = None

    incident_type: Optional[str] = None
    incident_title: Optional[str] = None
    incident_note: Optional[str] = None
    reroute_required: bool = False
    nearby_agency_count: int = 0

    stale_sources: int = 0
    freshness_map: dict = {}


class AsyncAssessAcceptedResponse(BaseModel):
    message: str
    job: AssessJobResponse
    reused_existing: bool = False


class HealthResponse(BaseModel):
    status: str
    ml_model_loaded: bool
    cache_connected: bool
    db_connected: bool
