import json

import httpx
import pytest

from app.schemas.product_import import ImportedProduct, Source
from app.services import product_web as pw
from app.services.product_import import engine, html_extract
from app.services.product_import import measurements as ms
from app.services.product_import.ocr import boxes_from_result, language_for
from tests.test_product_page import KASPI_HTML, KASPI_URL

# ---------- garment vs body ----------


def test_chinese_garment_table() -> None:
    table = ms.make_table(
        ["尺码", "衣长", "胸围", "袖长"],
        [["S", "66", "104", "60"], ["M", "68", "108", "61"], ["L", "70", "112", "62"]],
        source="ocr", context="单位: 厘米",
    )
    assert table is not None
    assert table.measurement_type == "garment" and table.unit == "cm"
    assert table.rows[1] == ["M", "68", "108", "61"]  # cells kept as they are


def test_russian_body_table() -> None:
    table = ms.make_table(
        ["Размер", "Обхват груди, см", "Рост, см"],
        [["42", "82-86", "164-170"], ["44", "86-90", "164-170"], ["46", "90-94", "170-176"]],
        source="api",
    )
    assert table is not None and table.measurement_type == "body"
    assert any("диапазон" in e for e in table.evidence)


def test_half_girth_means_garment() -> None:
    table = ms.make_table(
        ["Size", "Chest, cm", "Length, cm"],
        [["S", "52", "70"], ["M", "55", "72"], ["L", "58", "74"]],
        source="html",
    )
    assert table is not None and table.measurement_type == "garment"
    assert any("полуобхват" in e for e in table.evidence)


def test_unlabelled_table_is_unknown() -> None:
    table = ms.make_table(
        ["Size", "Chest", "Waist"], [["S", "88", "70"], ["M", "92", "74"]], source="html"
    )
    assert table is not None and table.measurement_type == "unknown" and table.unit is None


def test_inch_unit_and_not_a_size_table() -> None:
    assert ms.table_unit(["Size", "Chest (inches)"]) == "in"
    assert ms.make_table(
        ["Delivery", "Days"], [["Moscow", "2"], ["Almaty", "5"], ["Paris", "7"]], source="html"
    ) is None


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("95% cotton, 5% elastane", [("cotton", 95.0), ("elastane", 5.0)]),
        ("хлопок 95%; эластан 5%", [("хлопок", 95.0), ("эластан", 5.0)]),
        ("Coating: 100% Polyurethane, Lining: 100% Polyester",
         [("Polyurethane", 100.0), ("Polyester", 100.0)]),
        ("棉 80%, 聚酯纤维 20%", [("棉", 80.0), ("聚酯纤维", 20.0)]),
        ("Soft fabric", []),
    ],
)
def test_parse_materials(text, expected) -> None:
    assert [(m.name, m.percent) for m in ms.parse_materials(text)] == expected


def test_extract_fit() -> None:
    fit = ms.extract_fit("Details\nModel is wearing size M and is 6′2″/188cm\nOversized fit")
    assert fit.model_height_cm == 188 and fit.model_size == "M"
    assert fit.fit_type == "oversized"
    ru = ms.extract_fit("Рост модели на фото: 175 см\nРазмер на модели: S\nСвободный крой")
    assert (ru.model_height_cm, ru.model_size, ru.fit_type) == (175, "S", "свободный крой")
    assert ms.extract_fit("Just a nice jacket").model_height_cm is None


# ---------- OCR ----------


def test_ocr_boxes_to_table() -> None:
    boxes = [
        ("Size", 10, 10, 60, 30), ("Chest flat", 100, 12, 190, 30), ("Length", 220, 9, 280, 31),
        ("S", 10, 50, 20, 70), ("52", 100, 51, 120, 69), ("70", 220, 50, 240, 70),
        ("M", 10, 90, 22, 110), ("55", 100, 91, 120, 109), ("72", 220, 90, 240, 110),
    ]
    rows = ms.rows_from_boxes(boxes)
    assert rows == [["Size", "Chest flat", "Length"], ["S", "52", "70"], ["M", "55", "72"]]
    table = ms.table_from_rows(rows, source="ocr")
    assert table is not None and table.headers[0] == "Size"
    assert table.measurement_type == "garment"


def test_paddle_result_format() -> None:
    result = [{"rec_texts": ["S", "??"], "rec_scores": [0.98, 0.2],
               "rec_boxes": [[1, 2, 3, 4], [5, 6, 7, 8]]}]
    assert boxes_from_result(result) == [("S", 1.0, 2.0, 3.0, 4.0)]  # low score dropped
    assert language_for("detail.1688.com") == "ch"
    assert language_for("www.wildberries.ru") == "ru"
    assert language_for("www.nike.com") == "en"
    from app.services.product_import.ocr import REC_MODELS

    assert {language_for(h) for h in ("1688.com", "ozon.ru", "nike.com")} <= set(REC_MODELS)


# ---------- page extraction ----------

LD = {
    "@context": "https://schema.org",
    "@type": "ProductGroup",
    "name": "Relaxed linen shirt",
    "brand": {"@type": "Brand", "name": "Shop"},
    "description": "Shirt <b>made</b> of linen",
    "productGroupID": "LS-1",
    "material": "100% linen",
    "image": ["/img/1.jpg"],
    "hasVariant": [
        {"@type": "Product", "sku": "LS-1-S", "size": "S", "color": "White",
         "offers": {"@type": "Offer", "price": "49.90", "priceCurrency": "EUR",
                    "availability": "https://schema.org/InStock"}},
        {"@type": "Product", "sku": "LS-1-M", "size": "M", "color": "White",
         "offers": {"@type": "Offer", "price": "49.90", "priceCurrency": "EUR",
                    "availability": "https://schema.org/OutOfStock"}},
    ],
}
PAGE = f"""<html><head>
<meta property="og:image" content="https://cdn.shop.test/og.jpg">
<script type="application/ld+json">{json.dumps(LD)}</script></head><body>
<h1>Relaxed linen shirt</h1>
<p>The model is 183 cm tall and wears size M. Relaxed fit.</p>
<h3>Garment measurements (cm), measured flat</h3>
<table><tr><th>Size</th><th>Chest</th><th>Length</th></tr>
<tr><td>S</td><td>56</td><td>72</td></tr><tr><td>M</td><td>58</td><td>74</td></tr></table>
<img src="/img/size-chart.png" alt="Size chart">
</body></html>"""


def test_extract_page() -> None:
    out = ImportedProduct(status="partial", message="", source=Source(url="https://shop.test/p"))
    html_extract.extract(PAGE, "https://shop.test/p", out)
    info = out.product
    assert (info.title, info.brand, info.sku, info.garment_type) == (
        "Relaxed linen shirt", "Shop", "LS-1", "top")
    assert [(m.name, m.percent) for m in info.materials] == [("linen", 100.0)]
    assert out.price is not None and (out.price.amount, out.price.currency) == (49.9, "EUR")
    assert out.availability == "in_stock"
    assert [(s.label, s.availability) for s in out.sizes] == [
        ("S", "in_stock"), ("M", "out_of_stock")]
    assert [v.sku for v in out.variants] == ["LS-1-S", "LS-1-M"]
    [table] = out.size_tables
    assert table.measurement_type == "garment" and table.unit == "cm" and table.source == "html"
    assert (out.fit.model_height_cm, out.fit.model_size, out.fit.fit_type) == (
        183, "M", "relaxed fit")
    kinds = {i.url: i.kind for i in out.images}
    assert kinds["https://shop.test/img/size-chart.png"] == "size_chart"
    assert kinds["https://shop.test/img/1.jpg"] == "product"
    assert out.source.methods == ["jsonld", "opengraph", "html"]


def test_no_price_is_null_not_zero() -> None:
    assert html_extract._price({"price": "0"}) is None
    assert html_extract._price({"price": "n/a"}) is None


# ---------- engine with a fake network ----------


@pytest.fixture
def public(monkeypatch):
    """Every host counts as public (the test hosts do not resolve)."""

    async def ok(url: str) -> None:
        return None

    monkeypatch.setattr(pw, "check_public_url", ok)
    monkeypatch.setattr(engine, "check_public_url", ok)


def mock_client(routes: dict[str, httpx.Response], hits: list[str] | None = None):
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if hits is not None:
            hits.append(url)
        for prefix, resp in routes.items():
            if url.startswith(prefix):
                return resp
        if url.endswith("/robots.txt"):
            return httpx.Response(404)
        return httpx.Response(404)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def html(text: str, status: int = 200, **headers: str) -> httpx.Response:
    return httpx.Response(status, text=text, headers={"content-type": "text/html", **headers})


async def run(url, settings, redis, client, **kw) -> ImportedProduct:
    async with client:
        return await engine.import_product(url, settings=settings, redis=redis, client=client,
                                           **kw)


async def test_import_ok_and_cached(public, settings, redis) -> None:
    hits: list[str] = []
    client = mock_client({"https://shop.test/p/1": html(PAGE)}, hits)
    first = await run("https://shop.test/p/1#reviews", settings, redis, client)
    assert first.status == "ok" and not first.source.cached
    assert first.source.url == "https://shop.test/p/1"  # fragment dropped
    assert "size_table" not in first.missing and "price" not in first.missing
    assert first.rights
    again = await run("https://shop.test/p/1", settings, redis, mock_client({}, hits))
    assert again.status == "ok" and again.source.cached
    assert hits.count("https://shop.test/p/1") == 1


async def test_robots_disallow_is_unsupported(public, settings, redis) -> None:
    hits: list[str] = []
    client = mock_client({
        "https://shop.test/robots.txt": httpx.Response(
            200, text="User-agent: *\nDisallow: /item", headers={"content-type": "text/plain"}),
        "https://shop.test/item": html(PAGE),
    }, hits)
    result = await run("https://shop.test/item?id=1", settings, redis, client)
    assert result.status == "unsupported" and "robots.txt" in result.message
    assert "https://shop.test/item?id=1" not in hits  # the page itself is never requested


@pytest.mark.parametrize(
    ("resp", "status"),
    [
        (html("<h1>Access Denied</h1>", 403), "blocked"),
        (html("<script>location='/_____tmd_____/punish?x5secdata=1'</script>"), "blocked"),
        (html("<h1>Access Denied</h1><p>Reference #18</p>"), "blocked"),
        (html("gone", 404), "not_found"),
        (html("<html><body><p>Hello</p></body></html>"), "unsupported"),
        (httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"}),
         "unsupported"),
        (html("oops", 500), "error"),
    ],
)
async def test_failure_statuses(public, settings, redis, resp, status) -> None:
    result = await run("https://shop.test/p/2", settings, redis,
                       mock_client({"https://shop.test/p/2": resp}))
    assert result.status == status
    assert result.product.title is None and result.size_tables == []  # nothing invented


async def test_blocked_names_the_official_route(public, settings, redis) -> None:
    client = mock_client({"https://www.alibaba.com/product-detail/x": html("denied", 403)})
    result = await run("https://www.alibaba.com/product-detail/x", settings, redis, client)
    assert result.status == "blocked" and "Alibaba Open Platform" in result.message


async def test_login_redirect_is_unsupported(public, settings, redis) -> None:
    client = mock_client({
        "https://shop.test/goods/1": httpx.Response(302, headers={"location": "/login.html?x=1"}),
        "https://shop.test/login.html": html("<h1>Sign in</h1>"),
    })
    result = await run("https://shop.test/goods/1", settings, redis, client)
    assert result.status == "unsupported" and "входа" in result.message


async def test_redirect_loop_is_blocked_not_invalid(public, settings, redis) -> None:
    """AliExpress sends visitors without cookies in circles: the link itself is fine."""
    url = "https://www.aliexpress.com/item/1005012952940932.html"
    client = mock_client({url: httpx.Response(302, headers={"location": url})})
    result = await run(url, settings, redis, client)
    assert result.status == "blocked"
    assert "непубличный" not in result.message and "AliExpress Open Platform" in result.message


@pytest.mark.parametrize("home", ["/authentication/home", "/", "/us/en/"])
async def test_redirect_to_shop_home_is_not_a_product(public, settings, redis, home) -> None:
    """POIZON answers a closed product with its home page: its title and logo are no item."""
    page = html('<meta property="og:title" content="POIZON APP - Online Shopping">'
                '<meta property="og:image" content="https://cdn.test/logo.png">')
    client = mock_client({
        "https://shop.test/product/vans-1": httpx.Response(302, headers={"location": home}),
        f"https://shop.test{home}": page,
    })
    result = await run("https://shop.test/product/vans-1", settings, redis, client)
    assert result.status == "unsupported" and "главную" in result.message
    assert result.product.title is None and result.images == []


async def test_redirect_to_another_product_url_is_read(public, settings, redis) -> None:
    client = mock_client({
        "https://shop.test/p/old": httpx.Response(302, headers={"location": "/us/en/p/new"}),
        "https://shop.test/us/en/p/new": html(PAGE),
    })
    result = await run("https://shop.test/p/old", settings, redis, client)
    assert result.status == "ok"


@pytest.mark.parametrize(
    "url", ["http://127.0.0.1/admin", "http://169.254.169.254/latest/", "ftp://x.test/", "a b"]
)
async def test_unsafe_links_are_invalid(settings, redis, url) -> None:
    hits: list[str] = []
    result = await run(url, settings, redis, mock_client({}, hits))
    assert result.status == "invalid_url" and hits == []


async def test_timeout_is_error(public, settings, redis) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await run("https://slow.test/p", settings, redis, client)
    assert result.status == "error" and "вовремя" in result.message


async def test_host_limit_throttles(public, settings, redis) -> None:
    settings.import_host_limit_per_minute = 1
    routes = {"https://shop.test/": html(PAGE)}
    assert (await run("https://shop.test/a", settings, redis, mock_client(routes))).status == "ok"
    second = await run("https://shop.test/b", settings, redis, mock_client(routes))
    assert second.status == "throttled"


class FakeBrowser:
    def __init__(self, page: str, status: int = 200) -> None:
        self.page, self.status, self.calls = page, status, 0

    async def render(self, url: str):
        self.calls += 1
        return self.status, url, self.page


async def test_browser_renders_javascript_page(public, settings, redis) -> None:
    browser = FakeBrowser(PAGE)
    client = mock_client({"https://spa.test/p": html("<div id=root></div>")})
    result = await run("https://spa.test/p", settings, redis, client, browser=browser)
    assert result.status == "ok" and "browser" in result.source.methods
    blocked = await run("https://spa.test/q", settings, redis,
                        mock_client({"https://spa.test/q": html("<div id=root></div>")}),
                        browser=FakeBrowser("Access Denied", 403))
    assert blocked.status == "blocked"


async def test_browser_not_used_when_page_has_data(public, settings, redis) -> None:
    browser = FakeBrowser(PAGE)
    await run("https://shop.test/p/9", settings, redis,
              mock_client({"https://shop.test/p/9": html(PAGE)}), browser=browser)
    assert browser.calls == 0


class FakeOcr:
    def recognize(self, image: bytes, host: str = ""):
        return [("尺码", 0, 0, 40, 20), ("衣长", 100, 0, 140, 20),
                ("S", 0, 40, 10, 60), ("66", 100, 40, 120, 60),
                ("M", 0, 80, 10, 100), ("68", 100, 80, 120, 100)]


async def test_ocr_reads_size_chart_photo(public, settings, redis) -> None:
    page = PAGE.replace("<table>", "<div>").replace("</table>", "</div>")
    client = mock_client({
        "https://shop.test/p/3": html(page),
        "https://shop.test/img/": httpx.Response(200, content=b"png"),
    })
    result = await run("https://shop.test/p/3", settings, redis, client, ocr=True,
                       ocr_engine=FakeOcr())
    [table] = result.size_tables
    assert table.source == "ocr" and table.measurement_type == "garment"
    assert "ocr" in result.source.methods and any("OCR" in w for w in result.warnings)


class BrokenOcr:
    def recognize(self, image: bytes, host: str = ""):
        raise NotImplementedError("oneDNN kernel not supported")


async def test_ocr_failure_keeps_the_card(public, settings, redis) -> None:
    client = mock_client({
        "https://shop.test/p/6": html(PAGE),
        "https://shop.test/img/": httpx.Response(200, content=b"png"),
    })
    result = await run("https://shop.test/p/6", settings, redis, client, ocr=True,
                       ocr_engine=BrokenOcr())
    assert result.status == "ok" and result.size_tables[0].source == "html"
    assert any("Не удалось распознать" in w for w in result.warnings)


async def test_ocr_reuses_the_preview_cache(public, settings, redis) -> None:
    page = PAGE.replace("<table>", "<div>").replace("</table>", "</div>")
    hits: list[str] = []
    await run("https://shop.test/p/5", settings, redis,
              mock_client({"https://shop.test/p/5": html(page)}, hits))
    with_ocr = await run(
        "https://shop.test/p/5", settings, redis,
        mock_client({"https://shop.test/img/": httpx.Response(200, content=b"png")}, hits),
        ocr=True, ocr_engine=FakeOcr())
    assert with_ocr.status == "ok" and with_ocr.size_tables[0].source == "ocr"
    assert hits.count("https://shop.test/p/5") == 1  # the shop page was read once


async def test_ocr_off_on_server_is_a_warning(public, settings, redis) -> None:
    result = await run("https://shop.test/p/4", settings, redis,
                       mock_client({"https://shop.test/p/4": html(PAGE)}), ocr=True)
    assert result.status == "ok" and any("выключено" in w for w in result.warnings)


WB_CARD = {
    "imt_name": "Платье миди",
    "subj_name": "Платья",
    "selling": {"brand_name": "Brand"},
    "nm_colors_names": "чёрный",
    "compositions": [{"name": "хлопок 95%"}, {"name": "эластан 5%"}],
    "sizes_table": {
        "details_props": ["Обхват груди, в см", "Рост, в см"],
        "values": [{"tech_size": "42", "details": ["82-86", "164-170"]},
                   {"tech_size": "44", "details": ["86-90", "164-170"]}],
    },
    "options": [{"name": "Рост модели на фото", "value": "170 см"},
                {"name": "Покрой", "value": "прямой"}],
    "media": {"photo_count": 3},
}


async def test_wildberries_adapter(settings, redis) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "basket-11.wbbasket.ru":
            return httpx.Response(200, json=WB_CARD)
        return httpx.Response(404)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await run("https://www.wildberries.ru/catalog/160737571/detail.aspx", settings,
                       redis, client)
    assert result.status == "ok" and result.source.adapter == "wildberries"
    assert result.product.garment_type == "full" and result.product.colors == ["чёрный"]
    assert [(m.name, m.percent) for m in result.product.materials] == [
        ("хлопок", 95.0), ("эластан", 5.0)]
    [table] = result.size_tables
    assert table.measurement_type == "body" and table.source == "api"
    assert [s.label for s in result.sizes] == ["42", "44"]
    assert (result.fit.model_height_cm, result.fit.fit_type) == (170, "прямой")
    assert len(result.images) == 3 and result.price is None and "price" in result.missing


async def test_kaspi_adapter(settings, redis) -> None:
    client = mock_client({"https://kaspi.kz/shop/p/": html(KASPI_HTML)})
    result = await run(KASPI_URL, settings, redis, client)
    assert result.status == "ok" and result.source.adapter == "kaspi"
    assert [s.label for s in result.sizes] == ["42 (RUS)", "48 (RUS)"]
    assert [m.name for m in result.product.materials] == ["вискоза", "нейлон"]
    assert result.fit.fit_type == "полуприталенный"
    assert result.size_tables == []  # Kaspi has no table here, and none is made up


class FakeRoute:
    def __init__(self, url: str, kind: str = "fetch") -> None:
        self.request = type("Req", (), {"url": url, "resource_type": kind})()
        self.result = ""

    async def abort(self) -> None:
        self.result = "abort"

    async def continue_(self) -> None:
        self.result = "continue"


async def test_browser_guard_blocks_private_hosts_and_heavy_files(monkeypatch) -> None:
    from app.services.product_import import browser

    async def check(url: str) -> None:
        if "127.0.0.1" in url or "169.254" in url:
            raise pw.UnsafeUrlError("private address")

    monkeypatch.setattr(browser, "check_public_url", check)
    guard = browser.make_guard({})
    cases = {
        ("https://shop.test/api/product", "fetch"): "continue",
        ("http://127.0.0.1:8000/api/admin", "xhr"): "abort",
        ("http://169.254.169.254/latest/meta-data", "fetch"): "abort",
        ("https://cdn.shop.test/a.jpg", "image"): "abort",
        ("data:text/css,body{}", "stylesheet"): "continue",
    }
    for (url, kind), expected in cases.items():
        route = FakeRoute(url, kind)
        await guard(route)
        assert route.result == expected, url
    assert browser.make_browser(False, "ua") is None


# ---------- API ----------


async def test_import_endpoint(public, client, settings, monkeypatch) -> None:
    monkeypatch.setattr(engine, "make_client",
                        lambda _s: mock_client({"https://shop.test/p/1": html(PAGE)}))
    r = await client.post("/api/v1/products/import", json={"url": "https://shop.test/p/1"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["size_tables"][0]["measurement_type"] == "garment"
    assert body["sizes"] == [{"label": "S", "availability": "in_stock"},
                             {"label": "M", "availability": "out_of_stock"}]
    bad = await client.post("/api/v1/products/import", json={"url": "ftp://shop.test/"})
    assert bad.status_code == 200 and bad.json()["status"] == "invalid_url"
    assert (await client.post("/api/v1/products/import", json={})).status_code == 422


async def test_import_endpoint_rate_limit(public, client, settings, monkeypatch) -> None:
    settings.import_limit_per_hour = 1
    monkeypatch.setattr(engine, "make_client", lambda _s: mock_client({}))
    await client.post("/api/v1/products/import", json={"url": "https://shop.test/x"})
    r = await client.post("/api/v1/products/import", json={"url": "https://shop.test/y"})
    assert r.status_code == 429


def test_tracking_labels_do_not_split_the_cache() -> None:
    plain = engine.normalize_url("https://www.wildberries.ru/catalog/123/detail.aspx?size=456")
    tagged = engine.normalize_url(
        "https://WWW.wildberries.ru/catalog/123/detail.aspx?utm_source=tg&size=456"
        "&targetUrl=GP&gclid=x#reviews"
    )
    assert plain == tagged == "https://www.wildberries.ru/catalog/123/detail.aspx?size=456"
    assert engine.cache_key(plain, False) == engine.cache_key(tagged, False)
    assert engine.normalize_url("https://kaspi.kz/shop/p/x-1/?c=750000000") == (
        "https://kaspi.kz/shop/p/x-1/?c=750000000"  # the city changes the price: kept
    )
