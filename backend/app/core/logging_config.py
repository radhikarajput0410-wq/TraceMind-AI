import json
import logging
import sys

from datetime import datetime, timezone

from backend.app.core.config import settings


class JSONFormatter(logging.Formatter):

    def format(self, record: logging.LogRecord) -> str:

        log_data = {
            "timestamp": datetime.fromtimestamp(
                record.created,
                tz=timezone.utc
            ).isoformat(),

            "level": record.levelname,

            "logger": record.name,

            "message": record.getMessage()
        }

        extra_fields = [
            "request_id",
            "method",
            "path",
            "status_code",
            "duration_ms",
            "error_type"
        ]

        for field in extra_fields:

            if hasattr(record, field):
                log_data[field] = getattr(record, field)

        return json.dumps(
            log_data,
            ensure_ascii=False
        )


def setup_logging() -> logging.Logger:

    app_logger = logging.getLogger("tracemind")

    app_logger.setLevel(settings.LOG_LEVEL)

    app_logger.propagate = False

    if not app_logger.handlers:

        handler = logging.StreamHandler(sys.stdout)

        handler.setFormatter(JSONFormatter())

        app_logger.addHandler(handler)

    return app_logger


logger = setup_logging()