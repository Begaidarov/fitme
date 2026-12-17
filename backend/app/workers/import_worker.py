"""Import worker: headless browser and size-chart OCR, apart from the API.

Runs as its own service (SERVICE_ROLE=import-worker in docker-entrypoint.sh):
`arq app.workers.import_worker.WorkerSettings`. Needs the image built with
IMPORT_EXTRAS=1 (Playwright + PaddleOCR) and 1-2 GB of RAM. It does not touch the
database or the uploads: it only gets an image or a URL and returns text boxes or HTML.
One job at a time, so OCR models and Chromium never run side by side.
"""

import asyncio
import logging
from typing import Any

from arq.connections import RedisSettings

from app.core.config import get_settings
from app.core.logging import setup_logging
from app.services.product_import import browser as browser_mod
from app.services.product_import import ocr as ocr_mod
from app.services.product_import.engine import USER_AGENT
from app.services.product_import.remote import QUEUE

log = logging.getLogger(__name__)
_settings = get_settings()
PRELOAD_LANG = "ru"  # Wildberries / Kaspi: most links


async def ocr_image(ctx: dict[str, Any], image: bytes, host: str) -> list[ocr_mod.Box]:
    engine = ctx.get("ocr")
    if engine is None:
        raise RuntimeError("paddleocr is not installed in the import worker")
    return await asyncio.to_thread(engine.recognize, image, host)


async def render_page(ctx: dict[str, Any], url: str) -> tuple[int, str, str] | None:
    renderer = ctx.get("browser")
    if renderer is None:
        raise RuntimeError("playwright is not installed in the import worker")
    return await renderer.render(url)


async def startup(ctx: dict[str, Any]) -> None:
    setup_logging(_settings.log_level)
    if _settings.sentry_dsn:
        import sentry_sdk

        sentry_sdk.init(dsn=_settings.sentry_dsn, send_default_pii=False)
    ctx["ocr"] = ocr_mod.make_ocr_engine(True)
    ctx["browser"] = browser_mod.make_browser(True, USER_AGENT)
    if ctx["ocr"] is not None:
        try:  # download and load the models now, not inside the first user's job
            await asyncio.to_thread(ctx["ocr"]._engine, PRELOAD_LANG)
        except Exception:
            log.exception("OCR model preload failed")
    log.info("import worker ready", extra={"data": {
        "ocr": ctx["ocr"] is not None, "browser": ctx["browser"] is not None}})


class WorkerSettings:
    functions = [ocr_image, render_page]
    queue_name = QUEUE
    on_startup = startup
    redis_settings = RedisSettings.from_dsn(_settings.redis_url)
    job_timeout = 120
    max_tries = 1
    max_jobs = 1
    keep_result = 300
