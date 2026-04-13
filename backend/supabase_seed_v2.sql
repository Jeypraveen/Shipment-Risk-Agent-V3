-- ============================================================
-- Shipment Risk Agent — Seed Data v2 (10 shipments)
-- Run AFTER supabase_schema.sql in the Supabase SQL Editor.
--
-- Shipments:
--   Sea  (4): H2001 (Hormuz, primary), SEA001, SEA002, SEA003
--   Road (3): RD001 Delhi→Chennai, RD002 Chennai→Trichy, RD003 Madurai→Tuticorin
--   Air  (3): AIR001 Miami→Memphis (Americas), AIR002 JFK→Mumbai, AIR003 Bangkok→Singapore
-- ============================================================

-- Clear existing rows before seeding fresh data
TRUNCATE TABLE shipments RESTART IDENTITY CASCADE;

-- ============================================================
-- SEA SHIPMENTS (4 rows)
-- ============================================================

INSERT INTO shipments (
  shipment_id, transport_mode,
  cargo_type, cargo_value_usd, temp_controlled, hazmat_class, carrier_name,
  vessel_imo, vessel_mmsi, vessel_name, vessel_size_teu,
  vessel_current_lat, vessel_current_lon,
  flight_number, airline, origin_airport, destination_airport,
  origin_port, origin_lat, origin_lon,
  destination_port, destination_lat, destination_lon,
  carrier_reliability_index, historical_avg_transit_days, route_delay_p95,
  created_at, updated_at
)
VALUES

-- ── H2001: Strait of Hormuz (PRIMARY RISK CASE) ───────────────────────────────
-- LNG carrier in transit through the Strait of Hormuz from Qatar to Mumbai.
-- vessel_current_lat/lon set to mid-Strait position for UI map display.
(
  'H2001', 'sea',
  'LNG', 5200000, false, 'Class 2.1', 'Nakilat (Qatar Gas Transport)',
  '9397315', '538004383', 'Al Huwaila', NULL,
  26.5560, 56.2900,         -- current position: mid Strait of Hormuz
  NULL, NULL, NULL, NULL,
  'QAHMD', 24.9538, 51.5815,
  'INNSA', 18.9499, 72.9510,
  0.91, 6, 1.4,
  NOW(), NOW()
),

-- ── SEA001: Container ship Singapore → Rotterdam (via Suez) ──────────────────
(
  'SEA001', 'sea',
  'electronics', 3100000, false, NULL, 'Maersk Line',
  '9778771', '219022000', 'Maersk Eindhoven', 15000,
  NULL, NULL,
  NULL, NULL, NULL, NULL,
  'SGSIN', 1.3521, 103.8198,
  'NLRTM', 51.9225, 4.4792,
  0.87, 24, 2.3,
  NOW(), NOW()
),

-- ── SEA002: Bulk carrier Shanghai → Los Angeles (Trans-Pacific) ───────────────
(
  'SEA002', 'sea',
  'bulk', 1850000, false, NULL, 'COSCO Shipping',
  '9795478', '477666900', 'COSCO Universe', 21237,
  NULL, NULL,
  NULL, NULL, NULL, NULL,
  'CNSHA', 31.2304, 121.4737,
  'USLAX', 33.7395, -118.2706,
  0.82, 18, 2.8,
  NOW(), NOW()
),

-- ── SEA003: Reefer vessel Colombo → Hamburg (Indian Ocean / Suez) ─────────────
(
  'SEA003', 'sea',
  'perishables', 920000, true, NULL, 'CMA CGM',
  '9674531', '228337600', 'CMA CGM Trocadero', 8900,
  NULL, NULL,
  NULL, NULL, NULL, NULL,
  'LKCMB', 6.9271, 79.8612,
  'DEHAM', 53.5511, 9.9937,
  0.80, 20, 3.1,
  NOW(), NOW()
);

-- ============================================================
-- ROAD SHIPMENTS (3 rows)
-- ============================================================

INSERT INTO shipments (
  shipment_id, transport_mode,
  cargo_type, cargo_value_usd, temp_controlled, hazmat_class, carrier_name,
  vessel_imo, vessel_mmsi, vessel_name, vessel_size_teu,
  vessel_current_lat, vessel_current_lon,
  flight_number, airline, origin_airport, destination_airport,
  origin_port, origin_lat, origin_lon,
  destination_port, destination_lat, destination_lon,
  carrier_reliability_index, historical_avg_transit_days, route_delay_p95,
  created_at, updated_at
)
VALUES

-- ── RD001: Delhi → Chennai (NH44, ~2200 km) ──────────────────────────────────
(
  'RD001', 'road',
  'auto_parts', 185000, false, NULL, 'SafeMove Freight Carriers',
  NULL, NULL, NULL, NULL,
  NULL, NULL,
  NULL, NULL, NULL, NULL,
  'INDEL', 28.6139, 77.2090,
  'INMAA', 13.0827, 80.2707,
  0.84, 4, 1.6,
  NOW(), NOW()
),

-- ── RD002: Chennai → Trichy (NH38, ~340 km) ──────────────────────────────────
(
  'RD002', 'road',
  'perishables', 68000, true, NULL, 'BlueDart Express',
  NULL, NULL, NULL, NULL,
  NULL, NULL,
  NULL, NULL, NULL, NULL,
  'INMAA', 13.0827, 80.2707,
  'INTRICHY', 10.7905, 78.7047,
  0.86, 1, 0.5,
  NOW(), NOW()
),

-- ── RD003: Madurai → Tuticorin (NH44S, ~160 km) ──────────────────────────────
(
  'RD003', 'road',
  'general', 42000, false, NULL, 'TVS Logistics',
  NULL, NULL, NULL, NULL,
  NULL, NULL,
  NULL, NULL, NULL, NULL,
  'INMDU', 9.9252, 78.1198,
  'INTUT', 8.7642, 78.1348,
  0.79, 1, 0.3,
  NOW(), NOW()
);

-- ============================================================
-- AIR SHIPMENTS (3 rows)
-- ============================================================

INSERT INTO shipments (
  shipment_id, transport_mode,
  cargo_type, cargo_value_usd, temp_controlled, hazmat_class, carrier_name,
  vessel_imo, vessel_mmsi, vessel_name, vessel_size_teu,
  vessel_current_lat, vessel_current_lon,
  flight_number, airline, origin_airport, destination_airport,
  origin_port, origin_lat, origin_lon,
  destination_port, destination_lat, destination_lon,
  carrier_reliability_index, historical_avg_transit_days, route_delay_p95,
  created_at, updated_at
)
VALUES

-- ── AIR001: Miami → Memphis (within Americas, FedEx domestic hub) ────────────
-- MIA→MEM is a core FedEx hub-and-spoke route for high-value electronics.
(
  'AIR001', 'air',
  'electronics', 1240000, false, NULL, 'FedEx Express',
  NULL, NULL, NULL, NULL,
  NULL, NULL,
  'FX9010', 'FedEx', 'KMIA', 'KMEM',
  'KMIA', 25.7959, -80.2870,
  'KMEM', 35.0421, -89.9767,
  0.93, 1, 0.2,
  NOW(), NOW()
),

-- ── AIR002: New York JFK → Mumbai (America to India, long-haul pharmaceuticals) ─
(
  'AIR002', 'air',
  'pharmaceuticals', 2850000, true, NULL, 'Air India Cargo',
  NULL, NULL, NULL, NULL,
  NULL, NULL,
  'AI191', 'Air India', 'KJFK', 'VABB',
  'KJFK', 40.6413, -73.7781,
  'VABB', 19.0896, 72.8656,
  0.78, 2, 0.9,
  NOW(), NOW()
),

-- ── AIR003: Bangkok Suvarnabhumi → Singapore Changi (perishables / seafood) ───
(
  'AIR003', 'air',
  'seafood', 310000, true, NULL, 'Thai Airways Cargo',
  NULL, NULL, NULL, NULL,
  NULL, NULL,
  'TG403', 'Thai Airways', 'VTBS', 'WSSS',
  'VTBS', 13.6811, 100.7477,
  'WSSS', 1.3644, 103.9915,
  0.81, 1, 0.4,
  NOW(), NOW()
);

-- ── Verify ────────────────────────────────────────────────────────────────────
SELECT
  shipment_id,
  transport_mode,
  cargo_type,
  cargo_value_usd,
  carrier_name,
  origin_port,
  destination_port,
  flight_number,
  vessel_current_lat IS NOT NULL AS has_position_snapshot
FROM shipments
ORDER BY transport_mode, shipment_id;
