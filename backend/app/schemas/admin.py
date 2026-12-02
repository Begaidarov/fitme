import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

RequiredField = Literal["height", "weight", "screens_or_size_text", "measurements"]


class LoginIn(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(max_length=255)


class AdminMe(BaseModel):
    email: str
    role: str


class PromptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    key: str
    version: int
    system_prompt: str
    user_template: str
    is_active: bool
    comment: str | None
    created_by: str | None
    created_at: datetime


class PromptCreate(BaseModel):
    key: str = Field(default="fit_analysis", max_length=64)
    system_prompt: str = Field(min_length=1, max_length=50_000)
    user_template: str = Field(min_length=1, max_length=50_000)
    comment: str | None = Field(default=None, max_length=500)


class PromptPatch(BaseModel):
    is_active: Literal[True]


class PromptTestIn(BaseModel):
    system_prompt: str = Field(min_length=1, max_length=50_000)
    user_template: str = Field(min_length=1, max_length=50_000)
    analysis_id: uuid.UUID | None = None
    case_name: str | None = Field(default=None, max_length=100)


class PromptTestOut(BaseModel):
    result: dict[str, Any] | None
    error: str | None
    tokens_in: int
    tokens_out: int
    latency_ms: int
    expected_size: str | None = None
    size_matched: bool | None = None


class TestCaseOut(BaseModel):
    name: str
    expected_size: str | None


class SettingsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    model: str
    temperature: float
    max_tokens: int
    required_fields: list[str]
    max_photos: int
    max_screens: int
    rate_limit_per_hour: int
    photo_retention_days: int
    cache_ttl_seconds: int
    updated_by: str | None
    updated_at: datetime


class SettingsIn(BaseModel):
    model: str = Field(min_length=1, max_length=64)
    temperature: float = Field(ge=0, le=1)
    max_tokens: int = Field(ge=256, le=16000)
    required_fields: list[RequiredField]
    max_photos: int = Field(ge=0, le=5)
    max_screens: int = Field(ge=1, le=10)
    rate_limit_per_hour: int = Field(ge=1, le=10_000)
    photo_retention_days: int = Field(ge=1, le=90)
    cache_ttl_seconds: int = Field(ge=0, le=30 * 86400)


class AnalysisListItem(BaseModel):
    id: uuid.UUID
    created_at: datetime
    marketplace: str | None
    product_label: str
    recommended_size: str | None
    verdict: str | None
    status: str
    tokens_in: int
    tokens_out: int
    latency_ms: int | None
    feedback: str | None
    prompt_version: int | None
    cached: bool


class HistorySummary(BaseModel):
    count: int
    feedback_up: int
    feedback_total: int
    tokens_in: int
    tokens_out: int
    cost_usd: float
    error_rate: float


class AnalysisList(BaseModel):
    items: list[AnalysisListItem]
    total: int
    page: int
    page_size: int
    summary: HistorySummary


class AnalysisDetail(BaseModel):
    id: uuid.UUID
    status: str
    created_at: datetime
    finished_at: datetime | None
    model: str
    prompt_version: int | None
    tokens_in: int
    tokens_out: int
    latency_ms: int | None
    cached: bool
    feedback: str | None
    error: str | None
    product: dict[str, Any]
    buyer: dict[str, Any]
    result_json: dict[str, Any] | None
    result_text: str | None

