import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.fit_result import FitResult

FitPreference = Literal["tight", "regular", "loose", "oversize"]
FIT_PREFERENCE_RU: dict[str, str] = {
    "tight": "облегающе",
    "regular": "по фигуре",
    "loose": "свободно",
    "oversize": "oversize",
}

# Which buyer measurements matter is decided by the garment type (see the form).
GarmentType = Literal["top", "bottom", "full", "shoes"]
GARMENT_TYPE_RU: dict[str, str] = {
    "top": "верх (футболка, рубашка, свитер, куртка и т. п.)",
    "bottom": "низ (брюки, джинсы, юбка, шорты и т. п.)",
    "full": "платье, комбинезон или костюм",
    "shoes": "обувь",
}

Gender = Literal["female", "male"]
GENDER_RU: dict[str, str] = {"female": "женский", "male": "мужской"}

# Self-assessed silhouette picked in the form. Women: hourglass; men: trapezoid.
# "pear" is shown to men as "triangle", "apple" as "oval".
BodyType = Literal["hourglass", "trapezoid", "rectangle", "pear", "inverted_triangle", "apple"]
BODY_TYPE_RU: dict[str, str] = {
    "hourglass": "песочные часы",
    "trapezoid": "трапеция",
    "rectangle": "прямоугольник",
    "pear": "груша (треугольник)",
    "inverted_triangle": "перевёрнутый треугольник",
    "apple": "яблоко (овал)",
}


class Characteristics(BaseModel):
    composition: str | None = Field(default=None, max_length=300)
    fit: str | None = Field(default=None, max_length=300)
    length: str | None = Field(default=None, max_length=300)

    def as_text(self) -> str | None:
        parts = [
            f"{label}: {value.strip()}"
            for label, value in (
                ("Состав", self.composition),
                ("Посадка", self.fit),
                ("Длина", self.length),
            )
            if value and value.strip()
        ]
        return "; ".join(parts) or None


class ProductIn(BaseModel):
    source_url: str | None = Field(default=None, max_length=2000)
    screen_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)
    size_text: str | None = Field(default=None, max_length=4000)
    characteristics: Characteristics = Field(default_factory=Characteristics)
    details: str | None = Field(default=None, max_length=2000)
    garment_type: GarmentType | None = None

    @field_validator("source_url", "size_text", "details")
    @classmethod
    def blank_to_none(cls, v: str | None) -> str | None:
        return v.strip() or None if v is not None else None


class BuyerIn(BaseModel):
    height_cm: int | None = Field(default=None, ge=100, le=230)
    weight_kg: int | None = Field(default=None, ge=30, le=250)
    chest: int | None = Field(default=None, ge=40, le=200)
    waist: int | None = Field(default=None, ge=40, le=200)
    hips: int | None = Field(default=None, ge=40, le=200)
    shoulders: int | None = Field(default=None, ge=28, le=60)  # shoulder width, not girth, cm
    sleeve_length: int | None = Field(default=None, ge=30, le=100)  # shoulder to wrist, cm
    inseam: int | None = Field(default=None, ge=50, le=110)  # inside leg, crotch to floor, cm
    thigh: int | None = Field(default=None, ge=35, le=90)  # one leg girth, cm
    neck: int | None = Field(default=None, ge=28, le=55)  # cm
    # Shoes: half a centimetre is a whole size, so these keep one decimal.
    foot_length: float | None = Field(default=None, ge=12, le=35)  # heel to longest toe, cm
    foot_width: float | None = Field(default=None, ge=5, le=14)  # widest part, cm
    gender: Gender | None = None
    body_type: BodyType | None = None
    usual_size: str | None = Field(default=None, max_length=50)
    # A garment that fits well: brand, size and, ideally, its flat measurements.
    reference_item: str | None = Field(default=None, max_length=300)
    fit_preference: FitPreference | None = None
    description: str | None = Field(default=None, max_length=2000)
    photo_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    consent: bool = False

    @field_validator("usual_size", "description", "reference_item")
    @classmethod
    def blank_to_none(cls, v: str | None) -> str | None:
        return v.strip() or None if v is not None else None

    @field_validator("foot_length", "foot_width")
    @classmethod
    def one_decimal(cls, v: float | None) -> float | None:
        return round(v, 1) if v is not None else None


class AnalysisCreate(BaseModel):
    product: ProductIn
    buyer: BuyerIn


class AnalysisCreated(BaseModel):
    id: uuid.UUID
    status: str


class ProductSummary(BaseModel):
    marketplace: str | None
    source_url: str | None
    title: str | None
    characteristics: str | None
    screens_count: int
    garment_type: GarmentType | None = None


class ProductPreview(BaseModel):
    """What could be read from a product link before the form is sent."""

    title: str | None
    garment_type: GarmentType | None
    # Import engine status (ok / partial / blocked / not_found / unsupported / invalid_url /
    # throttled / error) and its message for the buyer; None when the text is not a link.
    status: str | None = None
    message: str | None = None
    sizes: list[str] = []
    size_table: bool = False


class BuyerSummary(BaseModel):
    height_cm: int
    weight_kg: int
    chest: int | None
    waist: int | None
    hips: int | None
    shoulders: int | None = None
    sleeve_length: int | None = None
    inseam: int | None = None
    thigh: int | None = None
    neck: int | None = None
    foot_length: float | None = None
    foot_width: float | None = None
    gender: Gender | None = None
    body_type: BodyType | None = None
    usual_size: str | None
    reference_item: str | None = None
    fit_preference: str | None
    photos_count: int = 0


class TryOnSize(BaseModel):
    """A size the buyer can see on their own photo, with what the picture will show."""

    size: str
    summary: str


class AnalysisPublic(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: Literal["queued", "processing", "done", "failed"]
    created_at: datetime
    result: FitResult | None
    error: str | None
    feedback: Literal["up", "down"] | None
    product: ProductSummary
    buyer: BuyerSummary
    try_on_sizes: list[TryOnSize] = Field(default_factory=list)
    try_ons: list["TryOnBrief"] = Field(default_factory=list)  # newest first


class FeedbackIn(BaseModel):
    value: Literal["up", "down"]


class PublicConfig(BaseModel):
    max_screens: int
    max_photos: int
    required_fields: list[str]
    photo_retention_days: int
    max_upload_mb: int
    try_on_enabled: bool = False
    try_on_provider: Literal["openai", "gemini"] | None = None  # named in the consent text


class TryOnCreate(BaseModel):
    size: str = Field(min_length=1, max_length=64)
    # A new photo needs its own consent; without one the photo from the form is used
    # (consented together with the analysis).
    photo_id: uuid.UUID | None = None
    consent: bool = False


class TryOnBrief(BaseModel):
    id: uuid.UUID
    size: str
    status: str


class TryOnPublic(BaseModel):
    id: uuid.UUID
    status: Literal["queued", "processing", "done", "failed"]
    size: str
    fit_summary: str | None
    image_url: str | None
    error: str | None


AnalysisPublic.model_rebuild()  # resolves the TryOnBrief forward reference
