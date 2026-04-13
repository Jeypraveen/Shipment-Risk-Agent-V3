-- ============================================================
-- Shipment Risk Agent — Supabase Schema (DDL only)
-- Run this ONCE in the Supabase SQL Editor to create the table.
-- ============================================================

DROP TABLE IF EXISTS shipments CASCADE;

CREATE TABLE shipments (
  -- Primary key
  shipment_id                 TEXT PRIMARY KEY,

  -- Mode
  transport_mode              TEXT NOT NULL
                              CHECK (transport_mode IN ('sea', 'road', 'air')),

  -- Cargo
  cargo_type                  TEXT NOT NULL,
  cargo_value_usd             NUMERIC NOT NULL DEFAULT 0,
  temp_controlled             BOOLEAN NOT NULL DEFAULT FALSE,
  hazmat_class                TEXT,
  carrier_name                TEXT,

  -- Sea vessel fields
  vessel_imo                  TEXT,
  vessel_mmsi                 TEXT,
  vessel_name                 TEXT,
  vessel_size_teu             INTEGER,
  -- Stored position snapshot — updated by vessel tracking jobs
  -- Used only when live AIS is unavailable (fallback position, not authoritative)
  vessel_current_lat          DOUBLE PRECISION,
  vessel_current_lon          DOUBLE PRECISION,

  -- Air fields
  flight_number               TEXT,
  airline                     TEXT,
  origin_airport              TEXT,      -- IATA/ICAO code
  destination_airport         TEXT,      -- IATA/ICAO code

  -- Location (shared between all modes)
  origin_port                 TEXT,      -- UNLOCODE for sea/road, airport code for air
  origin_lat                  DOUBLE PRECISION,
  origin_lon                  DOUBLE PRECISION,
  destination_port            TEXT,      -- UNLOCODE for sea/road, airport code for air
  destination_lat             DOUBLE PRECISION NOT NULL,
  destination_lon             DOUBLE PRECISION NOT NULL,

  -- Reliability / historical metrics
  carrier_reliability_index   NUMERIC NOT NULL DEFAULT 0.75
                              CHECK (carrier_reliability_index BETWEEN 0 AND 1),
  historical_avg_transit_days NUMERIC NOT NULL DEFAULT 0,
  route_delay_p95             NUMERIC NOT NULL DEFAULT 0,

  -- Audit
  created_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at                  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- ── Indexes ───────────────────────────────────────────────────────────────────
CREATE INDEX idx_shipments_mode ON shipments (transport_mode);
CREATE INDEX idx_shipments_mmsi ON shipments (vessel_mmsi) WHERE vessel_mmsi IS NOT NULL;
CREATE INDEX idx_shipments_flight ON shipments (flight_number) WHERE flight_number IS NOT NULL;

-- ── Row-Level Security ────────────────────────────────────────────────────────
ALTER TABLE shipments ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Allow anon read" ON shipments;
DROP POLICY IF EXISTS "Allow auth all" ON shipments;

-- Public read (anon key) — needed for API queries
CREATE POLICY "Allow anon read"
  ON shipments FOR SELECT TO anon USING (true);

-- Service role full access (seed scripts, admin)
CREATE POLICY "Allow auth all"
  ON shipments FOR ALL TO authenticated USING (true);

-- ── Auto-update updated_at ────────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_shipments_updated_at ON shipments;
CREATE TRIGGER trg_shipments_updated_at
  BEFORE UPDATE ON shipments
  FOR EACH ROW EXECUTE FUNCTION update_updated_at();
