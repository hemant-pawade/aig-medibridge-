import contextvars
import json
import logging
import logging.config
from datetime import datetime, timezone

from app.core.config import get_settings
from app.core.pii import mask_dict, mask_free_text

request_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")


class PIIMaskingFilter(logging.Filter):
    """Mask raw PII in every log message and extra attributes."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = mask_free_text(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = mask_dict(record.args)
            elif isinstance(record.args, tuple):
                record.args = tuple(mask_dict(a) for a in record.args)
        record.request_id = request_id_ctx.get("-")
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": getattr(record, "request_id", request_id_ctx.get("-")),
            "message": mask_free_text(record.getMessage()),
        }
        if record.exc_info:
            payload["exception"] = mask_free_text(self.formatException(record.exc_info))
        return json.dumps(payload, default=str)


def setup_logging() -> None:
    settings = get_settings()
    logging.config.dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "filters": {
                "pii_mask": {"()": "app.core.logging.PIIMaskingFilter"},
            },
            "formatters": {
                "json": {"()": "app.core.logging.JsonFormatter"},
            },
            "handlers": {
                "console": {
                    "class": "logging.StreamHandler",
                    "formatter": "json",
                    "filters": ["pii_mask"],
                },
            },
            "root": {
                "level": settings.LOG_LEVEL,
                "handlers": ["console"],
            },
        }
    )
