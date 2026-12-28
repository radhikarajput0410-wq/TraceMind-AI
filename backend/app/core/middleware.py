from time import perf_counter
from uuid import uuid4

from fastapi import Request

from backend.app.core.logging_config import logger


async def request_logging_middleware(
    request: Request,
    call_next
):

    request_id = str(uuid4())

    request.state.request_id = request_id

    start_time = perf_counter()

    try:

        response = await call_next(request)

    except Exception as exc:

        duration_ms = round(
            (perf_counter() - start_time) * 1000,
            2
        )

        logger.error(
            "Request failed",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": 500,
                "duration_ms": duration_ms,
                "error_type": type(exc).__name__
            }
        )

        raise

    duration_ms = round(
        (perf_counter() - start_time) * 1000,
        2
    )

    logger.info(
        "Request completed",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": duration_ms
        }
    )

    response.headers["X-Request-ID"] = request_id

    response.headers["X-Process-Time-Ms"] = str(
        duration_ms
    )

    return response