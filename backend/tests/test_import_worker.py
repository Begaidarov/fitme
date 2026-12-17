"""Browser and OCR through the separate import worker (arq queue "arq:import")."""

import io

import httpx
import pytest
from PIL import Image

from app.services.product_import import bridge, remote
from app.workers import import_worker
from tests.test_product_import import PAGE, FakeOcr, html, mock_client, public, run  # noqa: F401


def png(w: int = 2000, h: int = 1000) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (w, h), "white").save(out, "PNG")
    return out.getvalue()


class FakeQueue:
    """Runs the import worker's functions in-process, as arq would."""

    def __init__(self, ctx: dict | None = None, fail: Exception | None = None) -> None:
        self.ctx = ctx or {"ocr": FakeOcr()}
        self.fail = fail
        self.calls: list[tuple] = []

    async def run(self, function: str, *args, wait: float):
        self.calls.append((function, args, wait))
        if self.fail:
            raise self.fail
        return await getattr(import_worker, function)(self.ctx, *args)


async def test_remote_ocr_reads_size_chart(public, settings, redis) -> None:  # noqa: F811
    page = PAGE.replace("<table>", "<div>").replace("</table>", "</div>")
    client = mock_client({
        "https://shop.test/p/31": html(page),
        "https://shop.test/img/": httpx.Response(200, content=png()),
    })
    queue = FakeQueue()
    result = await run("https://shop.test/p/31", settings, redis, client, ocr=True,
                       ocr_engine=remote.RemoteOcr(queue))
    [table] = result.size_tables
    assert table.source == "ocr" and "ocr" in result.source.methods
    function, (image, host), _ = queue.calls[0]
    assert function == "ocr_image" and host == "shop.test"
    with Image.open(io.BytesIO(image)) as im:  # shrunk to the OCR size before the queue
        assert im.format == "JPEG" and max(im.size) == 1280


async def test_import_worker_silent_keeps_the_card(public, settings, redis) -> None:  # noqa: F811
    client = mock_client({
        "https://shop.test/p/32": html(PAGE),
        "https://shop.test/img/": httpx.Response(200, content=png(100, 100)),
    })
    queue = FakeQueue(fail=remote.ImportWorkerError("no answer"))
    result = await run("https://shop.test/p/32", settings, redis, client, ocr=True,
                       ocr_engine=remote.RemoteOcr(queue))
    assert result.status == "ok" and result.size_tables[0].source == "html"
    assert any("Не удалось распознать" in w for w in result.warnings)
    assert len(queue.calls) == 1  # a silent worker is not asked about every photo


async def test_remote_renderer(public) -> None:  # noqa: F811
    class Renderer:
        async def render(self, url):
            return 200, url, "<h1>ok</h1>"

    ok = remote.RemoteRenderer(FakeQueue({"browser": Renderer()}))
    assert await ok.render("https://spa.test/p") == (200, "https://spa.test/p", "<h1>ok</h1>")
    down = remote.RemoteRenderer(FakeQueue(fail=remote.ImportWorkerError("down")))
    assert await down.render("https://spa.test/p") is None


async def test_worker_without_extras_fails_the_job() -> None:
    with pytest.raises(RuntimeError):
        await import_worker.ocr_image({"ocr": None}, b"", "")
    with pytest.raises(RuntimeError):
        await import_worker.render_page({}, "https://shop.test/")


class FakeJob:
    def __init__(self, result=None, timeout: bool = False) -> None:
        self._result, self._timeout = result, timeout

    async def result(self, timeout: float):  # noqa: ASYNC109 - arq Job.result
        if self._timeout:
            raise TimeoutError
        return self._result


class FakePool:
    def __init__(self, job: FakeJob) -> None:
        self.job, self.enqueued = job, []

    async def enqueue_job(self, function, *args, **kw):
        self.enqueued.append((function, args, kw))
        return self.job


async def test_queue_enqueues_into_import_queue() -> None:
    queue = remote.make_queue("redis://unused")
    queue._pool = FakePool(FakeJob([["S", 0, 0, 1, 1]]))
    assert await queue.run("ocr_image", b"x", "h", wait=5) == [["S", 0, 0, 1, 1]]
    [(function, args, kw)] = queue._pool.enqueued
    assert function == "ocr_image" and kw == {"_queue_name": "arq:import", "_expires": 5}
    queue._pool = FakePool(FakeJob(timeout=True))
    with pytest.raises(remote.ImportWorkerError):
        await queue.run("render_page", "https://x.test/", wait=5)


@pytest.mark.parametrize(
    ("worker", "ocr_cls", "browser_cls"),
    [(True, remote.RemoteOcr, remote.RemoteRenderer), (False, type(None), type(None))],
)
def test_bridge_picks_the_import_worker(monkeypatch, settings, worker, ocr_cls,
                                        browser_cls) -> None:
    # Without the worker and without the extras installed locally: nothing to run.
    cfg = settings.model_copy(update={"import_ocr_enabled": True,
                                      "import_browser_enabled": True,
                                      "import_worker_enabled": worker})
    monkeypatch.setattr(bridge, "get_settings", lambda: cfg)
    monkeypatch.setattr(bridge, "_runtime", {})
    monkeypatch.setattr("app.services.product_import.ocr.available", lambda: False)
    monkeypatch.setattr("app.services.product_import.browser.available", lambda: False)
    assert isinstance(bridge.ocr_engine(), ocr_cls)
    assert isinstance(bridge.browser(), browser_cls)
