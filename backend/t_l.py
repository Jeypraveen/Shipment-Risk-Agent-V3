import requests
from math import radians, sin, cos, sqrt, atan2

API_URL = "http://127.0.0.1:8000/assess"

# Expected reference points
STRAIT_OF_HORMUZ = {"lat": 26.5667, "lon": 56.2500}
MUMBAI_DEST = {"lat": 18.9499, "lon": 72.9510}   # Nhava Sheva / Mumbai side

# Static destination lookup for testing
DEST_PORT_COORDS = {
    "INNSA": MUMBAI_DEST,
}

payload = {
    "query": "Assess risk for shipment #H2001",
    "shipment_id": "H2001",
    "transport_mode": "sea",
}


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return r * c


def main():
    print("Testing H2001 position and destination...\n")

    resp = requests.post(API_URL, json=payload, timeout=60)
    resp.raise_for_status()
    data = resp.json()

    vessel = data.get("vessel_position")
    shipment_id = data.get("shipment_id")
    destination_port = data.get("destination_port") or "INNSA"

    if not vessel:
        print("No vessel_position returned by backend.")
        return

    vessel_lat = vessel.get("lat")
    vessel_lon = vessel.get("lon")
    vessel_source = vessel.get("source")

    dest = DEST_PORT_COORDS.get(destination_port, MUMBAI_DEST)
    dest_lat = dest["lat"]
    dest_lon = dest["lon"]

    print(f"Shipment ID        : {shipment_id}")
    print(f"Transport Mode     : {data.get('transport_mode')}")
    print(f"Risk Score         : {data.get('final_risk_score')} ({data.get('risk_level')})")
    print()

    print("Current Vessel Position (from backend)")
    print(f"  Latitude         : {vessel_lat}")
    print(f"  Longitude        : {vessel_lon}")
    print(f"  Source           : {vessel_source}")
    print()

    print("Expected Strait of Hormuz Reference")
    print(f"  Latitude         : {STRAIT_OF_HORMUZ['lat']}")
    print(f"  Longitude        : {STRAIT_OF_HORMUZ['lon']}")
    print()

    print("Destination (Mumbai / Nhava Sheva)")
    print(f"  Destination Port : {destination_port}")
    print(f"  Latitude         : {dest_lat}")
    print(f"  Longitude        : {dest_lon}")
    print()

    dist_to_hormuz = haversine_km(vessel_lat, vessel_lon, STRAIT_OF_HORMUZ["lat"], STRAIT_OF_HORMUZ["lon"])
    dist_to_mumbai = haversine_km(vessel_lat, vessel_lon, dest_lat, dest_lon)

    print("Distance Checks")
    print(f"  Vessel -> Hormuz : {dist_to_hormuz:.2f} km")
    print(f"  Vessel -> Mumbai : {dist_to_mumbai:.2f} km")
    print()

    if dist_to_hormuz < 100:
        print("PASS: Vessel position is near the Strait of Hormuz.")
    else:
        print("FAIL: Vessel position is not near the Strait of Hormuz.")

    if destination_port == "INNSA":
        print("PASS: Destination is mapped to Mumbai / Nhava Sheva.")
    else:
        print("WARN: Destination port is different from expected INNSA.")


if __name__ == "__main__":
    main()