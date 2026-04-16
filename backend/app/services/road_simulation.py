from typing import Any

from app.models.schemas import ShipmentData, RoadSignals
from app.services import database


async def apply_road_simulation(
    shipment: ShipmentData,
    signals: RoadSignals,
    route_data: dict,
) -> dict[str, Any]:
    scenarios = await database.list_road_simulation_scenarios(shipment.shipment_id)
    if not scenarios:
        return {
            "incident_type": None,
            "rerouting_label": None,
            "rerouting_active": False,
            "support_agencies": [],
            "congestion_percent": None,
        }

    if shipment.shipment_id == "RD001":
        selected = scenarios[0]
    else:
        if len(scenarios) == 1:
            selected = scenarios[0]
        else:
            selected_order = await database.advance_road_simulation_state(
                shipment.shipment_id,
                len(scenarios),
            )
            selected = next(
                (row for row in scenarios if int(row.get("run_order", 1)) == selected_order),
                scenarios[0],
            )

    scenario_type = (selected.get("scenario_type") or "").lower().strip()
    current_lat = selected.get("current_lat")
    current_lon = selected.get("current_lon")

    if signals.truck_position and current_lat is not None and current_lon is not None:
        signals.truck_position.lat = current_lat
        signals.truck_position.lon = current_lon

    rerouting_label = None
    rerouting_active = False
    support_agencies: list[dict] = []

    if scenario_type == "congestion":
        min_p = int(selected.get("congestion_min_percent") or 72)
        max_p = int(selected.get("congestion_max_percent") or 90)
        congestion_percent = max(min_p, 71)

        signals.traffic_congestion_level = congestion_percent / 100.0
        signals.congestion_delay_hours = round(1.5 + ((congestion_percent - 70) * 0.08), 1)
        signals.traffic_risk_score = float(congestion_percent)
        signals.travel_time_ratio = round(1.25 + congestion_percent / 100.0, 2)
        signals.incident_count = 1
        signals.incident_type = "high_congestion"
        signals.incident_title = selected.get("scenario_title") or "High congestion detected"
        signals.incident_note = selected.get("incident_note") or ""
        signals.reroute_required = bool(selected.get("reroute_required", True))
        signals.nearby_agency_count = 0

        rerouting_label = (
            selected.get("reroute_label")
            or f"High congestion detected ({congestion_percent}%). Use alternate highway corridor."
        )
        rerouting_active = True

        route_data["alternate_route_note"] = rerouting_label
        route_data["rerouting_active"] = True
        route_data["congestion_percent"] = congestion_percent

        return {
            "incident_type": signals.incident_type,
            "rerouting_label": rerouting_label,
            "rerouting_active": rerouting_active,
            "support_agencies": [],
            "congestion_percent": congestion_percent,
        }

    if scenario_type == "accident":
        signals.incident_type = "accident"
        signals.incident_title = selected.get("scenario_title") or "Accident reported near truck"
        signals.incident_note = selected.get("incident_note") or ""
        signals.accident_mentions = max(signals.accident_mentions, 1)
        signals.accident_risk_score = max(signals.accident_risk_score, 85.0)
        signals.incident_count = max(signals.incident_count, 1)
        signals.road_block_risk_score = max(signals.road_block_risk_score, 70.0)
        signals.reroute_required = bool(selected.get("reroute_required", False))

    elif scenario_type == "police":
        signals.incident_type = "police_arrest_driver"
        signals.incident_title = selected.get("scenario_title") or "Police hold / driver arrest"
        signals.incident_note = selected.get("incident_note") or ""
        signals.incident_count = max(signals.incident_count, 1)
        signals.road_block_risk_score = max(signals.road_block_risk_score, 65.0)
        signals.reroute_required = bool(selected.get("reroute_required", False))

    agency_lat = current_lat
    agency_lon = current_lon

    if agency_lat is None or agency_lon is None:
        if signals.truck_position:
            agency_lat = signals.truck_position.lat
            agency_lon = signals.truck_position.lon

    support_agencies = await database.list_road_support_agencies(
        shipment.shipment_id,
        agency_lat,
        agency_lon,
    )
    signals.nearby_agency_count = len(support_agencies)

    return {
        "incident_type": signals.incident_type,
        "rerouting_label": None,
        "rerouting_active": False,
        "support_agencies": support_agencies,
        "congestion_percent": None,
    }