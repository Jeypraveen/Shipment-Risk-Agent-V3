"""
Static lookup constants used across the system.

This file is the ONLY place port/airport display names and
scoring weights live. Import from here — never use inline magic numbers.
"""

# ── Port / Airport names ──────────────────────────────────────────────────────

PORT_NAMES: dict[str, str] = {
    "AEJEA": "Jebel Ali, Dubai",
    "SGSIN": "Singapore",
    "CNSHA": "Shanghai",
    "NLRTM": "Rotterdam",
    "DEHAM": "Hamburg",
    "USLAX": "Los Angeles",
    "HKHKG": "Hong Kong",
    "KRPUS": "Busan",
    "LKCMB": "Colombo",
    "OMSLL": "Salalah",
    "MYPKG": "Port Klang",
    "INBOM": "Mumbai (JNPT)",
    "INNSA": "Nhava Sheva (Mumbai)",
    "INMAA": "Chennai",
    "INCHENNAI": "Chennai",
    "INTRICHY": "Tiruchirappalli",
    "INMDU": "Madurai",
    "INTUT": "Tuticorin (V.O.C. Port)",
    "INDEL": "Delhi (NCR Hub)",
    "QAHMD": "Hamad Port, Qatar",
    "DEMUC": "Munich",
    "USIAH": "Houston Intercontinental",
    "USMEM": "Memphis",
    "USMIA": "Miami",
    "THBKK": "Suvarnabhumi, Bangkok",
    "WSSIN": "Changi, Singapore",
}

AIRPORT_NAMES: dict[str, str] = {
    "OMDB": "Dubai International (DXB)",
    "VABB": "Chhatrapati Shivaji, Mumbai (BOM)",
    "VHHH": "Hong Kong International (HKG)",
    "EDDF": "Frankfurt International (FRA)",
    "VTBS": "Suvarnabhumi Airport (BKK)",
    "WSSS": "Singapore Changi (SIN)",
    "KJFK": "John F Kennedy, New York (JFK)",
    "KMEM": "Memphis International (MEM)",
    "KMIA": "Miami International (MIA)",
    "VIDP": "Indira Gandhi International, Delhi (DEL)",
    "VOMM": "Chennai International (MAA)",
}

# ── US airport IATA → FAA airport code mapping ────────────────────────────────
# For NAS (National Airspace System) delay lookups. FAA uses IATA 3-letter codes.
US_AIRPORT_FAA_CODES: dict[str, str] = {
    "KMEM": "MEM",
    "KMIA": "MIA",
    "KJFK": "JFK",
    "KLAX": "LAX",
    "KORD": "ORD",
    "KATL": "ATL",
    "KDFW": "DFW",
    "KDEN": "DEN",
    "KSFO": "SFO",
    "KIAH": "IAH",
    "KBOS": "BOS",
    "KEWR": "EWR",
    "KPHL": "PHL",
    "KLGA": "LGA",
}

# ── Scoring weights and thresholds (centralized) ──────────────────────────────

# Sea scoring
SEA_WEIGHTS = {
    "war_hard_override_score": 88,        # score floor when war >= 0.90
    "war_severe_override_score": 78,      # score floor when war >= 0.75
    "blockade_override_score": 82,        # score floor when blockade > 0.85
    "cyclone_cat3_override_score": 92,    # score floor for cat 3+ cyclone
    "cyclone_cat2_override_score": 78,    # score floor for cat 2 cyclone
    "vessels_anchor_severe": 30,          # threshold for severe congestion
    "vessels_anchor_moderate": 15,        # threshold for moderate congestion
    "congestion_severe_add": 12,
    "congestion_moderate_add": 6,
    "congestion_risk_weight": 0.20,       # weight of congestion in final score
}

# Road scoring
ROAD_WEIGHTS = {
    "closure_hard_override": 88,
    "accident_hard_override": 82,
    "congestion_severe_add": 25,
    "congestion_moderate_multiplier": 40,
    "congestion_light_add": 8,
    "tomtom_severe_threshold": 4,         # travel time ratio ≥ 4x = severe
    "tomtom_moderate_threshold": 1.8,     # 1.8x = moderate
    "congestion_risk_weight": 0.25,       # weight of TomTom congestion in road score
}

# Air scoring
AIR_WEIGHTS = {
    "ground_stop_override": 85,
    "volcanic_ash_override": 92,
    "airspace_restriction_override": 80,
    "faa_severe_delay_mins": 120,         # FAA NAS delay considered severe
    "faa_moderate_delay_mins": 45,
    "congestion_severe_add": 22,
    "congestion_moderate_multiplier": 35,
    "congestion_risk_weight": 0.25,       # weight of FAA/airport congestion in air score
}


def resolve_port_name(code: str) -> str:
    """Return display name for a port or airport code, or the code itself."""
    return PORT_NAMES.get(code) or AIRPORT_NAMES.get(code) or code
