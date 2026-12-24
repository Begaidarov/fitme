"""Paid readers for shops that refuse our own request: Firecrawl (page HTML) and Apify (items).

Off until FIRECRAWL_API_KEY / APIFY_API_TOKEN is set. Used only for the shops listed here,
only after the plain request gave no sizes, within a daily limit, and never for a page that
robots.txt closes. Only the product link leaves our server. A failure of any kind returns
None: the caller keeps the answer it already has.
"""

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx
from fastapi import HTTPException
from redis.asyncio import Redis

from app.core.config import Settings
from app.schemas.product_import import Image, ImportedProduct, Price, SizeOption, Source
from app.services import rate_limit
from app.services.product_import import html_extract
from app.services.product_import import measurements as ms
from app.services.product_import.adapters import ImportFailure, check_page
from app.services.product_web import MAX_HTML

log = logging.getLogger(__name__)

FIRECRAWL_URL = "https://api.firecrawl.dev/v2/scrape"
FIRECRAWL_TIMEOUT = 45  # s
APIFY_URL = "https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items"
APIFY_TIMEOUT = 75  # s
APIFY_MAX_CHARGE_USD = 0.05  # per link

# Shops whose cards Firecrawl opened in the check of 2026-12-24 (docs/IMPORT_AUDIT.md, 7).
FIRECRAWL_HOSTS = re.compile(
    r"(?:^|\.)(?:zara\.com|massimodutti\.com|net-a-porter\.com|mytheresa\.com|farfetch\.com|"
    r"shein\.com|aliexpress\.(?:com|ru|us)|amazon\.(?:[a-z]{2,3}|co\.[a-z]{2}|com\.[a-z]{2}))$"
)


@dataclass(frozen=True)
class Actor:
    name: str
    body: dict[str, Any]
    is_same: Callable[[dict[str, Any]], bool]  # the item is the product of the link
    fill: Callable[[dict[str, Any], ImportedProduct, str], None]


# ---------- items → card ----------


def _text(value: Any) -> str | None:
    if isinstance(value, str | int | float) and not isinstance(value, bool):
        return str(value).strip() or None
    return None


def _dicts(value: Any) -> list[dict[str, Any]]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def _images(out: ImportedProduct, urls: Any, kind: str = "product") -> None:
    for u in urls if isinstance(urls, list) else []:
        if isinstance(u, str) and u.startswith("http"):
            out.images.append(Image(url=u, kind=kind))  # type: ignore[arg-type]


def _price(out: ImportedProduct, amount: Any, currency: Any) -> None:
    if isinstance(amount, int | float) and amount > 0:
        out.price = Price(amount=float(amount), currency=_text(currency))


def _specs(out: ImportedProduct, specs: Any) -> None:
    pairs = {str(k): t for k, v in specs.items() if (t := _text(v))} if isinstance(
        specs, dict) else {}
    out.fit = ms.extract_fit("\n".join(f"{k}: {v}" for k, v in pairs.items()))
    for key, value in pairs.items():
        if re.search(r"состав|материал|composition|material", key, re.I) and (
            mats := ms.parse_materials(value)
        ):
            out.product.composition_text, out.product.materials = value, mats
            break


def _add_size(out: ImportedProduct, label: Any, available: Any = None) -> None:
    text = _text(label)
    if text and all(s.label != text for s in out.sizes):
        state = {True: "in_stock", False: "out_of_stock"}.get(available, "unknown")
        out.sizes.append(SizeOption(label=text, availability=state))  # type: ignore[arg-type]


def fill_ozon(item: dict[str, Any], out: ImportedProduct, url: str) -> None:
    info = out.product
    _specs(out, item.get("characteristics"))
    info.title, info.brand = _text(item.get("title")), _text(item.get("brand"))
    info.sku, info.description = _text(item.get("sku")), _text(item.get("description"))
    path = item.get("categoryPath")
    info.category = _text(path[-1]) if isinstance(path, list) and path else None
    if color := _text((item.get("characteristics") or {}).get("Цвет")):
        info.colors.append(color)
    if (urlsplit(url).hostname or "").endswith("ozon.ru"):  # ozon.kz has its own prices
        _price(out, item.get("price"), item.get("currency"))
    _images(out, item.get("images"))
    for v in _dicts(item.get("allVariants")) or _dicts(item.get("variants")):
        if "размер" in str(v.get("aspect")).lower():
            _add_size(out, v.get("value"), v.get("isAvailable"))

    table = item.get("sizeTable") if isinstance(item.get("sizeTable"), dict) else {}
    # Ozon gives one row per measure; turn it into one row per size.
    measures = [(_text(r.get("name")) or "", [_text(v) or "" for v in r.get("values") or []])
                for r in _dicts(table.get("rows"))]
    if measures and len({len(values) for _, values in measures}) == 1:
        size_table = ms.make_table(
            [name for name, _ in measures],
            [list(row) for row in zip(*(values for _, values in measures), strict=True)],
            source="api", context="Таблица размеров Ozon", title=_text(table.get("title")))
        if size_table:
            out.size_tables.append(size_table)
    _images(out, table.get("images"), "size_chart")

    out.fit.model_size = _text(item.get("modelSize")) or out.fit.model_size
    if m := re.search(r"Рост\D{0,5}(1[4-9]\d|2[01]\d)", _text(item.get("modelParams")) or ""):
        out.fit.model_height_cm = float(m.group(1))
    fit = item.get("sizeFit") if isinstance(item.get("sizeFit"), dict) else {}
    if answer := _text(fit.get("topAnswer")):
        share = _text(fit.get("topAnswerPercentage"))
        out.fit.notes.append(f"Покупатели Ozon о размере: {answer}"
                             + (f" ({share}% ответов)" if share else ""))


def fill_temu(item: dict[str, Any], out: ImportedProduct, url: str) -> None:
    info = out.product
    _specs(out, item.get("specifications"))
    info.title, info.category = _text(item.get("title")), _text(item.get("category"))
    info.sku, info.description = _text(item.get("goodsId")), _text(item.get("description"))
    _price(out, item.get("price"), item.get("currency"))
    _images(out, item.get("images"))
    for v in _dicts(item.get("variants")):
        props = v.get("properties")
        for key, value in props.items() if isinstance(props, dict) else []:
            if re.search(r"size|размер", key, re.I):
                _add_size(out, value)
            elif re.search(r"colou?r|цвет", key, re.I) and (color := _text(value)):
                info.colors.append(color)


def fill_dewu(item: dict[str, Any], out: ImportedProduct, url: str) -> None:
    info = out.product
    info.title = _text(item.get("poizonTitle")) or _text(item.get("title"))
    info.brand, info.sku = _text(item.get("brandName")), _text(item.get("articleNumber"))
    info.category = _text(item.get("poizonCategory")) or _text(item.get("categoryName"))
    _price(out, item.get("lowestAskCny"), "CNY")
    _images(out, item.get("images"))
    for s in _dicts(item.get("sizes")):
        _add_size(out, s.get("size"))
    if advice := _text(item.get("poizonFitAdvice")):
        out.fit.notes.append(f"Совет POIZON по размеру: {advice}")


# ---------- which reader ----------


def _host_is(host: str, *domains: str) -> bool:
    return any(host == d or host.endswith("." + d) for d in domains)


def pick_actor(url: str) -> Actor | None:
    """Apify actor for the link. None when the link does not name one exact product."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if _host_is(host, "ozon.ru", "ozon.kz"):
        m = re.search(r"/product/(?:[^/]*-)?(\d{5,})/?$", parts.path)
        if m is None:
            return None
        sku = m.group(1)
        # ozon.ru for ozon.kz links too: the actor has the size guide only there.
        return Actor("nice_dev~ozon-products-scraper",
                     {"productIds": [sku], "storefront": "ru", "maxItems": 1,
                      "extractDetails": True, "includeSizeTable": True,
                      "includeAllVariants": True},
                     lambda item: _text(item.get("sku")) == sku
                     and item.get("status") != "not_found", fill_ozon)
    if _host_is(host, "temu.com"):
        m = re.search(r"-g-(\d+)\.html|[?&]goods_id=(\d+)", url)
        if m is None:
            return None
        goods = m.group(1) or m.group(2)
        return Actor("memo23~temu-scraper", {"productUrls": [url], "maxItems": 1},
                     lambda item: _text(item.get("goodsId")) == goods, fill_temu)
    if _host_is(host, "dewu.com", "dw4.co"):  # dw4.co: "share" links of the Dewu app
        m = re.search(r"[?&]spuId=(\d+)", url)
        spu = m.group(1) if m else None
        return Actor("zen-studio~dewu-poizon-scraper",
                     {"queries": [url], "maxResultsPerQuery": 1, "includeBuyerReviews": False},
                     # A share link has no id: the actor must have opened it, not searched.
                     lambda item: _text(item.get("spuId")) == spu if spu
                     else item.get("inputType") in ("link", "dewu_id", "poizon_id"), fill_dewu)
    return None


async def _apify(
    client: httpx.AsyncClient, actor: Actor, url: str, token: str
) -> ImportedProduct | None:
    r = await client.post(
        APIFY_URL.format(actor=actor.name),
        params={"timeout": APIFY_TIMEOUT - 5, "maxItems": 1,
                "maxTotalChargeUsd": APIFY_MAX_CHARGE_USD},
        headers={"Authorization": f"Bearer {token}"}, json=actor.body, timeout=APIFY_TIMEOUT,
    )
    r.raise_for_status()
    item = next((i for i in _dicts(r.json()) if actor.is_same(i)), None)
    if item is None:
        return None
    out = ImportedProduct(status="partial", message="", source=Source(url=url, final_url=url))
    actor.fill(item, out, url)
    out.source.methods.append("apify")
    html_extract.finish(out)
    return out


async def _firecrawl(client: httpx.AsyncClient, url: str, key: str) -> ImportedProduct | None:
    r = await client.post(
        FIRECRAWL_URL, headers={"Authorization": f"Bearer {key}"},
        json={"url": url, "formats": ["rawHtml"], "onlyMainContent": False, "proxy": "auto",
              "timeout": (FIRECRAWL_TIMEOUT - 5) * 1000},
        timeout=FIRECRAWL_TIMEOUT,
    )
    r.raise_for_status()
    answer = r.json()
    data = answer.get("data") if isinstance(answer, dict) else None
    if not isinstance(data, dict) or not isinstance(page := data.get("rawHtml"), str):
        return None
    meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    if meta.get("statusCode") != 200:
        return None
    final_url = _text(meta.get("url")) or url
    out = ImportedProduct(status="partial", message="", source=Source(url=url, final_url=final_url))
    check_page(url, 200, final_url, page, out, html=page[:MAX_HTML])
    out.source.methods.append("firecrawl")
    return out


async def read(
    client: httpx.AsyncClient, url: str, settings: Settings, redis: Redis | None
) -> ImportedProduct | None:
    actor = pick_actor(url)
    token = settings.apify_api_token.get_secret_value()
    key = settings.firecrawl_api_key.get_secret_value()
    host = urlsplit(url).hostname or ""
    if actor and token:
        service = "apify"
    elif key and FIRECRAWL_HOSTS.search(host):
        service = "firecrawl"
    else:
        return None
    try:
        if redis is not None:
            await rate_limit.hit(redis, "import_paid", "all", settings.import_paid_limit_per_day,
                                 24 * 3600)
        if service == "apify":
            assert actor is not None
            out = await _apify(client, actor, url, token)
        else:
            out = await _firecrawl(client, url, key)
    except HTTPException:
        log.warning("paid import: daily limit reached")
        return None
    except (httpx.HTTPError, ImportFailure, ValueError) as exc:
        code = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
        log.warning("paid import failed", extra={"data": {
            "service": service, "host": host, "error": type(exc).__name__, "http_status": code}})
        return None
    return out if out is not None and out.has_product_data else None
