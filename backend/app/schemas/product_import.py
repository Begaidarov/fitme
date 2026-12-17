"""Unified product card for Virtual Try-On and Size Matching (POST /api/v1/products/import).

Every value here comes from the source (marketplace API, page markup, page text or
OCR of a size-chart photo). Nothing is generated: a value that the source does not
have stays empty and its field name goes to `missing`.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

ImportStatus = Literal[
    "ok",  # product data with size information
    "partial",  # product data, but no sizes / size table
    "blocked",  # the site refused an automated request (bot protection, 403, captcha)
    "not_found",  # the page does not exist (404 / 410)
    "unsupported",  # robots.txt closes the page, or it has no readable product data
    "invalid_url",  # not a public http(s) link
    "throttled",  # too many requests to this shop right now
    "error",  # network failure or timeout
]
Availability = Literal["in_stock", "out_of_stock", "preorder", "unknown"]
MeasurementType = Literal["garment", "body", "unknown"]
TableSource = Literal["api", "html", "jsonld", "ocr"]

RIGHTS_NOTE = (
    "Изображения и описания принадлежат продавцу или бренду. Ссылки отдаются только для "
    "показа покупателю и примерки; копировать и публиковать их нельзя."
)


class ImportRequest(BaseModel):
    url: str = Field(min_length=4, max_length=2000)
    ocr: bool = False  # read size tables from photos (only if OCR is enabled on the server)


class Material(BaseModel):
    name: str
    percent: float | None = None


class Price(BaseModel):
    amount: float
    currency: str | None = None


class Image(BaseModel):
    url: str
    kind: Literal["product", "size_chart"] = "product"


class Variant(BaseModel):
    sku: str | None = None
    color: str | None = None
    size: str | None = None
    price: Price | None = None
    availability: Availability = "unknown"
    image: str | None = None


class SizeOption(BaseModel):
    label: str
    availability: Availability = "unknown"


class SizeTable(BaseModel):
    """A size table exactly as the source has it; cells are not changed or filled in."""

    measurement_type: MeasurementType
    unit: Literal["cm", "in"] | None = None
    source: TableSource
    title: str | None = None
    headers: list[str] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)
    evidence: list[str] = Field(default_factory=list)  # why garment / body was decided


class Fit(BaseModel):
    model_height_cm: float | None = None
    model_size: str | None = None
    fit_type: str | None = None
    notes: list[str] = Field(default_factory=list)  # page lines about size and fit, as written


class ProductInfo(BaseModel):
    title: str | None = None
    brand: str | None = None
    description: str | None = None
    category: str | None = None
    garment_type: Literal["top", "bottom", "full", "shoes"] | None = None
    sku: str | None = None
    colors: list[str] = Field(default_factory=list)
    materials: list[Material] = Field(default_factory=list)
    composition_text: str | None = None


class Source(BaseModel):
    url: str
    final_url: str | None = None
    marketplace: str | None = None
    adapter: str | None = None
    methods: list[str] = Field(default_factory=list)  # api, jsonld, opengraph, html, browser, ocr
    fetched_at: datetime | None = None
    cached: bool = False


class ImportedProduct(BaseModel):
    status: ImportStatus
    message: str
    source: Source
    product: ProductInfo = Field(default_factory=ProductInfo)
    price: Price | None = None
    availability: Availability = "unknown"
    images: list[Image] = Field(default_factory=list)
    variants: list[Variant] = Field(default_factory=list)
    sizes: list[SizeOption] = Field(default_factory=list)
    size_tables: list[SizeTable] = Field(default_factory=list)
    fit: Fit = Field(default_factory=Fit)
    # Digest of buyer reviews about size and fit (Wildberries, Kaspi): buyers' own words.
    reviews: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    rights: str = RIGHTS_NOTE

    @property
    def has_product_data(self) -> bool:
        p = self.product
        return bool(p.title or self.variants or self.size_tables or self.sizes)

    @property
    def has_size_data(self) -> bool:
        return bool(self.sizes or self.size_tables or any(v.size for v in self.variants))
