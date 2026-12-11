import logging
from concurrent.futures import ThreadPoolExecutor
from threading import BoundedSemaphore
from uuid import UUID, uuid4

from django.core.cache import caches

from .analysis import STAGES, analyze_trip
from .errors import ServiceError, error_body

logger = logging.getLogger(__name__)
executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="trip")
capacity = BoundedSemaphore(5)
TTL = 3600


def snapshot(analysis_id: UUID | str):
    return caches["jobs"].get(str(analysis_id))


def timeline(analysis_id: UUID | str):
    return caches["jobs"].get(f"{analysis_id}:weather")


def submit(request: dict) -> str:
    if not capacity.acquire(blocking=False):
        raise ServiceError(
            "analysis_busy", "The analysis queue is full. Try again in a moment.", 503
        )
    analysis_id = str(uuid4())

    def publish(status: str, **data):
        caches["jobs"].set(analysis_id, {"id": analysis_id, "status": status, **data}, TTL)

    def work():
        try:
            result, forecast = analyze_trip(request, lambda stage: publish("running", stage=stage))
            caches["jobs"].set(f"{analysis_id}:weather", forecast, TTL)
            publish("complete", result=result)
            logger.info(
                "event=analysis_complete mode=%s routes=%d", request["mode"], len(result["routes"])
            )
        except ServiceError as error:
            publish("failed", **error_body(error.get_codes(), str(error.detail)))
        except Exception:
            logger.exception("event=analysis_failed mode=%s", request["mode"])
            publish(
                "failed",
                **error_body("analysis_failed", "The trip could not be analyzed. Try again."),
            )
        finally:
            capacity.release()

    publish("queued", stage=STAGES[0])
    try:
        executor.submit(work)
    except RuntimeError:
        capacity.release()
        raise ServiceError(
            "analysis_unavailable", "Analysis is temporarily unavailable.", 503
        ) from None
    return analysis_id
