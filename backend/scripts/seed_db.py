"""
Seeds Supabase with the 10 fresh shipments for the Shipment Risk Agent v2.

Usage:
    python -m scripts.seed_db

Requires in .env:
    SUPABASE_URL=...
    SUPABASE_SERVICE_ROLE_KEY=...   (NOT the anon key — needs write access)
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from dotenv import load_dotenv

load_dotenv()

SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")

if not SUPABASE_URL or not SUPABASE_KEY:
    print("ERROR: Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in your .env")
    sys.exit(1)

from supabase import create_client

client = create_client(SUPABASE_URL, SUPABASE_KEY)

SHIPMENTS = [
    # ── SEA ──────────────────────────────────────────────────────────────────
    {
        "shipment_id": "H2001",
        "transport_mode": "sea",
        "cargo_type": "LNG",
        "cargo_value_usd": 5200000,
        "temp_controlled": False,
        "hazmat_class": "Class 2.1",
        "carrier_name": "Nakilat (Qatar Gas Transport)",
        "vessel_imo": "9397315",
        "vessel_mmsi": "538004383",
        "vessel_name": "Al Huwaila",
        "vessel_size_teu": None,
        "vessel_current_lat": 26.5560,
        "vessel_current_lon": 56.2900,
        "origin_port": "QAHMD",
        "origin_lat": 24.9538,
        "origin_lon": 51.5815,
        "destination_port": "INNSA",
        "destination_lat": 18.9499,
        "destination_lon": 72.9510,
        "carrier_reliability_index": 0.91,
        "historical_avg_transit_days": 6,
        "route_delay_p95": 1.4,
    },
    {
        "shipment_id": "SEA001",
        "transport_mode": "sea",
        "cargo_type": "electronics",
        "cargo_value_usd": 3100000,
        "temp_controlled": False,
        "hazmat_class": None,
        "carrier_name": "Maersk Line",
        "vessel_imo": "9778771",
        "vessel_mmsi": "219022000",
        "vessel_name": "Maersk Eindhoven",
        "vessel_size_teu": 15000,
        "vessel_current_lat": None,
        "vessel_current_lon": None,
        "origin_port": "SGSIN",
        "origin_lat": 1.3521,
        "origin_lon": 103.8198,
        "destination_port": "NLRTM",
        "destination_lat": 51.9225,
        "destination_lon": 4.4792,
        "carrier_reliability_index": 0.87,
        "historical_avg_transit_days": 24,
        "route_delay_p95": 2.3,
    },
    {
        "shipment_id": "SEA002",
        "transport_mode": "sea",
        "cargo_type": "bulk",
        "cargo_value_usd": 1850000,
        "temp_controlled": False,
        "hazmat_class": None,
        "carrier_name": "COSCO Shipping",
        "vessel_imo": "9795478",
        "vessel_mmsi": "477666900",
        "vessel_name": "COSCO Universe",
        "vessel_size_teu": 21237,
        "vessel_current_lat": None,
        "vessel_current_lon": None,
        "origin_port": "CNSHA",
        "origin_lat": 31.2304,
        "origin_lon": 121.4737,
        "destination_port": "USLAX",
        "destination_lat": 33.7395,
        "destination_lon": -118.2706,
        "carrier_reliability_index": 0.82,
        "historical_avg_transit_days": 18,
        "route_delay_p95": 2.8,
    },
    {
        "shipment_id": "SEA003",
        "transport_mode": "sea",
        "cargo_type": "perishables",
        "cargo_value_usd": 920000,
        "temp_controlled": True,
        "hazmat_class": None,
        "carrier_name": "CMA CGM",
        "vessel_imo": "9674531",
        "vessel_mmsi": "228337600",
        "vessel_name": "CMA CGM Trocadero",
        "vessel_size_teu": 8900,
        "vessel_current_lat": None,
        "vessel_current_lon": None,
        "origin_port": "LKCMB",
        "origin_lat": 6.9271,
        "origin_lon": 79.8612,
        "destination_port": "DEHAM",
        "destination_lat": 53.5511,
        "destination_lon": 9.9937,
        "carrier_reliability_index": 0.80,
        "historical_avg_transit_days": 20,
        "route_delay_p95": 3.1,
    },

    # ── ROAD ─────────────────────────────────────────────────────────────────
    {
        "shipment_id": "RD001",
        "transport_mode": "road",
        "cargo_type": "auto_parts",
        "cargo_value_usd": 185000,
        "temp_controlled": False,
        "hazmat_class": None,
        "carrier_name": "SafeMove Freight Carriers",
        "origin_port": "INDEL",
        "origin_lat": 28.6139,
        "origin_lon": 77.2090,
        "destination_port": "INMAA",
        "destination_lat": 13.0827,
        "destination_lon": 80.2707,
        "carrier_reliability_index": 0.84,
        "historical_avg_transit_days": 4,
        "route_delay_p95": 1.6,
    },
    {
        "shipment_id": "RD002",
        "transport_mode": "road",
        "cargo_type": "perishables",
        "cargo_value_usd": 68000,
        "temp_controlled": True,
        "hazmat_class": None,
        "carrier_name": "BlueDart Express",
        "origin_port": "INMAA",
        "origin_lat": 13.0827,
        "origin_lon": 80.2707,
        "destination_port": "INTRICHY",
        "destination_lat": 10.7905,
        "destination_lon": 78.7047,
        "carrier_reliability_index": 0.86,
        "historical_avg_transit_days": 1,
        "route_delay_p95": 0.5,
    },
    {
        "shipment_id": "RD003",
        "transport_mode": "road",
        "cargo_type": "general",
        "cargo_value_usd": 42000,
        "temp_controlled": False,
        "hazmat_class": None,
        "carrier_name": "TVS Logistics",
        "origin_port": "INMDU",
        "origin_lat": 9.9252,
        "origin_lon": 78.1198,
        "destination_port": "INTUT",
        "destination_lat": 8.7642,
        "destination_lon": 78.1348,
        "carrier_reliability_index": 0.79,
        "historical_avg_transit_days": 1,
        "route_delay_p95": 0.3,
    },

    # ── AIR ──────────────────────────────────────────────────────────────────
    {
        "shipment_id": "AIR001",
        "transport_mode": "air",
        "cargo_type": "electronics",
        "cargo_value_usd": 1240000,
        "temp_controlled": False,
        "hazmat_class": None,
        "carrier_name": "FedEx Express",
        "airline": "FedEx",
        "flight_number": "FX9010",
        "origin_airport": "KMIA",
        "destination_airport": "KMEM",
        "origin_port": "KMIA",
        "origin_lat": 25.7959,
        "origin_lon": -80.2870,
        "destination_port": "KMEM",
        "destination_lat": 35.0421,
        "destination_lon": -89.9767,
        "carrier_reliability_index": 0.93,
        "historical_avg_transit_days": 1,
        "route_delay_p95": 0.2,
    },
    {
        "shipment_id": "AIR002",
        "transport_mode": "air",
        "cargo_type": "pharmaceuticals",
        "cargo_value_usd": 2850000,
        "temp_controlled": True,
        "hazmat_class": None,
        "carrier_name": "Air India Cargo",
        "airline": "Air India",
        "flight_number": "AI191",
        "origin_airport": "KJFK",
        "destination_airport": "VABB",
        "origin_port": "KJFK",
        "origin_lat": 40.6413,
        "origin_lon": -73.7781,
        "destination_port": "VABB",
        "destination_lat": 19.0896,
        "destination_lon": 72.8656,
        "carrier_reliability_index": 0.78,
        "historical_avg_transit_days": 2,
        "route_delay_p95": 0.9,
    },
    {
        "shipment_id": "AIR003",
        "transport_mode": "air",
        "cargo_type": "seafood",
        "cargo_value_usd": 310000,
        "temp_controlled": True,
        "hazmat_class": None,
        "carrier_name": "Thai Airways Cargo",
        "airline": "Thai Airways",
        "flight_number": "TG403",
        "origin_airport": "VTBS",
        "destination_airport": "WSSS",
        "origin_port": "VTBS",
        "origin_lat": 13.6811,
        "origin_lon": 100.7477,
        "destination_port": "WSSS",
        "destination_lat": 1.3644,
        "destination_lon": 103.9915,
        "carrier_reliability_index": 0.81,
        "historical_avg_transit_days": 1,
        "route_delay_p95": 0.4,
    },
]


def seed():
    print(f"\nSeeding {len(SHIPMENTS)} shipments into Supabase...\n")

    success = 0
    failed  = 0

    for s in SHIPMENTS:
        sid = s["shipment_id"]
        try:
            client.table("shipments").upsert(s, on_conflict="shipment_id").execute()
            print(f"  ✓  {sid:10s}  [{s['transport_mode']:4s}]  {s['carrier_name']}")
            success += 1
        except Exception as exc:
            print(f"  ✗  {sid:10s}  ERROR: {exc}")
            failed += 1

    print(f"\nDone — {success} inserted/updated, {failed} failed.\n")

    # Verify
    result = client.table("shipments").select(
        "shipment_id, transport_mode, cargo_type, carrier_name"
    ).order("transport_mode").order("shipment_id").execute()

    print("Current table contents:")
    print(f"  {'ID':<10}  {'Mode':<5}  {'Cargo':<18}  Carrier")
    print("  " + "-" * 60)
    for row in result.data:
        print(
            f"  {row['shipment_id']:<10}  {row['transport_mode']:<5}  "
            f"{row['cargo_type']:<18}  {row['carrier_name']}"
        )
    print()


if __name__ == "__main__":
    seed()
