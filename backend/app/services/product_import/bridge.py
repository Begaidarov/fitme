"""The import engine as used by the form preview, the analysis and the try-on.

One cached ImportedProduct per link serves all three: the preview reads the shop,
the analysis and the try-on reuse the cache (the analysis may add OCR on top).
"""

from typing import Any

from redis.asyncio import Redis

from app.core.config import get_settings
from app.schemas.product_import import ImportedProduct
from app.services.product_import import engine, remote
from app.services.product_import.browser import make_browser
from app.services.product_import.ocr import make_ocr_engine
from app.services.product_page import MAX_PHOTOS, ProductPage, pick_photos

READ = ("ok", "partial")
MAX_CHART_PHOTOS = 2
_runtime: dict[str, Any] = {}


def _queue() -> remote._Queue:
    if "queue" not in _runtime:
        _runtime["queue"] = remote.make_queue(get_settings().redis_url)
    return _runtime["queue"]


def browser() -> Any:
    """One headless-browser renderer per process (None when off or not installed);
    with IMPORT_WORKER_ENABLED the pages render in the import worker."""
    if "browser" not in _runtime:
        settings = get_settings()
        if settings.import_browser_enabled and settings.import_worker_enabled:
            _runtime["browser"] = remote.RemoteRenderer(_queue())
        else:
            _runtime["browser"] = make_browser(settings.import_browser_enabled,
                                               engine.USER_AGENT)
    return _runtime["browser"]


def ocr_engine() -> Any:
    """One OCR engine per process: models load on first use (None when off);
    with IMPORT_WORKER_ENABLED the photos are read in the import worker."""
    if "ocr" not in _runtime:
        settings = get_settings()
        if settings.import_ocr_enabled and settings.import_worker_enabled:
            _runtime["ocr"] = remote.RemoteOcr(_queue())
        else:
            _runtime["ocr"] = make_ocr_engine(settings.import_ocr_enabled)
    return _runtime["ocr"]


async def fetch_product(
    url: str | None, *, redis: Redis | None, ocr: bool = False
) -> ImportedProduct | None:
    if not url or not url.strip():
        return None
    settings = get_settings()
    use_ocr = ocr and settings.import_ocr_enabled
    return await engine.import_product(
        url[:2000],
        settings=settings,
        redis=redis,
        ocr=use_ocr,
        browser=browser(),
        ocr_engine=ocr_engine() if use_ocr else None,
    )


def is_read(result: ImportedProduct | None) -> bool:
    return result is not None and result.status in READ


# ---------- for Claude ----------

KIND_RU = {
    "garment": "замеры ИЗДЕЛИЯ (сама вещь, измеренная плоско), это не мерки тела",
    "body": "ПАРАМЕТРЫ ТЕЛА покупателя, на которые рассчитан размер",
    "unknown": "в источнике не сказано, замеры это изделия или тела",
}
SOURCE_RU = {
    "api": "данные маркетплейса",
    "html": "таблица на странице",
    "jsonld": "разметка страницы",
    "ocr": "распознано с фото товара — цифры могут быть с ошибками",
}
AVAILABILITY_RU = {"in_stock": "есть", "out_of_stock": "нет в наличии", "preorder": "предзаказ"}
MISSING_RU = {"sizes": "списка размеров", "size_table": "таблицы размеров",
              "materials": "состава"}


def to_prompt_lines(r: ImportedProduct) -> list[str]:
    p, fit = r.product, r.fit
    lines: list[str] = []
    for label, value in (("Название", p.title), ("Бренд", p.brand), ("Категория", p.category),
                         ("Артикул", p.sku)):
        if value:
            lines.append(f"{label}: {value}")
    if p.colors:
        lines.append("Цвета: " + ", ".join(p.colors[:12]))
    if p.materials:
        lines.append("Состав: " + ", ".join(
            f"{m.name} {m.percent:g}%" if m.percent is not None else m.name for m in p.materials))
    elif p.composition_text:
        lines.append(f"Состав: {p.composition_text}")
    if r.price:
        lines.append(f"Цена: {r.price.amount:g} {r.price.currency or ''}".rstrip())
    if r.sizes:
        lines.append("Размеры в продаже: " + ", ".join(
            f"{s.label} ({AVAILABILITY_RU[s.availability]})" if s.availability in AVAILABILITY_RU
            else s.label for s in r.sizes[:40]))
    if fit.fit_type:
        lines.append(f"Посадка: {fit.fit_type}")
    if fit.model_height_cm:
        lines.append(f"Рост модели на фото: {fit.model_height_cm:g} см")
    if fit.model_size:
        lines.append(f"Размер на модели: {fit.model_size}")
    for t in r.size_tables:
        why = "; ".join(t.evidence)
        lines.append(f"Таблица размеров — {KIND_RU[t.measurement_type]} (единицы: "
                     f"{t.unit or 'не указаны'}; источник: {SOURCE_RU[t.source]}; почему так "
                     f"решено: {why}):")
        if t.headers:
            lines.append(" | ".join(t.headers))
        lines.extend(" | ".join(row) for row in t.rows)
    if p.description:
        lines.append(f"Описание: {p.description}")
    if fit.notes:
        lines.append("Текст со страницы про размеры и посадку:")
        lines.extend(f"- {n}" for n in fit.notes)
    lines.extend(r.reviews)
    lacking = [MISSING_RU[m] for m in r.missing if m in MISSING_RU]
    if lacking:
        lines.append("На странице нет: " + ", ".join(lacking) + ".")
    return lines


def analysis_photo_urls(r: ImportedProduct) -> list[str]:
    """Size-chart photos first, then the first and last gallery photos."""
    charts = [i.url for i in r.images if i.kind == "size_chart"][:MAX_CHART_PHOTOS]
    gallery = [i.url for i in r.images if i.kind == "product" and i.url not in charts]
    return charts + pick_photos(gallery)[: MAX_PHOTOS - len(charts)]


def garment_photo_urls(r: ImportedProduct, n: int) -> list[str]:
    """Photos of the item itself for the try-on: never a size chart."""
    return [i.url for i in r.images if i.kind == "product"][:n]


def as_page(r: ImportedProduct) -> ProductPage:
    return ProductPage(
        r.source.marketplace or "web",
        r.product.title,
        to_prompt_lines(r),
        analysis_photo_urls(r),
        category=r.product.category,
    )
