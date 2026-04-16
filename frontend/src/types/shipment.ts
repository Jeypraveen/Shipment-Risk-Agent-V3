export interface HealthResponse {
  status: string;
  ml_model_loaded: boolean;
  cache_connected: boolean;
  db_connected: boolean;
}

export interface Shipment {
  shipment_id: string;
  transport_mode: "sea" | "road" | "air" | string;

  cargo_type?: string | null;
  carrier_name?: string | null;

  origin_port?: string | null;
  destination_port?: string | null;
  origin_airport?: string | null;
  destination_airport?: string | null;

  origin_lat?: number | null;
  origin_lon?: number | null;
  destination_lat?: number | null;
  destination_lon?: number | null;

  historical_avg_transit_days?: number | null;
  route_delay_p95?: number | null;
  carrier_reliability_index?: number | null;

  // admin-visible optional fields
  cargo_value_usd?: number | null;
  temp_controlled?: boolean | null;
  hazmat_class?: string | null;
  estimated_arrival?: string | null;

  vessel_imo?: string | null;
  vessel_mmsi?: string | null;
  vessel_name?: string | null;
  vessel_size_teu?: number | null;
  vessel_current_lat?: number | null;
  vessel_current_lon?: number | null;

  truck_current_lat?: number | null;
  truck_current_lon?: number | null;
  truck_speed_kmh?: number | null;
  truck_heading?: number | null;

  flight_number?: string | null;
  airline?: string | null;
  flight_current_lat?: number | null;
  flight_current_lon?: number | null;
  flight_altitude_m?: number | null;
  flight_velocity_mps?: number | null;
  flight_heading?: number | null;

  device_id?: string | null;
}

export interface ShipmentsResponse {
  shipments: Shipment[];
  count: number;
}

export interface Position {
  lat: number;
  lon: number;
  speed_knots?: number;
  speed_kmh?: number;
  velocity_mps?: number;
  heading?: number;
  distance_to_port_nm?: number;
  distance_to_dest_km?: number;
  estimated_arrival?: string;
  altitude_m?: number;
  last_updated?: string;
  source?: string;
  fallback_reason?: string;
}

export interface SignalsSummary {
  wind_kn?: number;
  wave_m?: number;
  cyclone_cat?: number;
  cyclone_km?: number;
  strike_mentions?: number;
  vessels_at_anchor?: number;
  war_risk_score?: number;
  conflict_threat_level?: number;
  piracy_threat_level?: number;
  score_adjustments?: string[];
  traffic_congestion?: number;
  congestion_delay_h?: number;
  road_closure?: boolean;
  accident_mentions?: number;
  fog_probability?: number;
  ice_risk?: boolean;
  departure_delay_min?: number;
  arrival_delay_min?: number;
  airport_congestion?: number;
  turbulence_risk?: number;
  ground_stop?: boolean;
  thunderstorm?: boolean;
}

export interface ModeRiskBreakdown {
  mode: string;
  base_ml_score: number;
  final_score: number;
  top_adjustments?: string[];
  vessel_at_anchor?: number;
  cyclone_threat?: boolean;
}

export interface DataFreshness {
  [key: string]: string;
}

export interface AssessmentResponse {
  shipment_id: string;
  transport_mode: string;
  timestamp: string;
  final_risk_score: number;
  risk_level: string;
  score_confidence: string;
  base_ml_score: number;
  primary_issue?: string;
  root_cause?: string;
  identified_risks?: string[];
  proactive_mitigation_strategies?: string[];
  vessel_position?: Position | null;
  truck_position?: Position | null;
  flight_position?: Position | null;
  signals_summary?: SignalsSummary;
  mode_risk_breakdown?: ModeRiskBreakdown;
  alternative_port?: string | null;
  alternative_port_distance_nm?: number | null;
  route_distance_km?: number | null;
  estimated_travel_time?: string | null;
  alternate_route_note?: string | null;
  road_remaining_distance_km?: number | null;
  road_estimated_arrival_hours?: number | null;
  road_estimated_arrival_formatted?: string | null;
  road_delay_buffer_hours?: number | null;
  sea_remaining_distance_nm?: number | null;
  sea_estimated_arrival_hours?: number | null;
  sea_estimated_arrival_formatted?: string | null;
  sea_delay_buffer_hours?: number | null;
  air_remaining_distance_km?: number | null;
  air_estimated_arrival_hours?: number | null;
  air_estimated_arrival_formatted?: string | null;
  air_delay_buffer_hours?: number | null;
  data_freshness?: DataFreshness;
  pipeline_latency_ms?: number;
  parse_warning?: string;
}

export interface AssessRequest {
  query: string;
  shipment_id: string;
  transport_mode: string;
}

export interface CreateShipmentRequest {
  shipment_id: string;
  transport_mode: "sea" | "road" | "air";
  cargo_type: string;
  cargo_value_usd: number;
  temp_controlled: boolean;
  hazmat_class?: string | null;
  carrier_name?: string | null;
  origin_port?: string | null;
  origin_lat?: number | null;
  origin_lon?: number | null;
  destination_port?: string | null;
  destination_lat?: number | null;
  destination_lon?: number | null;
  carrier_reliability_index?: number | null;
  historical_avg_transit_days?: number | null;
  route_delay_p95?: number | null;
  estimated_arrival?: string | null;
  vessel_imo?: string | null;
  vessel_mmsi?: string | null;
  vessel_name?: string | null;
  vessel_size_teu?: number | null;
  vessel_current_lat?: number | null;
  vessel_current_lon?: number | null;
  device_id?: string | null;
  truck_current_lat?: number | null;
  truck_current_lon?: number | null;
  truck_speed_kmh?: number | null;
  truck_heading?: number | null;
  flight_number?: string | null;
  airline?: string | null;
  origin_airport?: string | null;
  destination_airport?: string | null;
  flight_current_lat?: number | null;
  flight_current_lon?: number | null;
  flight_altitude_m?: number | null;
  flight_velocity_mps?: number | null;
  flight_heading?: number | null;
}

export interface ShipmentSensitiveInfo {
  shipment_id: string;
  contact_name?: string;
  contact_email?: string;
  contact_phone?: string;
  billing_address?: string;
  consignee_name?: string;
  driver_phone?: string;
  customer_notes?: string;
  updated_at?: string;
}

export interface ShipmentSensitiveUpsertRequest {
  shipment_id: string;
  contact_name?: string;
  contact_email?: string;
  contact_phone?: string;
  billing_address?: string;
  consignee_name?: string;
  driver_phone?: string;
  customer_notes?: string;
}

export interface AsyncAssessRequest {
  shipment_id: string;
  query?: string;
}

export interface AssessJobResponse {
  job_id: string;
  shipment_id: string;
  status: "queued" | "processing" | "completed" | "failed" | string;
  transport_mode?: string;
  result_json?: Record<string, unknown>;
  error_message?: string;
  created_at?: string;
  updated_at?: string;
  idempotency_key?: string;
}



export interface AsyncAssessRequest {
  shipment_id: string;
  query?: string;
}

export interface AssessJobResponse {
  job_id: string;
  shipment_id: string;
  status: "queued" | "processing" | "completed" | "failed" | string;
  transport_mode?: string;
  result_json?: Record<string, unknown>;
  error_message?: string;
  created_at?: string;
  updated_at?: string;
  idempotency_key?: string;
}

export interface AsyncAssessAcceptedResponse {
  message: string;
  job: AssessJobResponse;
  reused_existing: boolean;
}



export interface AsyncAssessAcceptedResponse {
  message: string;
  job: AssessJobResponse;
  reused_existing: boolean;
}

export interface CreateShipmentResponse {
  shipment: Record<string, unknown>;
  message: string;
}
