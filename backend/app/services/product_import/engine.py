"""Universal product import: one link → one ImportedProduct with a status.

Order: URL check (SSRF) → cache → per-shop rate limit → robots.txt → adapter
(WB / Kaspi / any page) → optional browser render for pages drawn by JavaScript →
optional OCR of size-chart photos → status, cache, log.
"""

import asyncio
import hashlib
import logging
import time
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
from fastapi import HTTPException
from redis.asyncio import Redis

from app.core.config import Settings
from app.schemas.product_import import ImportedProduct, Source
from app.services import rate_limit
from app.services.product_import import fallback, html_extract, policy
from app.services.product_import.adapters import (
    FetchContext,
    ImportFailure,
    check_page,
    pick_adapter,
    raise_if_blocked,
)
from app.services.product_import.measurements import rows_from_boxes, table_from_rows
from app.services.product_import.remote import ImportWorkerError
from app.services.product_web import MAX_HTML, UnsafeUrlError, check_public_url, get_public

log = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)
CACHE_PREFIX = "import:v1:"
ERROR_CACHE_TTL = 300
MAX_OCR_IMAGES = 3
MAX_IMAGE_BYTES = 8 * 1024 * 1024

MESSAGES = {
    "ok": "Карточка прочитана.",
    "unsupported_robots": "Правила сайта (robots.txt) закрывают эту страницу для автоматического "
    "чтения. Пришлите скриншоты карточки и таблицы размеров.",
    "no_data": "На странице нет данных товара, которые можно прочитать без входа и без обхода "
    "защиты. Пришлите скриншоты карточки и таблицы размеров.",
    "throttled": "К этому магазину сейчас слишком много запросов. Попробуйте через минуту.",
    "timeout": "Магазин не ответил вовремя — возможно, он не пускает автоматические запросы.",
    "error": "Не удалось прочитать карточку из-за ошибки. Попробуйте позже или пришлите скриншоты.",
}
MISSING_RU = {
    "title": "названия",
    "sizes": "списка размеров",
    "size_table": "таблицы размеров",
    "price": "цены",
    "materials": "состава",
    "images": "фото",
}


def normalize_url(raw: str) -> str | None:
    url = raw.strip()
    if "://" not in url:
        url = "https://" + url
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or " " in url:
        return None
    query = urlencode(
        [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
         if not _is_tracking(k)],
        doseq=True,
    )
    return urlunsplit((parts.scheme, parts.netloc.lower(), parts.path or "/", query, ""))


# Share and ad labels: the same item with or without them is one link (and one cache entry).
TRACKING_PARAMS = {"gclid", "yclid", "fbclid", "srsltid", "_openstat", "targeturl", "from",
                   "ysclid", "mc_cid", "mc_eid", "spm", "share_from", "shareid"}


def _is_tracking(key: str) -> bool:
    k = key.lower()
    return k.startswith("utm_") or k in TRACKING_PARAMS


def cache_key(url: str, ocr: bool) -> str:
    return CACHE_PREFIX + hashlib.sha256(f"{url}|ocr={int(ocr)}".encode()).hexdigest()


def make_client(settings: Settings) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=httpx.Timeout(settings.import_timeout_seconds, connect=5.0),
        headers={"User-Agent": USER_AGENT, "Accept-Language": "ru,en;q=0.8",
                 "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8"},
        follow_redirects=False,
    )


def _result(url: str, status: str, message: str, **source: Any) -> ImportedProduct:
    return ImportedProduct(
        status=status,  # type: ignore[arg-type]
        message=message,
        source=Source(url=url, fetched_at=datetime.now(UTC), **source),
    )


async def import_product(
    raw_url: str,
    *,
    settings: Settings,
    redis: Redis | None,
    ocr: bool = False,
    client: httpx.AsyncClient | None = None,
    browser: Any = None,
    ocr_engine: Any = None,
) -> ImportedProduct:
    started = time.monotonic()
    url = normalize_url(raw_url)
    if url is None:
        return _result(raw_url[:2000], "invalid_url",
                       "Это не ссылка на страницу товара (http/https).")
    host = urlsplit(url).hostname or ""
    try:
        await check_public_url(url)
    except UnsafeUrlError:
        return _result(url, "invalid_url", "Ссылка ведёт на непубличный адрес — такие не читаем.")

    key = cache_key(url, ocr)
    if redis is not None and (cached := await redis.get(key)):
        result = ImportedProduct.model_validate_json(cached)
        result.source.cached = True
        _log(result, host, started)
        return result

    own = client is None
    client = client or make_client(settings)
    adapter = pick_adapter(url)
    out = _result(url, "partial", "", marketplace=host.removeprefix("www."), adapter=adapter.name)
    ctx = FetchContext(client=client, redis=redis, browser=browser)
    # The same link read without OCR (e.g. by the form preview): only the photos are left to read.
    base = None
    if ocr and redis is not None and (raw := await redis.get(cache_key(url, False))):
        base = ImportedProduct.model_validate_json(raw)
        if base.status not in ("ok", "partial"):
            base = None
    try:
        if base is not None:
            out = base
            out.source.fetched_at = datetime.now(UTC)
        else:
            await _read_page(ctx, adapter, url, host, out, settings)
        if ocr:
            await _ocr_size_tables(ctx, out, ocr_engine)
        _finalize(out)
    except ImportFailure as fail:
        out = _failure(out, fail)
    except HTTPException:  # the per-shop limit
        out = _failure(out, ImportFailure("throttled", MESSAGES["throttled"]))
    except httpx.TimeoutException:
        out = _failure(out, ImportFailure("error", MESSAGES["timeout"]))
    except httpx.HTTPError as exc:
        log.info("product import network error", extra={"data": {"host": host,
                                                                  "error": type(exc).__name__}})
        out = _failure(out, ImportFailure("error", MESSAGES["error"]))
    except Exception as exc:  # unexpected: report it, answer with a status
        log.exception("product import failed", extra={"data": {"host": host}})
        _report(exc)
        out = _failure(out, ImportFailure("error", MESSAGES["error"]))
    finally:
        if own:
            await client.aclose()

    if redis is not None and out.status != "throttled":
        if out.status in ("ok", "partial"):
            ttl = settings.import_cache_ttl_seconds
        elif out.status == "error":  # often transient (a timeout): retry sooner
            ttl = min(settings.import_negative_cache_ttl_seconds, ERROR_CACHE_TTL)
        else:
            ttl = settings.import_negative_cache_ttl_seconds
        await redis.set(key, out.model_dump_json(), ex=ttl)
    _log(out, host, started)
    return out


async def _read_page(
    ctx: FetchContext, adapter: Any, url: str, host: str, out: ImportedProduct,
    settings: Settings,
) -> None:
    if ctx.redis is not None:
        await rate_limit.hit(ctx.redis, "import_host", host,
                             settings.import_host_limit_per_minute, 60)
    if adapter.respects_robots and not await policy.robots_allows(ctx.client, url, ctx.redis):
        raise ImportFailure("unsupported", MESSAGES["unsupported_robots"])
    refused: Exception | None = None
    try:
        await _read_free(ctx, adapter, url, out)
    except ImportFailure as fail:
        if fail.status not in ("blocked", "unsupported", "error"):
            raise
        refused = fail
    except httpx.HTTPError as exc:
        refused = exc
    if refused is None and out.has_size_data:
        return
    paid = await fallback.read(ctx.client, url, settings, ctx.redis)
    if paid is not None and (refused is not None or paid.has_size_data):
        for name in ImportedProduct.model_fields:
            if name not in ("status", "message", "source", "rights"):
                setattr(out, name, getattr(paid, name))
        out.source.methods = paid.source.methods
        out.source.final_url = paid.source.final_url
    elif refused is not None:
        raise refused


async def _read_free(ctx: FetchContext, adapter: Any, url: str, out: ImportedProduct) -> None:
    await adapter.fetch(ctx, url, out)
    if not out.has_product_data and ctx.browser is not None:
        await _render_in_browser(ctx, url, out)
    if not out.has_product_data:
        raise ImportFailure("unsupported", MESSAGES["no_data"])


def _failure(out: ImportedProduct, fail: ImportFailure) -> ImportedProduct:
    source = out.source
    message = fail.message
    if fail.status == "blocked" and (route := policy.official_route(source.marketplace or "")):
        message += f". Официальный способ получить данные: {route}."
    elif fail.status == "blocked":
        message += ". Пришлите скриншоты карточки и таблицы размеров."
    return ImportedProduct(status=fail.status, message=message, source=source)


def _finalize(out: ImportedProduct) -> None:
    html_extract.finish(out)
    missing = []
    if not out.product.title:
        missing.append("title")
    if not (out.sizes or any(v.size for v in out.variants)):
        missing.append("sizes")
    if not out.size_tables:
        missing.append("size_table")
    if out.price is None:
        missing.append("price")
    if not out.product.materials:
        missing.append("materials")
    if not out.images:
        missing.append("images")
    out.missing = missing
    if out.product.title and out.has_size_data:
        out.status = "ok"
        out.message = MESSAGES["ok"]
        if "size_table" in missing:
            out.message += (" Таблицы размеров на странице нет — для точного подбора "
                            "пришлите её скрин.")
    else:
        out.status = "partial"
        lacking = ", ".join(MISSING_RU[m] for m in missing
                            if m in ("title", "sizes", "size_table"))
        out.message = (f"Карточка прочитана частично: нет {lacking}. "
                       "Пришлите скрин таблицы размеров.")
    unknown = ("По таблице не понятно, замеры это изделия или тела — сверьте с подписью "
               "на странице.")
    if any(t.measurement_type == "unknown" for t in out.size_tables) and (
        unknown not in out.warnings
    ):
        out.warnings.append(unknown)


async def _render_in_browser(ctx: FetchContext, url: str, out: ImportedProduct) -> None:
    rendered = await ctx.browser.render(url)
    if rendered is None:
        return
    status, final_url, page_html = rendered
    if status != 200:
        raise_if_blocked(
            httpx.Response(status, text=page_html, request=httpx.Request("GET", final_url))
        )
        return
    out.source.methods.append("browser")
    check_page(url, status, final_url, page_html, out, html=page_html[:MAX_HTML])


async def _ocr_size_tables(ctx: FetchContext, out: ImportedProduct, engine: Any) -> None:
    if engine is None:
        out.warnings.append("Распознавание таблиц на фото (OCR) выключено на сервере.")
        return
    charts = [i.url for i in out.images if i.kind == "size_chart"]
    # Marketplace sellers usually put the size chart among the last gallery photos.
    tail = [i.url for i in out.images if i.kind == "product"][-2:]
    found = 0
    for url in list(dict.fromkeys(charts + tail))[:MAX_OCR_IMAGES]:
        try:
            r = await get_public(ctx.client, url)
        except httpx.HTTPError:
            continue
        if r is None or r.status_code != 200 or len(r.content) > MAX_IMAGE_BYTES:
            continue
        try:
            host = out.source.marketplace or ""
            if hasattr(engine, "arecognize"):  # the separate import worker
                boxes = await engine.arecognize(r.content, host)
            else:
                boxes = await asyncio.to_thread(engine.recognize, r.content, host)
        except Exception as exc:  # OCR is an extra: the card read so far stays
            failed = "Не удалось распознать фото таблицы размеров (OCR)."
            if failed not in out.warnings:
                out.warnings.append(failed)
            if isinstance(exc, ImportWorkerError):  # the import worker is down or busy:
                log.warning("import worker did not answer")  # don't wait for every photo
                break
            log.exception("size chart OCR failed")
            _report(exc)
            continue
        table = table_from_rows(rows_from_boxes(boxes), source="ocr")
        if table and all((t.headers, t.rows) != (table.headers, table.rows)
                         for t in out.size_tables):
            table.title = "Таблица с фото товара"
            out.size_tables.append(table)
            for img in out.images:
                if img.url == url:
                    img.kind = "size_chart"
            found += 1
    if found:
        out.source.methods.append("ocr")
        out.warnings.append("Таблица размеров распознана с фото (OCR) — сверьте цифры с фото.")


def _report(exc: Exception) -> None:
    try:
        import sentry_sdk

        sentry_sdk.capture_exception(exc)
    except ImportError:  # pragma: no cover - sentry-sdk is a dependency
        pass


def _log(out: ImportedProduct, host: str, started: float) -> None:
    log.info(
        "product import",
        extra={"data": {
            "host": host,
            "adapter": out.source.adapter,
            "status": out.status,
            "cached": out.source.cached,
            "methods": out.source.methods,
            "sizes": len(out.sizes),
            "tables": len(out.size_tables),
            "latency_ms": int((time.monotonic() - started) * 1000),
        }},
    )
