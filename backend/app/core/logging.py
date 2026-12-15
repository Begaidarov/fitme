import json
import logging
import sys
from datetime import UTC, datetime

# Fields that must never reach the logs (personal data, secrets).
_REDACT = {"password", "photo", "photos", "photo_ids", "height_cm", "weight_kg", "chest",
           "waist", "hips", "shoulders", "sleeve_length", "inseam", "thigh", "neck", "gender",
           "body_type", "reference_item", "description", "api_key", "token", "foot_length",
           "foot_width", "look", "prompt"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        extra = getattr(record, "data", None)
        if isinstance(extra, dict):
            payload.update({k: ("[redacted]" if k in _REDACT else v) for k, v in extra.items()})
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())
    # httpx logs full URLs and headers at INFO — keep it quiet.
    logging.getLogger("httpx").setLevel(logging.WARNING)
