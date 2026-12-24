"""Product data a page publishes for anyone: JSON-LD, OpenGraph, HTML size tables, text.

No site-specific private data: only schema.org markup (published by shops for
machines), meta tags and what a visitor sees on the page.
"""

import html
import re
from typing import Any
from urllib.parse import urljoin

from app.schemas.product_import import (
    Availability,
    Image,
    ImportedProduct,
    Price,
    SizeOption,
    Variant,
)
from app.services.product_import import measurements as ms
from app.services.product_import import shop_markup
from app.services.product_page import _clip, classify_garment
from app.services.product_web import TABLE_ROW_RE, _as_text, _json_ld, _meta, page_text_lines

MAX_IMAGES = 12
MAX_NOTES = 30
MAX_VARIANTS = 200
SIZE_CHART_IMG_RE = re.compile(
    r"size.?(?:chart|guide)|sizechart|размер|尺码|尺寸|talla|beden", re.I
)
COMPOSITION_RE = re.compile(
    r"(?:composition|material|fabric|shell|coating|lining|outer|filling|состав|материал|"
    r"верх|подкладка|наполнитель|成分|面料|里料)\s*:?\s*([^\n]{3,200})", re.I
)
AVAILABILITY = {
    "instock": "in_stock",
    "instoreonly": "in_stock",
    "limitedavailability": "in_stock",
    "onlineonly": "in_stock",
    "outofstock": "out_of_stock",
    "soldout": "out_of_stock",
    "discontinued": "out_of_stock",
    "preorder": "preorder",
    "presale": "preorder",
    "backorder": "preorder",
}


def availability(value: Any) -> Availability:
    if not isinstance(value, str):
        return "unknown"
    key = value.rsplit("/", 1)[-1].replace(" ", "").replace("_", "").lower()
    return AVAILABILITY.get(key, "unknown")  # type: ignore[return-value]


def _offer(offers: Any) -> dict[str, Any]:
    if isinstance(offers, list):
        offers = next((o for o in offers if isinstance(o, dict)), {})
    return offers if isinstance(offers, dict) else {}


def _price(offer: dict[str, Any]) -> Price | None:
    raw = offer.get("price", offer.get("lowPrice"))
    if raw is None:
        specs = offer.get("priceSpecification")
        specs = [s for s in (specs if isinstance(specs, list) else [specs]) if isinstance(s, dict)]
        # ListPrice / StrikethroughPrice is the price before the discount.
        spec = next((s for s in specs if not re.search(
            "ListPrice|Strikethrough", str(s.get("priceType")))), None)
        if spec:
            raw = spec.get("price")
            offer = {"priceCurrency": spec.get("priceCurrency", offer.get("priceCurrency"))}
    try:
        amount = float(str(raw).replace(",", ".").replace(" ", ""))
    except (TypeError, ValueError):
        return None  # no price is "unknown", never 0
    if amount <= 0:
        return None
    currency = offer.get("priceCurrency")
    return Price(amount=amount, currency=currency if isinstance(currency, str) else None)


def _image_urls(value: Any, base: str) -> list[str]:
    out = []
    for img in value if isinstance(value, list) else [value]:
        src = img.get("url") or img.get("contentUrl") if isinstance(img, dict) else img
        if isinstance(src, str) and src.strip():
            out.append(urljoin(base, src.strip()))
    return out


def _sku(node: dict[str, Any]) -> str | None:
    for key in ("sku", "mpn", "productID", "gtin13", "gtin14", "gtin12", "gtin8", "gtin"):
        if (v := node.get(key)) and isinstance(v, str | int):
            return str(v)
    return None


def _size_labels(value: Any) -> list[str]:
    return [t for v in (value if isinstance(value, list) else [value]) if (t := _as_text(v))]


def from_json_ld(page_html: str, url: str, out: ImportedProduct) -> bool:
    products = _json_ld(page_html)
    if not products:
        return False
    # A ProductGroup carries the shared fields; its variants are the Products in hasVariant.
    group = next((p for p in products if "ProductGroup" in str(p.get("@type"))), products[0])
    p = group
    info = out.product
    info.title = info.title or _as_text(p.get("name"))
    info.brand = info.brand or _as_text(p.get("brand"))
    info.category = info.category or _as_text(p.get("category"))
    if desc := _as_text(p.get("description")):
        info.description = info.description or _clip(desc)
    info.sku = info.sku or _sku(p) or _as_text(p.get("productGroupID"))
    if color := _as_text(p.get("color")):
        info.colors.append(color)
    if material := _as_text(p.get("material")):
        info.composition_text = info.composition_text or material
        info.materials = info.materials or ms.parse_materials(material) or [
            ms.Material(name=material)
        ]

    offer = _offer(p.get("offers"))
    out.price = out.price or _price(offer)
    if out.availability == "unknown":
        out.availability = availability(offer.get("availability"))
    for src in _image_urls(p.get("image"), url):
        out.images.append(Image(url=src))

    variants = [v for v in p.get("hasVariant") or [] if isinstance(v, dict)]
    if not variants and len(products) > 1 and group is not products[0]:
        variants = [v for v in products if v is not group]
    for v in variants[:MAX_VARIANTS]:
        voffer = _offer(v.get("offers"))
        images = _image_urls(v.get("image"), url)
        labels = _size_labels(v.get("size"))
        variant = Variant(
            sku=_sku(v),
            color=_as_text(v.get("color")),
            size=labels[0] if labels else None,
            price=_price(voffer),
            # One stock state for a whole list of sizes says nothing about each of them.
            availability=availability(voffer.get("availability")) if len(labels) < 2
            else "unknown",
            image=images[0] if images else None,
        )
        out.variants.append(variant)
        out.variants.extend(variant.model_copy(update={"size": s}) for s in labels[1:])
        if variant.color and variant.color not in info.colors:
            info.colors.append(variant.color)
        if variant.image:
            out.images.append(Image(url=variant.image))
    if out.price is None:
        out.price = next((v.price for v in out.variants if v.price), None)
    if out.availability == "unknown" and out.variants:
        states = {v.availability for v in out.variants}
        if "in_stock" in states:
            out.availability = "in_stock"
        elif states == {"out_of_stock"}:
            out.availability = "out_of_stock"
    sizes: dict[str, set[str]] = {}
    for label in _size_labels(p.get("size")) if not variants else []:
        sizes.setdefault(label, set()).add("unknown")
    for v in out.variants:
        if v.size:
            sizes.setdefault(v.size, set()).add(v.availability)
    for label, states in sizes.items():
        state = "in_stock" if "in_stock" in states else (
            "out_of_stock" if states == {"out_of_stock"} else "unknown")
        out.sizes.append(SizeOption(label=label, availability=state))  # type: ignore[arg-type]
    return True


def from_open_graph(page_html: str, url: str, out: ImportedProduct) -> bool:
    title = _meta(page_html, "og:title")
    image = _meta(page_html, "og:image")
    if not (title or image):
        return False
    info = out.product
    info.title = info.title or title
    info.description = info.description or (
        _clip(d) if (d := _meta(page_html, "og:description")) else None
    )
    info.brand = info.brand or _meta(page_html, "product:brand") or _meta(page_html, "og:brand")
    if image:
        out.images.append(Image(url=urljoin(url, image)))
    if out.price is None and (amount := _meta(page_html, "product:price:amount")):
        out.price = _price({"price": amount,
                            "priceCurrency": _meta(page_html, "product:price:currency")})
    if out.availability == "unknown":
        out.availability = availability(_meta(page_html, "product:availability"))
    return True


TABLE_RE = re.compile(r"<table\b[^>]*>(.*?)</table>", re.S | re.I)
ROW_RE = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.S | re.I)
CELL_RE = re.compile(r"<t([hd])\b[^>]*>(.*?)</t[hd]>", re.S | re.I)
CAPTION_RE = re.compile(r"<caption\b[^>]*>(.*?)</caption>", re.S | re.I)


def _text(fragment: str) -> str:
    plain = re.sub(r"<(script|style)\b.*?</\1>", " ", fragment, flags=re.S | re.I)
    plain = html.unescape(re.sub(r"<[^>]+>", " ", plain))
    return re.sub(r"\s+", " ", plain).strip()


def html_tables(page_html: str) -> list[ms.SizeTable]:
    tables = []
    for m in TABLE_RE.finditer(page_html):
        inner = m.group(1)
        rows = [[_text(c.group(2)) for c in CELL_RE.finditer(r.group(1))]
                for r in ROW_RE.finditer(inner)]
        rows = [r for r in rows if r]
        if len(rows) < 3:
            continue
        first_is_head = bool(re.search(r"<th\b", ROW_RE.search(inner).group(1), re.I)) or (  # type: ignore[union-attr]
            sum(bool(ms.NUMBER_RE.search(c)) for c in rows[0]) * 2 < len(rows[0])
        )
        headers, body = (rows[0], rows[1:]) if first_is_head else ([], rows)
        caption = CAPTION_RE.search(inner)
        before = _text(page_html[max(0, m.start() - 1500): m.start()])[-300:]
        context = " ".join(x for x in (_text(caption.group(1)) if caption else "", before) if x)
        table = ms.make_table(headers, body, source="html", context=context,
                              title=_text(caption.group(1)) if caption else None)
        if table:
            tables.append(table)
        if len(tables) >= 5:
            break
    return tables


IMG_RE = re.compile(r"<img\b[^>]*>", re.I)
ATTR_RE = re.compile(r'\b(src|data-src|alt)\s*=\s*["\']([^"\']+)', re.I)


def size_chart_images(page_html: str, url: str) -> list[str]:
    out = []
    for tag in IMG_RE.findall(page_html):
        attrs = {k.lower(): v for k, v in ATTR_RE.findall(tag)}
        src = attrs.get("data-src") or attrs.get("src")
        if src and not src.startswith("data:") and (
            SIZE_CHART_IMG_RE.search(attrs.get("alt", "")) or SIZE_CHART_IMG_RE.search(src)
        ):
            full = urljoin(url, html.unescape(src))
            if full.startswith("http") and full not in out:
                out.append(full)
    return out[:3]


def visible_text(page_html: str) -> str:
    body = re.sub(r"<(script|style|noscript|svg|template)\b.*?</\1>", " ", page_html,
                  flags=re.S | re.I)
    body = re.sub(r"</?(?:p|div|li|ul|ol|h\d|br|tr|section|article|dd|dt|span)\b[^>]*>", "\n",
                  body, flags=re.I)
    body = html.unescape(re.sub(r"<[^>]+>", " ", body))
    lines = (re.sub(r"[ \t\xa0]+", " ", x).strip() for x in body.split("\n"))
    return "\n".join(x for x in lines if x)[:200_000]


def extract(page_html: str, url: str, out: ImportedProduct) -> None:
    """Fill `out` from the page. Methods that found something go to out.source.methods."""
    methods = out.source.methods
    if from_json_ld(page_html, url, out):
        methods.append("jsonld")
    if from_open_graph(page_html, url, out):
        methods.append("opengraph")
    if not out.product.title and (m := re.search(r"<h1\b[^>]*>(.*?)</h1>", page_html, re.S | re.I)):
        out.product.title = _text(m.group(1))[:200] or None
        if out.product.title:
            methods.append("html")

    shop_markup.apply(page_html, url, out)
    tables = html_tables(page_html)
    text = visible_text(page_html)
    fit = ms.extract_fit(text)
    has_text_data = bool(tables or fit.model_height_cm or fit.model_size)
    if has_text_data and "html" not in methods:
        methods.append("html")
    out.size_tables.extend(tables)
    out.fit = out.fit if (out.fit.model_height_cm or out.fit.model_size) else fit
    if not out.fit.fit_type and fit.fit_type:
        out.fit.fit_type = fit.fit_type
    # Lines about size and fit as the page writes them ("runs small", "model is 175 cm…");
    # table rows are left out — they are in size_tables already.
    notes = [ln for ln in page_text_lines(page_html) if not TABLE_ROW_RE.search(ln)]
    out.fit.notes = list(dict.fromkeys([*out.fit.notes, *notes]))[:MAX_NOTES]
    if not out.product.materials:
        for m in COMPOSITION_RE.finditer(text):
            if mats := ms.parse_materials(m.group(1)):
                out.product.materials = mats
                out.product.composition_text = out.product.composition_text or m.group(1).strip()
                break
    for src in size_chart_images(page_html, url):
        out.images.append(Image(url=src, kind="size_chart"))
    finish(out)


def finish(out: ImportedProduct) -> None:
    """Dedupe images, derive garment type. Shared by every adapter."""
    seen: dict[str, Image] = {}
    for img in out.images:
        if img.url not in seen or img.kind == "size_chart":
            seen[img.url] = img
    out.images = list(seen.values())[:MAX_IMAGES]
    info = out.product
    info.colors = list(dict.fromkeys(info.colors))[:30]
    info.garment_type = info.garment_type or classify_garment(info.category) or classify_garment(  # type: ignore[assignment]
        info.title
    )
