-- ============================================================
-- Shipment Risk Agent — Supabase Status Check Query
-- Run this in the Supabase SQL Editor to inspect current state.
-- ============================================================

-- 1. Row count per mode
SELECT
  transport_mode,
  COUNT(*) AS total_rows
FROM shipments
GROUP BY transport_mode
ORDER BY transport_mode;

-- 2. Full shipment index (all IDs and key fields)
SELECT
  shipment_id,
  transport_mode,
  cargo_type,
  cargo_value_usd,
  carrier_name,
  origin_port,
  destination_port,
  vessel_mmsi,
  flight_number,
  vessel_current_lat,
  vessel_current_lon,
  created_at
FROM shipments
ORDER BY transport_mode, shipment_id;

-- 3. Check for rows missing required location data
SELECT
  shipment_id,
  transport_mode,
  destination_lat,
  destination_lon
FROM shipments
WHERE destination_lat IS NULL OR destination_lon IS NULL;

-- 4. Check for air shipments missing flight fields
SELECT
  shipment_id,
  flight_number,
  airline,
  origin_airport,
  destination_airport
FROM shipments
WHERE transport_mode = 'air'
  AND (flight_number IS NULL OR origin_airport IS NULL OR destination_airport IS NULL);

-- 5. Check for sea shipments missing vessel fields
SELECT
  shipment_id,
  vessel_mmsi,
  vessel_name,
  vessel_imo
FROM shipments
WHERE transport_mode = 'sea'
  AND vessel_mmsi IS NULL;
