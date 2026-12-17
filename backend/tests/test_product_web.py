import json
import uuid

import httpx
import pytest

from app.schemas.product_import import ImportedProduct, Source
from app.services import product_web as pw
from app.services.fit_analyzer import PAGE_UNAVAILABLE_NOTE, run_analysis
from app.services.product_import import bridge, engine, html_extract
from tests.conftest import FakeClaude
from tests.test_api import BUYER

LD = {
    "@context": "https://schema.org/",
    "@graph": [
        {
            "@type": "Product",
            "name": "Oversized faux leather jacket",
            "brand": {"@type": "Brand", "name": "Shop Design"},
            "color": "BURGUNDY",
            "description": (
                "Jackets &amp; Coats<br><ul><li>Spread collar</li><li>Oversized fit</li></ul>"
            ),
            "image": ["/img/1.jpg", "https://cdn.shop.test/img/2.jpg"],
        }
    ],
}
PAGE = f"""<html><head>
<meta property="og:image" content="https://cdn.shop.test/img/og.jpg">
<script type="application/ld+json">{json.dumps(LD)}</script>
<script>var tracking = "size chart tracking code";</script>
</head><body>
<nav><a href="/">Home</a><a href="/men">Men</a></nav>
<div>Model's height: 189cm / 6'2</div><div>Model is wearing: M - Chest 38-40</div>
<p>Coating: 100% Polyurethane, Lining: 100% Polyester</p>
<table><tr><th>Size</th><th>Chest, cm</th></tr>
<tr><td>S</td><td>90-95</td></tr><tr><td>M</td><td>97-102</td></tr></table>
<footer>Free delivery and returns</footer>
</body></html>"""


def test_shop_page_as_prompt_block() -> None:
    out = ImportedProduct(status="partial", message="",
                          source=Source(url="https://www.shop.test/men/jacket/prd/1",
                                        marketplace="shop.test"))
    html_extract.extract(PAGE, "https://www.shop.test/men/jacket/prd/1", out)
    engine._finalize(out)
    page = bridge.as_page(out)
    assert page.marketplace == "shop.test"
    assert page.title == "Oversized faux leather jacket"
    assert page.garment_type == "top"
    text = "\n".join(page.lines)
    assert "Бренд: Shop Design" in text
    assert "Описание: Jackets & Coats Spread collar Oversized fit" in text
    assert "Рост модели на фото: 189 см" in text and "Размер на модели: M" in text
    assert "- Model's height: 189cm / 6'2" in text
    assert "Size | Chest, cm" in text and "M | 97-102" in text
    assert "Состав: Polyurethane 100%, Polyester 100%" in text
    assert "tracking" not in text and "Home" not in text and "delivery" not in text
    assert page.photo_urls[:2] == ["https://www.shop.test/img/1.jpg",
                                   "https://cdn.shop.test/img/2.jpg"]


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/admin",
        "http://localhost:80/",
        "http://10.0.0.5/",
        "http://169.254.169.254/latest/meta-data/",
        "http://[::1]/",
        "https://example.com:8443/",
        "https://user:pw@example.com/",
        "ftp://example.com/",
    ],
)
async def test_private_and_odd_urls_refused(url) -> None:
    with pytest.raises(pw.UnsafeUrlError):
        await pw.check_public_url(url)


async def test_redirect_to_private_address_is_not_followed(monkeypatch) -> None:
    async def public_except_local(url: str) -> None:
        if "127.0.0.1" in url:
            raise pw.UnsafeUrlError("private address")

    monkeypatch.setattr(pw, "check_public_url", public_except_local)
    hits: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        hits.append(str(request.url))
        return httpx.Response(302, headers={"location": "http://127.0.0.1/secret"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        assert await pw.get_public(client, "https://shop.test/p/1") is None
    assert hits == ["https://shop.test/p/1"]


async def test_get_public_follows_safe_redirects(monkeypatch) -> None:
    async def ok(url: str) -> None:
        return None

    monkeypatch.setattr(pw, "check_public_url", ok)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/old":
            return httpx.Response(301, headers={"location": "/p/1"})
        return httpx.Response(200, text=PAGE, headers={"content-type": "text/html"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        r = await pw.get_public(client, "https://www.shop.test/old")
    assert r is not None and r.status_code == 200 and str(r.url) == "https://www.shop.test/p/1"


async def test_unreadable_link_is_said_to_claude(client, maker, storage, redis) -> None:
    r = await client.post("/api/analyses", json={
        "product": {"source_url": "https://www.asos.com/x/prd/210979718"}, "buyer": BUYER})
    claude = FakeClaude()
    await run_analysis(maker, uuid.UUID(r.json()["id"]), storage=storage, claude=claude,
                       redis=redis)
    text = claude.calls[0]["content"][-1]["text"]
    assert text.startswith(PAGE_UNAVAILABLE_NOTE)
    assert "пришлите скрин таблицы размеров" in text
