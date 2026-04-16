import asyncio

import dramatiq

from app.workers.broker import broker  # noqa: F401


@dramatiq.actor(queue_name="assess_jobs", max_retries=2, time_limit=10 * 60 * 1000)
def process_assess_job(job_id: str):
    asyncio.run(_process_assess_job(job_id))


async def _process_assess_job(job_id: str):
    from app.models.schemas import AssessmentRequest
    from app.services import database
    from app.services.assessment_executor import execute_assessment
    from app.utils.logger import logger

    log = logger.bind(component="assess_worker", job_id=job_id)

    job = await database.get_assess_job(job_id)
    if not job:
        log.warning("worker_job_missing")
        return

    if job.get("status") in ("processing", "completed"):
        log.info("worker_job_already_claimed", status=job.get("status"))
        return

    await database.mark_assess_job_processing(job_id)

    try:
        payload = job.get("request_payload") or {}
        request = AssessmentRequest(
            shipment_id=payload.get("shipment_id"),
            query=payload.get("query") or f"Assess shipment #{payload.get('shipment_id')}",
            transport_mode=payload.get("transport_mode"),
        )

        result = await execute_assessment(request)
        result_json = result.model_dump(mode="json")

        await database.mark_assess_job_completed(job_id, result_json)
        await database.mark_idempotency_completed(job_id, result_json)

        log.info("worker_job_completed")

    except Exception as exc:
        error_message = str(exc)
        await database.mark_assess_job_failed(job_id, error_message)
        await database.mark_idempotency_failed(job_id, {"error": error_message})
        log.exception("worker_job_failed", error=error_message)
        raise