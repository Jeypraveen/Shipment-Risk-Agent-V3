import time

from app.api import routes as api_routes
from app.exceptions import ShipmentNotFoundError, DatabaseUnavailableError
from app.models.schemas import AssessmentRequest, AssessmentResponse
from app.utils.logger import logger


async def execute_assessment(request: AssessmentRequest) -> AssessmentResponse:
    t_start = time.monotonic()
    mode = (request.transport_mode or "sea").lower().strip()
    query = request.query or (
        f"Assess shipment #{request.shipment_id}"
        if request.shipment_id
        else "Assess shipment"
    )

    log = logger.bind(query=query[:80], mode=mode)

    parsed = api_routes.parser.parse_request(query, override_id=request.shipment_id)
    shipment_id = parsed.shipment_id or request.shipment_id

    if not shipment_id:
        raise ValueError(
            "No shipment ID was provided or detected in the query."
        )

    log = log.bind(shipment_id=shipment_id)

    try:
        if mode == "road":
            return await api_routes._run_road_pipeline(shipment_id, t_start, log)
        elif mode == "air":
            return await api_routes._run_air_pipeline(shipment_id, t_start, log)
        else:
            return await api_routes._run_sea_pipeline(shipment_id, t_start, log)

    except ShipmentNotFoundError as exc:
        raise ValueError(f"SHIPMENT_NOT_FOUND: {exc}") from exc

    except DatabaseUnavailableError as exc:
        raise RuntimeError(f"DATABASE_UNAVAILABLE: {exc}") from exc