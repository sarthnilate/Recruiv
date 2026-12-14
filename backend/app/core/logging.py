from datetime import datetime, timezone
import json
import logging
from typing import Any


REDACTED_KEYS = frozenset(
    {
        "post_content",
        "comments_text",
        "email",
        "contact_number",
        "phone",
        "author_contact_info",
        "snippet",
        "original_text",
        "linkedin_access_token",
        "openai_api_key",
    }
)


class StructuredJsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON while scrubbing sensitive fields."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra = getattr(record, "structured", None)
        if isinstance(extra, dict):
            for k, v in extra.items():
                if k.lower() in REDACTED_KEYS:
                    payload[k] = "[REDACTED]"
                else:
                    payload[k] = v
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> logging.Logger:
    logger = logging.getLogger("leadflow")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False

    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(StructuredJsonFormatter())
        logger.addHandler(handler)
    return logger


def log_event(
    logger: logging.Logger,
    message: str,
    level: int = logging.INFO,
    **fields: Any,
) -> None:
    logger.log(level, message, extra={"structured": fields})
