# ruff: noqa: E501 (shop markup)
"""Paid readers (Firecrawl, Apify): used only for listed shops that refused the plain request."""

import json

import httpx
import pytest
from pydantic import SecretStr

from app.schemas.product_import import ImportedProduct, Source
from app.services.product_import import fallback, html_extract
from tests.test_product_import import PAGE, html, public, run  # noqa: F401

ZARA = "https://www.zara.com/us/en/coat-p05854725.html"
OZON = "https://www.ozon.ru/product/plate-samy-3664364979/"
FIRECRAWL = "api.firecrawl.dev"
APIFY = "api.apify.com"


def client_for(shop: httpx.Response, paid: httpx.Response | Exception, calls: list[httpx.Request]):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host in (FIRECRAWL, APIFY):
            calls.append(request)
            if isinstance(paid, Exception):
                raise paid
            return paid
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return shop

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def scraped(page: str, url: str = ZARA, status: int = 200) -> httpx.Response:
    return httpx.Response(200, json={"success": True, "data": {
        "rawHtml": page, "metadata": {"statusCode": status, "url": url, "sourceURL": url}}})


@pytest.fixture
def keys(settings):
    settings.firecrawl_api_key = SecretStr("fc-secret")
    settings.apify_api_token = SecretStr("apify-secret")
    return settings


# ---------- when the paid readers are used ----------


async def test_off_without_keys(public, settings, redis) -> None:  # noqa: F811
    calls: list[httpx.Request] = []
    result = await run(ZARA, settings, redis, client_for(html("no", 403), scraped(PAGE), calls))
    assert result.status == "blocked" and calls == []


async def test_blocked_shop_is_read_through_firecrawl(public, keys, redis) -> None:  # noqa: F811
    calls: list[httpx.Request] = []
    result = await run(ZARA, keys, redis, client_for(html("no", 403), scraped(PAGE), calls))
    assert result.status == "ok" and "firecrawl" in result.source.methods
    assert result.sizes and result.source.url == ZARA
    assert calls[0].headers["authorization"] == "Bearer fc-secret"
    assert json.loads(calls[0].content)["url"] == ZARA
    again = await run(ZARA, keys, redis, client_for(html("no", 403), scraped(PAGE), calls))
    assert again.source.cached and len(calls) == 1  # paid once per link


async def test_shop_that_answers_itself_costs_nothing(public, keys, redis) -> None:  # noqa: F811
    calls: list[httpx.Request] = []
    result = await run(ZARA, keys, redis, client_for(html(PAGE), scraped(PAGE), calls))
    assert result.status == "ok" and calls == []


async def test_card_without_sizes_is_completed(public, keys, redis) -> None:  # noqa: F811
    """aliexpress.ru sometimes gives a title and one photo only."""
    url = "https://aliexpress.ru/item/1005013468788149.html"
    calls: list[httpx.Request] = []
    bare = html('<meta property="og:title" content="Coat">')
    result = await run(url, keys, redis, client_for(bare, scraped(PAGE, url), calls))
    assert result.status == "ok" and result.product.title == "Relaxed linen shirt"


async def test_card_without_sizes_survives_a_failed_fallback(public, keys, redis) -> None:  # noqa: F811
    url = "https://aliexpress.ru/item/1005013468788149.html"
    bare = html('<meta property="og:title" content="Coat">')
    result = await run(url, keys, redis, client_for(bare, httpx.Response(402), []))
    assert result.status == "partial" and result.product.title == "Coat"


@pytest.mark.parametrize("url", ["https://shop.test/p/1", "https://notzara.com/p/1",
                                 "https://zara.com.evil.test/p/1"])
async def test_other_shops_never_spend_credits(public, keys, redis, url) -> None:  # noqa: F811
    calls: list[httpx.Request] = []
    result = await run(url, keys, redis, client_for(html("no", 403), scraped(PAGE), calls))
    assert result.status == "blocked" and calls == []


async def test_robots_rule_is_still_respected(public, keys, redis) -> None:  # noqa: F811
    calls: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nDisallow: /",
                                  headers={"content-type": "text/plain"})
        calls.append(request)
        return scraped(PAGE)

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    result = await run(ZARA, keys, redis, client)
    assert result.status == "unsupported" and "robots.txt" in result.message and calls == []


async def test_missing_product_is_not_paid_for(public, keys, redis) -> None:  # noqa: F811
    calls: list[httpx.Request] = []
    result = await run(ZARA, keys, redis, client_for(html("gone", 404), scraped(PAGE), calls))
    assert result.status == "not_found" and calls == []


@pytest.mark.parametrize("paid", [
    httpx.Response(402, json={"success": False, "error": "no credits"}),
    httpx.Response(200, text="not json"),
    httpx.Response(200, json=[]),
    httpx.ReadTimeout("slow"),
    scraped("<h1>Access Denied</h1>", status=403),
    scraped("<h1>Access Denied</h1>"),
    scraped('<meta property="og:title" content="ZARA">', url="https://www.zara.com/us/"),
])
async def test_failed_fallback_keeps_the_first_answer(public, keys, redis, paid) -> None:  # noqa: F811
    result = await run(ZARA, keys, redis, client_for(html("no", 403), paid, []))
    assert result.status == "blocked" and result.product.title is None


async def test_daily_limit_stops_spending(public, keys, redis) -> None:  # noqa: F811
    keys.import_paid_limit_per_day = 1
    calls: list[httpx.Request] = []
    for n in (1, 2):
        result = await run(f"{ZARA}?v1={n}", keys, redis,
                           client_for(html("no", 403), scraped(PAGE), calls))
    assert len(calls) == 1 and result.status == "blocked"


async def test_keys_are_not_logged(public, keys, redis, caplog) -> None:  # noqa: F811
    caplog.set_level("DEBUG")
    await run(OZON, keys, redis, client_for(html("no", 403), httpx.Response(401), []))
    assert "apify-secret" not in "".join(f"{r.getMessage()}{r.__dict__}" for r in caplog.records)


# ---------- Apify: shops that Firecrawl cannot open ----------

OZON_ITEM = {
    "sku": 3664364979, "title": "Платье Samy", "brand": "Samy", "price": 1018, "currency": "RUB",
    "url": OZON, "isAvailable": True, "categoryPath": ["Одежда", "Платья"],
    "images": ["https://ir-20.ozone.ru/1.jpg", "https://ir-20.ozone.ru/2.jpg"],
    "characteristics": {"Состав материала": "95% хлопок, 5% эластан", "Цвет": "Черный"},
    "variants": [
        {"sku": 1, "aspect": "Цвет", "value": "Белый", "isAvailable": True},
        {"sku": 2, "aspect": "Размер", "value": "50-52", "isAvailable": True},
        {"sku": 3, "aspect": "Размер", "value": "54-56", "isAvailable": False},
    ],
    "allVariants": None,
    "sizeTable": {"title": "Таблица размеров", "images": [], "rows": [
        {"name": "Российский размер", "values": ["50", "52", "54"]},
        {"name": "Обхват груди, см", "values": ["100", "104", "108"]},
        {"name": "Обхват талии, см", "values": ["82", "86", "90"]},
    ]},
    "sizeFit": {"topAnswer": "Маломерит", "topAnswerPercentage": 61},
    "modelSize": "50-52", "modelParams": "Рост 165 см, 103-80-107", "status": "active",
}


async def test_ozon_goes_to_apify(public, keys, redis) -> None:  # noqa: F811
    calls: list[httpx.Request] = []
    result = await run(OZON, keys, redis,
                       client_for(html("no", 403), httpx.Response(201, json=[OZON_ITEM]), calls))
    assert len(calls) == 1 and calls[0].url.host == APIFY  # no credit wasted on Firecrawl
    assert calls[0].headers["authorization"] == "Bearer apify-secret"
    assert "apify-secret" not in str(calls[0].url)
    assert float(calls[0].url.params["maxTotalChargeUsd"]) <= 0.1
    body = json.loads(calls[0].content)
    assert body["productIds"] == ["3664364979"] and body["includeSizeTable"] is True
    assert result.status == "ok" and result.source.methods == ["apify"]
    assert [(s.label, s.availability) for s in result.sizes] == [
        ("50-52", "in_stock"), ("54-56", "out_of_stock")]
    table = result.size_tables[0]
    assert table.headers == ["Российский размер", "Обхват груди, см", "Обхват талии, см"]
    assert table.rows[0] == ["50", "100", "82"]
    assert table.measurement_type == "unknown"  # Ozon does not say: garment or body
    assert result.product.materials[0].name == "хлопок"
    assert result.fit.model_size == "50-52" and result.fit.model_height_cm == 165
    assert any("Маломерит" in n and "61" in n for n in result.fit.notes)
    assert result.price and result.price.amount == 1018


async def test_ozon_kz_keeps_no_foreign_price(public, keys, redis) -> None:  # noqa: F811
    """The size guide exists on ozon.ru only; its rouble price is not the ozon.kz price."""
    result = await run("https://ozon.kz/product/plate-3664364979/", keys, redis,
                       client_for(html("no", 403), httpx.Response(201, json=[OZON_ITEM]), []))
    assert result.status == "ok" and result.price is None


def test_ozon_uneven_or_photo_size_table() -> None:
    out = ImportedProduct(status="partial", message="", source=Source(url=OZON))
    fallback.fill_ozon({**OZON_ITEM, "sizeTable": {"rows": [
        {"name": "Размер", "values": ["S", "M"]}, {"name": "Грудь", "values": ["90"]}],
        "images": ["https://ir.ozone.ru/chart.jpg"]}}, out, OZON)
    assert out.size_tables == []  # columns that do not line up are not guessed
    assert [i.url for i in out.images if i.kind == "size_chart"] == ["https://ir.ozone.ru/chart.jpg"]


@pytest.mark.parametrize("item", [
    {**OZON_ITEM, "sku": 111}, {"status": "not_found", "sku": 3664364979}, {"error": "x"}, "text"])
async def test_wrong_or_empty_item_is_not_shown(public, keys, redis, item) -> None:  # noqa: F811
    result = await run(OZON, keys, redis,
                       client_for(html("no", 403), httpx.Response(201, json=[item]), []))
    assert result.status == "blocked" and result.product.title is None


async def test_temu(public, keys, redis) -> None:  # noqa: F811
    url = "https://www.temu.com/bh/-dress-for-women-g-605671336569233.html"
    item = {"rowType": "product", "goodsId": "605671336569233", "title": "Long dress",
            "price": 9.5, "currency": "USD", "images": ["https://img.kwcdn.com/1.jpg"],
            "category": "Dresses", "specifications": {"Composition": "95% Polyester, 5% Elastane"},
            "variants": [{"name": "a", "properties": {"Color": "Black", "Size": "M"}},
                         {"name": "b", "properties": {"Color": "Red", "Size": "M"}},
                         {"name": "c", "properties": {"Color": "Red", "Size": "L"}}]}
    calls: list[httpx.Request] = []
    result = await run(url, keys, redis,
                       client_for(html("<p>x</p>"), httpx.Response(201, json=[item]), calls))
    assert json.loads(calls[0].content)["productUrls"] == [url]
    assert result.status == "ok" and [s.label for s in result.sizes] == ["M", "L"]
    assert result.product.colors == ["Black", "Red"] and result.product.materials[0].percent == 95


async def test_dewu(public, keys, redis) -> None:  # noqa: F811
    url = "https://fast.dewu.com/page/productDetail?spuId=33425209"
    item = {"status": "no_live_ask", "spuId": 33425209, "title": "范斯", "poizonTitle": "Кеды Vans",
            "brandName": "Vans", "lowestAskCny": None, "images": ["https://cdn.dewu.com/1.jpg"],
            "poizonFitAdvice": "Маломерят на полразмера",
            "sizes": [{"size": "42"}, {"size": "42.5"}, {"size": "42"}]}
    result = await run(url, keys, redis,
                       client_for(html("<p>x</p>"), httpx.Response(201, json=[item]), []))
    assert result.status == "ok" and result.product.title == "Кеды Vans"
    assert [s.label for s in result.sizes] == ["42", "42.5"] and result.price is None
    assert "Маломерят на полразмера" in " ".join(result.fit.notes)


@pytest.mark.parametrize("url", ["https://dw4.co/t/A/1abcDEF", "https://m.dewu.com/s/x1"])
@pytest.mark.parametrize(("kind", "status"), [("link", "ok"), ("keyword", "blocked")])
async def test_dewu_share_link(public, keys, redis, url, kind, status) -> None:  # noqa: F811
    """No product id in the link: trust the item only if the actor opened the link itself."""
    item = {"inputType": kind, "spuId": 1, "title": "Vans", "sizes": [{"size": "42"}]}
    result = await run(url, keys, redis,
                       client_for(html("no", 403), httpx.Response(201, json=[item]), []))
    assert result.status == status


@pytest.mark.parametrize("url", [
    "https://www.poizon.com/product/vans-old-skool-sk828295422", "https://www.ozon.ru/t/AbC123"])
async def test_links_no_actor_can_identify_are_not_guessed(public, keys, redis, url) -> None:  # noqa: F811
    calls: list[httpx.Request] = []
    result = await run(url, keys, redis,
                       client_for(html("no", 403), httpx.Response(201, json=[OZON_ITEM]), calls))
    assert result.status == "blocked" and calls == []


# ---------- markup of the shops as Firecrawl returns it ----------


def read(url: str, page: str) -> ImportedProduct:
    out = ImportedProduct(status="partial", message="", source=Source(url=url))
    html_extract.extract(page, url, out)
    return out


def ld(node: dict) -> str:
    return f'<script type="application/ld+json">{json.dumps(node)}</script>'


def test_json_ld_size_lists_and_price_specification() -> None:
    massimo = read("https://m.test/", ld({"@type": "ProductGroup", "name": "Coat", "hasVariant": [
        {"@type": "Product", "color": "White", "size": ["XS", "S", "M"], "offers": {
            "price": 690, "priceCurrency": "USD", "availability": "https://schema.org/InStock"}}]}))
    assert [s.label for s in massimo.sizes] == ["XS", "S", "M"]
    assert [v.size for v in massimo.variants] == ["XS", "S", "M"]
    mytheresa = read("https://m.test/", ld({"@type": "Product", "name": "Coat",
        "size": ["XS / US 0", "S / US 4"], "offers": {"priceSpecification": {
            "price": 985, "priceCurrency": "USD"}}}))
    assert [s.label for s in mytheresa.sizes] == ["XS / US 0", "S / US 4"]
    assert mytheresa.price and (mytheresa.price.amount, mytheresa.price.currency) == (985, "USD")
    farfetch = read("https://f.test/", ld({"@type": "Product", "name": "Coat", "offers": {
        "priceSpecification": [
            {"price": 1500, "priceCurrency": "EUR", "priceType": "https://schema.org/ListPrice"},
            {"price": 900, "priceCurrency": "EUR"}]}}))
    assert farfetch.price and (farfetch.price.amount, farfetch.price.currency) == (900, "EUR")


AMAZON = """<h1>Product summary presents key product information Keyboard shortcut</h1>
<span id="productTitle" class="a">   Solid &amp; Striped Dress  </span>
<script>{'colorImages': { 'initial': A.$.parseJSON('[{"hiRes":"https://m.media-amazon.com/1.jpg"},
{"hiRes":null,"large":"https://m.media-amazon.com/2.jpg"}]')}}</script>
<script>{"sortedDimValuesForAllDims":{"size_name":[
{"dimensionValueState":"AVAILABLE","dimensionValueDisplayText":"Small"},
{"dimensionValueState":"SELECTED","dimensionValueDisplayText":"Medium"},
{"dimensionValueState":"UNAVAILABLE","dimensionValueDisplayText":"Large"}],"color_name":[
{"dimensionValueState":"SELECTED","dimensionValueDisplayText":"Noir"}]},"x":1}</script>"""


def test_amazon_markup() -> None:
    out = read("https://www.amazon.com/dp/B0GZJJ3628", AMAZON)
    assert out.product.title == "Solid & Striped Dress"
    assert [(s.label, s.availability) for s in out.sizes] == [
        ("Small", "in_stock"), ("Medium", "in_stock"), ("Large", "unknown")]
    assert [i.url for i in out.images] == ["https://m.media-amazon.com/1.jpg",
                                           "https://m.media-amazon.com/2.jpg"]


def test_aliexpress_markup() -> None:
    com = read("https://www.aliexpress.us/item/1.html", """<meta property="og:title" content="Coat">
<div class="sku-item--title--Z0"><span>Color:<span>Khaki</span></span></div>
<div class="sku-item--skus--S" data-sku-row="14"><div data-sku-col="14-1" class="sku-item--image" title="Khaki"></div></div>
<div class="sku-item--title--Z0"><span><button><span>Size(US)</span></button></span><span>Size Chart</span></div>
<div class="sku-item--skus--S" data-sku-row="5">
<div data-sku-col="5-1" class="sku-item--soldOut--Y sku-item--text--h" title="S(US 4)"><span>S(US 4)</span></div>
<div data-sku-col="5-2" class="sku-item--selected--I" title="M(US 6)"><span>M(US 6)</span></div></div>""")
    assert [(s.label, s.availability) for s in com.sizes] == [
        ("S(US 4)", "out_of_stock"), ("M(US 6)", "in_stock")]
    ru = read("https://aliexpress.ru/item/1.html", """<meta property="og:title" content="Тренч">
<span class="SnowSku_SkuPropertyItem__propName__x">Цвет:</span><ul><li><button><span
class="SnowSku_SkuPropertyItem__optionText__x">Синий</span></button></li></ul>
<span class="SnowSku_SkuPropertyItem__propName__x">Размер:</span><ul><li><button><span
class="SnowSku_SkuPropertyItem__optionText__x">XS</span></button></li><li><button><span
class="SnowSku_SkuPropertyItem__optionText__x">S</span></button></li></ul>
<script>{"gallery":[{"imageUrl":"https://ae-pic.test/1.jpg"},{"imageUrl":"https://ae-pic.test/2.jpg"}],"z":1}</script>""")
    assert [s.label for s in ru.sizes] == ["XS", "S"]
    assert [i.url for i in ru.images] == ["https://ae-pic.test/1.jpg", "https://ae-pic.test/2.jpg"]


def test_shop_markup_is_not_read_on_other_hosts() -> None:
    assert read("https://shop.test/", AMAZON).sizes == []
