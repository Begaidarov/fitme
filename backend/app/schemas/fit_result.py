from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationInfo, field_validator

ZONES = ["плечи", "грудь", "талия", "бёдра", "длина", "рукав", "стопа", "полнота"]
Zone = Literal["плечи", "грудь", "талия", "бёдра", "длина", "рукав", "стопа", "полнота"]
ZoneStatus = Literal["loose", "perfect", "tight", "unknown"]
Verdict = Literal["fits", "fits_with_caveats", "not_recommended", "insufficient_data"]
Confidence = Literal["high", "medium", "low"]


class ZoneFit(BaseModel):
    zone: Zone
    status: ZoneStatus
    note: str | None = None


class SizeLook(BaseModel):
    """How one size would look on this buyer — drives the virtual try-on picture."""

    size: str = Field(min_length=1)
    summary: str = Field(min_length=1)  # Russian, shown to the buyer
    look: str = Field(min_length=1)  # English, for the image model

    # Over-long text is cut, not rejected: a wordy look must not fail the whole analysis.
    @field_validator("size", "summary", "look", mode="before")
    @classmethod
    def _cut(cls, v: Any, info: ValidationInfo) -> Any:
        limit = {"size": 64, "summary": 400, "look": 1500}[info.field_name or "look"]
        return v.strip()[:limit] if isinstance(v, str) else v


class FitResult(BaseModel):
    """Structured answer Claude returns through the submit_fit_result tool."""

    recommended_size: str | None = None
    alternative_size: str | None = None
    alternative_reason: str | None = None
    confidence: Confidence
    verdict: Verdict
    fit_by_zone: list[ZoneFit]
    size_chart_extracted: dict[str, Any] | None = None
    explanation: str = Field(min_length=1)
    style_tips: list[str] = Field(default_factory=list)
    missing_data: list[str] = Field(default_factory=list)
    size_looks: list[SizeLook] = Field(default_factory=list)

    @field_validator("size_looks", mode="after")
    @classmethod
    def _first_four(cls, v: list[SizeLook]) -> list[SizeLook]:
        return v[:4]


# JSON schema passed to Claude as the tool input_schema (kept in sync with FitResult).
SUBMIT_FIT_RESULT_TOOL: dict[str, Any] = {
    "name": "submit_fit_result",
    "description": "Вернуть рекомендацию по размеру и посадке вещи покупателю.",
    "input_schema": {
        "type": "object",
        "required": ["confidence", "verdict", "fit_by_zone", "explanation", "missing_data"],
        "properties": {
            "recommended_size": {"type": ["string", "null"]},
            "alternative_size": {"type": ["string", "null"]},
            "alternative_reason": {"type": ["string", "null"]},
            "confidence": {"type": "string", "enum": ["high", "medium", "low"]},
            "verdict": {
                "type": "string",
                "enum": ["fits", "fits_with_caveats", "not_recommended", "insufficient_data"],
            },
            "fit_by_zone": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["zone", "status"],
                    "properties": {
                        "zone": {"type": "string", "enum": ZONES},
                        "status": {
                            "type": "string",
                            "enum": ["loose", "perfect", "tight", "unknown"],
                        },
                        "note": {"type": "string"},
                    },
                },
            },
            "size_chart_extracted": {"type": ["object", "null"]},
            "explanation": {"type": "string", "description": "Markdown, 2–4 абзаца"},
            "style_tips": {"type": "array", "items": {"type": "string"}},
            "missing_data": {"type": "array", "items": {"type": "string"}},
            "size_looks": {
                "type": "array",
                "maxItems": 4,
                "description": (
                    "Как вещь будет выглядеть на покупателе в рекомендованном, "
                    "альтернативном и обычном для него размере — для виртуальной примерки."
                ),
                "items": {
                    "type": "object",
                    "required": ["size", "summary", "look"],
                    "properties": {
                        "size": {"type": "string"},
                        "summary": {
                            "type": "string",
                            "description": "По-русски, одно предложение для покупателя",
                        },
                        "look": {
                            "type": "string",
                            "description": (
                                "In English, for an image-editing model: where every edge "
                                "ends on this body and how loose or tight each zone is"
                            ),
                        },
                    },
                },
            },
        },
    },
}

VERDICT_LABELS = {
    "fits": "Подойдёт",
    "fits_with_caveats": "Подойдёт, с оговоркой",
    "not_recommended": "Не рекомендуем",
    "insufficient_data": "Мало данных",
}
CONFIDENCE_LABELS = {"high": "высокая", "medium": "средняя", "low": "низкая"}
STATUS_LABELS = {
    "perfect": "в самый раз",
    "tight": "впритык",
    "loose": "свободно",
    "unknown": "нет данных",
}


def render_result_text(r: FitResult) -> str:
    """Plain Markdown version of the result (stored in analyses.result_text)."""
    lines: list[str] = []
    size = r.recommended_size or "не определён"
    lines.append(f"**Размер: {size}** — {VERDICT_LABELS[r.verdict]}, "
                 f"уверенность {CONFIDENCE_LABELS[r.confidence]}.")
    if r.alternative_size:
        reason = f": {r.alternative_reason}" if r.alternative_reason else ""
        lines.append(f"Альтернатива — {r.alternative_size}{reason}.")
    if r.fit_by_zone:
        lines.append("")
        for z in r.fit_by_zone:
            note = f" — {z.note}" if z.note else ""
            lines.append(f"- {z.zone}: {STATUS_LABELS[z.status]}{note}")
    lines += ["", r.explanation]
    if r.style_tips:
        lines += ["", "Советы по стилю:"] + [f"- {t}" for t in r.style_tips]
    if r.missing_data:
        lines += ["", "Чего не хватило:"] + [f"- {m}" for m in r.missing_data]
    return "\n".join(lines)
