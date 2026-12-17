"""Browser and OCR run in the separate import worker (app.workers.import_worker).

The API and the main worker only enqueue a job into the "arq:import" queue and wait
for its result, so Chromium and PaddleOCR never take the API's memory. A job the
import worker does not answer in time counts as a failure of that extra: the card
read so far stays (see engine._ocr_size_tables / engine._render_in_browser).
"""

import asyncio
import io
import logging
from typing import Any

from app.services.product_import.ocr import MAX_SIDE, Box

log = logging.getLogger(__name__)

QUEUE = "arq:import"
OCR_TIMEOUT = 60  # s per photo, queue wait included
RENDER_TIMEOUT = 60  # s per page


class ImportWorkerError(RuntimeError):
    pass


class _Queue:
    def __init__(self, redis_url: str) -> None:
        self.redis_url = redis_url
        self._pool: Any = None
        self._lock = asyncio.Lock()

    async def pool(self) -> Any:
        async with self._lock:
            if self._pool is None:
                from arq import create_pool
                from arq.connections import RedisSettings

                self._pool = await create_pool(RedisSettings.from_dsn(self.redis_url))
        return self._pool

    async def run(self, function: str, *args: Any, wait: float) -> Any:
        pool = await self.pool()
        job = await pool.enqueue_job(function, *args, _queue_name=QUEUE, _expires=wait)
        if job is None:  # pragma: no cover - only with a fixed job id
            raise ImportWorkerError("job not enqueued")
        try:
            return await job.result(timeout=wait)
        except TimeoutError as exc:
            raise ImportWorkerError(f"{function}: no answer from the import worker") from exc


def shrink_image(image: bytes) -> bytes:
    """JPEG no larger than the OCR input: less to push through Redis."""
    from PIL import Image

    with Image.open(io.BytesIO(image)) as im:
        rgb = im.convert("RGB")
        rgb.thumbnail((MAX_SIDE, MAX_SIDE))
        out = io.BytesIO()
        rgb.save(out, "JPEG", quality=90)
    return out.getvalue()


class RemoteOcr:
    def __init__(self, queue: _Queue) -> None:
        self.queue = queue

    async def arecognize(self, image: bytes, host: str = "") -> list[Box]:
        small = await asyncio.to_thread(shrink_image, image)
        boxes = await self.queue.run("ocr_image", small, host, wait=OCR_TIMEOUT)
        return [tuple(b) for b in boxes]  # type: ignore[misc]


class RemoteRenderer:
    def __init__(self, queue: _Queue) -> None:
        self.queue = queue

    async def render(self, url: str) -> tuple[int, str, str] | None:
        try:
            result = await self.queue.run("render_page", url, wait=RENDER_TIMEOUT)
        except Exception as exc:  # the browser is an extra: no render, the card stays
            log.info("remote browser render failed", extra={"data": {"error": type(exc).__name__}})
            return None
        return tuple(result) if result else None  # type: ignore[return-value]


def make_queue(redis_url: str) -> _Queue:
    return _Queue(redis_url)
