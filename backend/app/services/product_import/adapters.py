"""ProductAdapter: one interface for every source of a product card.

An adapter fills an ImportedProduct (status is decided later by the engine) or
raises ImportFailure with a status. Adapters never retry around a refusal.
"""

import asyncio
import re
from dataclasses import dataclass, field
from typing import Any, ClassVar, Protocol

import httpx
from redis.asyncio import Redis

from app.schemas.product_import import (
    Image,
    ImportedProduct,
    ImportStatus,
    Price,
    SizeOption,
)
from app.services import product_page as pp
from app.services.product_import import html_extract
from app.services.product_import import measurements as ms
from app.services.product_import.policy import (
    BLOCK_MARKERS,
    looks_blocked,
    looks_like_home,
    looks_like_login,
)
from app.services.product_web import MAX_HTML, get_public


class ImportFailure(Exception):  # noqa: N818 — a result, not a programming error
    def __init__(self, status: ImportStatus, message: str, http_status: int | None = None):
        super().__init__(message)
        self.status = status
        self.message = message
        self.http_status = http_status


@dataclass
class FetchContext:
    client: httpx.AsyncClient
    redis: Redis | None = None
    browser: Any = None  # optional BrowserRenderer
    notes: list[str] = field(default_factory=list)


class ProductAdapter(Protocol):
    name: ClassVar[str]
    respects_robots: ClassVar[bool]

    def matches(self, url: str) -> bool: ...

    async def fetch(self, ctx: FetchContext, url: str, out: ImportedProduct) -> None: ...


# ---------- Wildberries: public card.json on the WB CDN ----------


class WildberriesAdapter:
    name = "wildberries"
    respects_robots = False  # static JSON on the CDN, not a site page

    def matches(self, url: str) -> bool:
        return bool(pp.WB_RE.match(url))

    async def fetch(self, ctx: FetchContext, url: str, out: ImportedProduct) -> None:
        m = pp.WB_RE.match(url)
        assert m
        nm = int(m.group(1))
        hit = await pp.fetch_wb_card(ctx.client, nm)
        if hit is None:
            raise ImportFailure("not_found", "Wildberries не отдал карточку этого товара")
        host, card = hit
        fill_from_wb_card(card, out, nm=nm)
        # Sellers often put the size chart among the last gallery photos (OCR looks there).
        out.images = [Image(url=u) for u in pp.wb_photo_urls(host, nm, card)]
        imt = card.get("imt_id")
        if isinstance(imt, int):
            data = await pp._first_json(
                ctx.client, [f"https://{h}/feedbacks/v1/{imt}" for h in pp.WB_FEEDBACK_HOSTS]
            )
            if isinstance(data, dict):
                out.reviews = pp.summarize_wb_feedbacks(data, nm)
        out.source.marketplace = "wildberries"
        out.source.methods.append("api")
        html_extract.finish(out)


def fill_from_wb_card(card: dict[str, Any], out: ImportedProduct, *, nm: int | None = None) -> None:
    info = out.product
    info.title = card.get("imt_name") or None
    info.brand = (card.get("selling") or {}).get("brand_name") or None
    info.category = card.get("subj_name") or None
    info.sku = str(nm) if nm else (str(card["nm_id"]) if card.get("nm_id") else None)
    if card.get("description"):
        info.description = pp._clip(card["description"])
    if color := card.get("nm_colors_names"):
        info.colors = [c.strip() for c in str(color).split(",") if c.strip()]

    options = {o.get("name"): o.get("value") for o in card.get("options") or []
               if isinstance(o, dict) and o.get("name") and o.get("value")}
    comp = ", ".join(c["name"] for c in card.get("compositions") or []
                     if isinstance(c, dict) and c.get("name"))
    comp = comp or options.get("Состав") or ""
    if comp:
        info.composition_text = comp
        info.materials = ms.parse_materials(comp) or [
            ms.Material(name=x.strip()) for x in re.split(r"[,;]", comp) if x.strip()
        ]

    table = card.get("sizes_table") or {}
    props, values = table.get("details_props") or [], table.get("values") or []
    if props and values:
        rows = [[str(v.get("tech_size", "")), *map(str, v.get("details") or [])]
                for v in values if isinstance(v, dict)]
        size_table = ms.make_table(["Размер", *map(str, props)], rows, source="api",
                                   context="Таблица размеров продавца Wildberries")
        if size_table:
            out.size_tables.append(size_table)
        for row in rows:
            if row[0] and row[0] != "0":
                out.sizes.append(SizeOption(label=row[0]))

    fit_text = "\n".join(f"{k}: {v}" for k, v in options.items())
    out.fit = ms.extract_fit(fit_text)
    for key in ("Рост модели на фото", "Рост модели"):
        if key in options and out.fit.model_height_cm is None:
            if m := re.search(r"(1[4-9]\d|2[0-1]\d)", str(options[key])):
                out.fit.model_height_cm = float(m.group(1))
    for key in ("Размер на модели", "Размер товара на модели"):
        if key in options and not out.fit.model_size:
            out.fit.model_size = str(options[key]).strip()[:20]
    for key in ("Покрой", "Тип посадки", "Силуэт", "Фасон"):
        if key in options and not out.fit.fit_type:
            out.fit.fit_type = str(options[key]).strip()[:60]


# ---------- Kaspi: JSON the product page embeds for its own front-end ----------


class KaspiAdapter:
    name = "kaspi"
    respects_robots = True

    def matches(self, url: str) -> bool:
        return bool(pp.KASPI_RE.match(url))

    async def fetch(self, ctx: FetchContext, url: str, out: ImportedProduct) -> None:
        m = pp.KASPI_RE.match(url)
        assert m
        reviews = asyncio.create_task(
            pp._fetch_kaspi_reviews(ctx.client, m.group(1).rsplit("-", 1)[-1])
        )
        try:
            r = await pp.get_kaspi_page(ctx.client, m.group(1))
            if r is None:
                raise ImportFailure("unsupported", "Kaspi перенаправил на другой сайт")
            check_response(r)
            fill_from_kaspi_html(r.text, out)
            out.reviews = await reviews
        finally:
            reviews.cancel()
        out.product.sku = out.product.sku or m.group(1).rsplit("-", 1)[-1]
        out.source.marketplace = "kaspi"
        out.source.final_url = str(r.url)
        out.source.methods.append("api")
        if not out.has_product_data:
            raise_if_blocked(r)
        html_extract.finish(out)


def fill_from_kaspi_html(page_html: str, out: ImportedProduct) -> None:
    item = pp._component(page_html, "item")
    if not isinstance(item, dict):
        return
    card = item.get("card") or {}
    info = out.product
    info.title = card.get("title") or None
    crumbs = [b.get("title") for b in item.get("breadcrumbs") or []
              if isinstance(b, dict) and b.get("title")]
    info.category = crumbs[-1] if crumbs else None
    if item.get("description"):
        info.description = pp._clip(item["description"])
    specs: dict[str, str] = {}
    for group in item.get("specifications") or []:
        for feat in group.get("features") or [] if isinstance(group, dict) else []:
            vals = [v.get("value") for v in feat.get("featureValues") or [] if v.get("value")]
            if feat.get("name") and vals:
                specs[feat["name"]] = ", ".join(vals)
    info.brand = specs.get("Бренд") or card.get("brand") or None
    if color := specs.get("Цвет"):
        info.colors = [color]
    if comp := specs.get("Состав") or specs.get("Материал"):
        info.composition_text = comp
        info.materials = ms.parse_materials(comp) or [
            ms.Material(name=x.strip()) for x in comp.split(",") if x.strip()
        ]
    out.fit = ms.extract_fit("\n".join(f"{k}: {v}" for k, v in specs.items()))
    if not out.fit.fit_type:
        out.fit.fit_type = specs.get("Силуэт") or specs.get("Покрой") or None
    for label in pp._kaspi_sizes(pp._component(page_html, "configurator")):
        out.sizes.append(SizeOption(label=label))
    price = card.get("price") if isinstance(card.get("price"), int | float) else None
    if price and price > 0:
        out.price = Price(amount=float(price), currency="KZT")
    for img in item.get("galleryImages") or []:
        if isinstance(img, dict) and img.get("large"):
            out.images.append(Image(url=img["large"]))


# ---------- any other shop: what the page publishes ----------


class GenericWebAdapter:
    name = "web"
    respects_robots = True

    def matches(self, url: str) -> bool:
        return True

    async def fetch(self, ctx: FetchContext, url: str, out: ImportedProduct) -> None:
        try:
            r = await get_public(ctx.client, url)
        except httpx.TooManyRedirects as exc:
            raise ImportFailure("blocked", "Магазин перенаправляет запрос по кругу и не "
                                "отдаёт карточку") from exc
        if r is None:
            raise ImportFailure("invalid_url", "Ссылка ведёт на непубличный адрес")
        check_response(r)
        out.source.final_url = str(r.url)
        if "html" not in r.headers.get("content-type", "html"):
            raise ImportFailure("unsupported", "По ссылке не страница, а файл")
        check_page(url, r.status_code, str(r.url), r.text, out, html=r.text[:MAX_HTML])
        if not out.has_product_data:
            ctx.notes.append("no_product_data")


def check_page(
    requested: str, status: int, final_url: str, body: str, out: ImportedProduct, *, html: str
) -> None:
    """Extract product data from a 200 page, or raise when it is a sign-in / protection page."""
    if looks_like_login(requested, final_url):
        raise ImportFailure("unsupported", "Магазин показывает карточку только после входа в "
                            "аккаунт. Пришлите скриншоты карточки и таблицы размеров.")
    if looks_like_home(requested, final_url):
        raise ImportFailure("unsupported", "Магазин вместо карточки открыл свою главную страницу. "
                            "Пришлите скриншоты карточки и таблицы размеров.")
    html_extract.extract(html, final_url, out)
    resp = httpx.Response(status, text=body, request=httpx.Request("GET", final_url))
    if not out.has_product_data:
        raise_if_blocked(resp)
        return
    # Only an <h1> was found (no markup for machines): it may be the protection page's heading.
    machine = {"jsonld", "opengraph", "api"} & set(out.source.methods)
    title = out.product.title or ""
    if not machine and not out.size_tables and BLOCK_MARKERS.search(title):
        raise_if_blocked(resp)


def check_response(r: httpx.Response) -> None:
    if r.status_code in (404, 410):
        raise ImportFailure("not_found", "Карточка не найдена: страница удалена или ссылка неверна",
                            r.status_code)
    if r.status_code != 200:
        if looks_blocked(r.status_code, r.text, str(r.url)):
            raise ImportFailure("blocked", "Магазин не пускает автоматические запросы",
                                r.status_code)
        raise ImportFailure("error", f"Магазин ответил ошибкой {r.status_code}", r.status_code)


def raise_if_blocked(r: httpx.Response) -> None:
    if looks_blocked(r.status_code, r.text, str(r.url)):
        raise ImportFailure("blocked", "Магазин показал проверку «вы не робот» вместо карточки",
                            r.status_code)


ADAPTERS: tuple[ProductAdapter, ...] = (WildberriesAdapter(), KaspiAdapter(), GenericWebAdapter())


def pick_adapter(url: str) -> ProductAdapter:
    return next(a for a in ADAPTERS if a.matches(url))
