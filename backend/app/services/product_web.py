"""Any other shop: read the product page by the buyer's link. Best-effort.

The link comes from the buyer, so every request (and every redirect) goes only
to public internet addresses: private, loopback and link-local hosts are refused
(no SSRF into the backend's own network). Sites that refuse automated requests
are not worked around; the analysis then asks the buyer for screenshots.
"""

import asyncio
import html
import ipaddress
import json
import logging
import re
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx

log = logging.getLogger(__name__)

MAX_HTML = 3_000_000  # characters of HTML that are parsed
MAX_REDIRECTS = 3
MAX_TEXT_LINES = 60
MAX_TEXT_CHARS = 4000
MAX_PHOTOS = 3

# Lines about size and fit, in Russian and English.
SIZE_LINE_RE = re.compile(
    r"size|fit\b|fits\b|chest|bust|waist|hip|length|sleeve|inseam|model|height|\bcm\b|"
    r"composition|fabric|material|insole|"
    r"размер|посадк|груд|тали|бедр|длин|рукав|рост|модел|состав|материал|\bсм\b|замер|"
    r"обхват|стельк|полнот|\d\s?%",
    re.I,
)
TABLE_ROW_RE = re.compile(r"\S \| .*\d")  # "S | 90-95 | 76" — a size table row
BLOCK_TAGS_RE = re.compile(r"</?(?:p|div|li|ul|ol|h\d|br|tr|section|article|dd|dt)\b[^>]*>", re.I)


class UnsafeUrlError(ValueError):
    pass


async def check_public_url(url: str) -> None:
    """Raise UnsafeUrlError unless url is http(s) on a standard port of a public host."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise UnsafeUrlError("not an http(s) link")
    if parts.port not in (None, 80, 443):
        raise UnsafeUrlError("non-standard port")
    if parts.username or parts.password:
        raise UnsafeUrlError("credentials in the link")
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(
            parts.hostname, parts.port or (443 if parts.scheme == "https" else 80)
        )
    except OSError as exc:
        raise UnsafeUrlError("host not found") from exc
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise UnsafeUrlError("private address")


async def get_public(client: httpx.AsyncClient, url: str) -> httpx.Response | None:
    """GET that follows redirects itself, checking every hop. None on any refusal."""
    for _ in range(MAX_REDIRECTS + 1):
        try:
            await check_public_url(url)
        except UnsafeUrlError as exc:
            log.info("web page refused", extra={"data": {"reason": str(exc)}})
            return None
        r = await client.get(url, follow_redirects=False)
        if r.is_redirect and r.headers.get("location"):
            url = urljoin(url, r.headers["location"])
            continue
        return r
    return None


async def fetch_web(client: httpx.AsyncClient, url: str) -> Any:
    """ProductPage for any shop link, or None if it can't be read."""
    r = await get_public(client, url)
    if r is None or r.status_code != 200:
        if r is not None:
            log.info("web page status", extra={"data": {"status": r.status_code}})
        return None
    if "html" not in r.headers.get("content-type", "html"):
        return None
    return parse_web_html(r.text[:MAX_HTML], str(r.url))


def _json_ld(page_html: str) -> list[dict[str, Any]]:
    """Product objects from <script type="application/ld+json"> blocks."""
    out: list[dict[str, Any]] = []

    def walk(node: Any) -> None:
        if isinstance(node, list):
            for x in node:
                walk(x)
        elif isinstance(node, dict):
            kind = node.get("@type")
            kinds = kind if isinstance(kind, list) else [kind]
            if "Product" in kinds or "ProductGroup" in kinds:
                out.append(node)
            for key in ("@graph", "hasVariant", "mainEntity"):
                if key in node:
                    walk(node[key])

    for m in re.finditer(
        r"<script[^>]+application/ld\+json[^>]*>(.*?)</script>", page_html, re.S | re.I
    ):
        try:
            walk(json.loads(m.group(1).strip()))
        except ValueError:
            continue
    return out


def _meta(page_html: str, prop: str) -> str | None:
    m = re.search(
        rf'<meta[^>]+(?:property|name)=["\']{re.escape(prop)}["\'][^>]+content=["\']([^"\']*)',
        page_html,
        re.I,
    ) or re.search(
        rf'<meta[^>]+content=["\']([^"\']*)["\'][^>]+(?:property|name)=["\']{re.escape(prop)}["\']',
        page_html,
        re.I,
    )
    return html.unescape(m.group(1)).strip() or None if m else None


def page_text_lines(page_html: str) -> list[str]:
    """Visible text lines that talk about size and fit, plus size-table rows."""
    body = re.sub(
        r"<(script|style|noscript|svg|template)\b.*?</\1>", " ", page_html, flags=re.S | re.I
    )
    body = re.sub(r"</t[dh]>", " | ", body, flags=re.I)
    body = BLOCK_TAGS_RE.sub("\n", body)
    body = html.unescape(re.sub(r"<[^>]+>", " ", body))
    out: list[str] = []
    seen: set[str] = set()
    total = 0
    for raw in body.split("\n"):
        line = re.sub(r"\s+", " ", raw).strip(" |")
        if not 3 <= len(line) <= 300 or line.lower() in seen:
            continue
        if not (SIZE_LINE_RE.search(line) or TABLE_ROW_RE.search(line)):
            continue
        seen.add(line.lower())
        out.append(line)
        total += len(line)
        if len(out) >= MAX_TEXT_LINES or total >= MAX_TEXT_CHARS:
            break
    return out


def _as_text(v: Any) -> str | None:
    if isinstance(v, dict):
        v = v.get("name") or v.get("value")
    if isinstance(v, list):
        v = ", ".join(str(x.get("name", x) if isinstance(x, dict) else x) for x in v)
    if not v:
        return None
    plain = html.unescape(re.sub(r"<[^>]+>", " ", str(v)))
    return re.sub(r"\s+", " ", plain).strip() or None


def parse_web_html(page_html: str, url: str) -> Any:
    from app.services.product_page import ProductPage, _clip

    products = _json_ld(page_html)
    p = products[0] if products else {}
    title = _as_text(p.get("name")) or _meta(page_html, "og:title")
    lines: list[str] = []
    if title:
        lines.append(f"Название: {title}")
    for label, value in (
        ("Бренд", p.get("brand")),
        ("Категория", p.get("category")),
        ("Цвет", p.get("color")),
        ("Материал", p.get("material")),
        ("Размер (из разметки)", p.get("size")),
    ):
        if text := _as_text(value):
            lines.append(f"{label}: {text}")
    sizes = []
    for v in p.get("hasVariant") or []:
        if isinstance(v, dict) and (s := _as_text(v.get("size"))) and s not in sizes:
            sizes.append(s)
    if sizes:
        lines.append("Размеры вариантов: " + ", ".join(sizes[:30]))
    desc = _as_text(p.get("description")) or _meta(page_html, "og:description")
    if desc:
        lines.append("Описание: " + _clip(desc))
    if text_lines := page_text_lines(page_html):
        lines.append("Текст со страницы про размеры и посадку:")
        lines.extend(f"- {line}" for line in text_lines)
    if not title and not text_lines:
        return None

    photos: list[str] = []
    images = p.get("image")
    for img in images if isinstance(images, list) else [images]:
        src = img.get("url") if isinstance(img, dict) else img
        if isinstance(src, str):
            photos.append(urljoin(url, src))
    if og := _meta(page_html, "og:image"):
        photos.append(urljoin(url, og))
    photos = [x for i, x in enumerate(photos) if x.startswith("http") and x not in photos[:i]]

    host = (urlsplit(url).hostname or "").removeprefix("www.")
    return ProductPage(
        host or "web",
        title,
        lines,
        photos[:MAX_PHOTOS],
        category=_as_text(p.get("category")),
    )
