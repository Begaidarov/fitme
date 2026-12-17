"""Builds the Claude request for an analysis, validates the answer, stores the result."""

import base64
import logging
import time
import uuid
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.models import Analysis, Upload, utcnow
from app.schemas.analysis import BODY_TYPE_RU, FIT_PREFERENCE_RU, GARMENT_TYPE_RU, GENDER_RU
from app.schemas.fit_result import FitResult, render_result_text
from app.services import product_page
from app.services.cache import set_cached
from app.services.claude_client import ClaudeClient, ClaudeRequestError, ClaudeUnavailableError
from app.services.images import process_image
from app.services.product_import import bridge
from app.services.prompts import PromptTemplateError, get_check_settings, render_user_template
from app.services.storage import Storage

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 2

PUBLIC_ERRORS = {
    "unavailable": "Сервис ИИ сейчас перегружен. Попробуйте ещё раз через минуту.",
    "invalid": "Не получилось разобрать ответ ИИ. Попробуйте ещё раз.",
    "internal": "Что-то пошло не так. Попробуйте ещё раз.",
    "template": "Ошибка в шаблоне промпта. Сообщите администратору.",
}


# Added when the link could not be read (the shop refuses automated requests, or it is down).
PAGE_UNAVAILABLE_NOTE = (
    "<product_page_unavailable>Страницу товара по ссылке открыть не удалось: магазин не "
    "отдал её сервису. Ты не видел карточку товара. Не советуй покупателю самому изучить "
    "карточку как главный шаг. Сделай вывод по тому, что есть (название товара в ссылке, "
    "скрины, данные покупателя), и в missing_data первым пунктом попроси: «У товара нет: "
    "мы не смогли открыть страницу магазина — пришлите скрин таблицы размеров и блока о "
    "посадке (Size & Fit, рост модели и её размер)».</product_page_unavailable>"
)


@dataclass
class Outcome:
    result: FitResult | None
    error_code: str | None
    error_detail: str | None
    tokens_in: int
    tokens_out: int
    latency_ms: int


def template_context(analysis_like: Any) -> tuple[dict[str, Any], dict[str, Any]]:
    """Variables available in user_template (see prompts/seed/fit_analysis.md)."""
    product, buyer = analysis_like.product, analysis_like.buyer_input
    product_ctx = {
        "source_url": product.source_url,
        "size_text": product.size_text,
        "characteristics": product.characteristics,
        "details": product.details,
        "screens_count": len(product.screen_ids or []),
        "garment_type": GARMENT_TYPE_RU.get(getattr(product, "garment_type", None) or ""),
    }
    buyer_ctx = {
        "height_cm": buyer.height_cm,
        "weight_kg": buyer.weight_kg,
        "chest": buyer.chest,
        "waist": buyer.waist,
        "hips": buyer.hips,
        "shoulders": getattr(buyer, "shoulders", None),
        "sleeve_length": getattr(buyer, "sleeve_length", None),
        "inseam": getattr(buyer, "inseam", None),
        "thigh": getattr(buyer, "thigh", None),
        "neck": getattr(buyer, "neck", None),
        "foot_length": getattr(buyer, "foot_length", None),
        "foot_width": getattr(buyer, "foot_width", None),
        "reference_item": getattr(buyer, "reference_item", None),
        "gender": GENDER_RU.get(getattr(buyer, "gender", None) or ""),
        "body_type": BODY_TYPE_RU.get(getattr(buyer, "body_type", None) or ""),
        "usual_size": buyer.usual_size,
        "fit_preference": FIT_PREFERENCE_RU.get(buyer.fit_preference or "", buyer.fit_preference),
        "description": buyer.description,
        "photos_count": len(buyer.photo_ids or []),
    }
    return product_ctx, buyer_ctx


def image_block(data: bytes, mime: str) -> dict[str, Any]:
    return {
        "type": "image",
        "source": {"type": "base64", "media_type": mime, "data": base64.b64encode(data).decode()},
    }


async def build_content(
    images: list[tuple[str, bytes, str]], user_text: str
) -> list[dict[str, Any]]:
    """images: (label, bytes, mime). Images go first, the text block last."""
    content: list[dict[str, Any]] = []
    for label, data, mime in images:
        content.append({"type": "text", "text": label})
        content.append(image_block(data, mime))
    content.append({"type": "text", "text": user_text})
    return content


async def call_claude(
    claude: ClaudeClient,
    *,
    model: str,
    system: str,
    content: list[dict[str, Any]],
    temperature: float,
    max_tokens: int,
) -> Outcome:
    tokens_in = tokens_out = 0
    started = time.monotonic()
    error_code, detail = "internal", None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            call = await claude.submit_fit(
                model=model,
                system=system,
                content=content,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except ClaudeUnavailableError as exc:
            error_code, detail = "unavailable", str(exc)
            log.warning("claude unavailable", extra={"data": {"attempt": attempt}})
            continue
        except ClaudeRequestError as exc:
            error_code, detail = "internal", str(exc)
            break
        tokens_in += call.tokens_in
        tokens_out += call.tokens_out
        if call.tool_input is None:
            error_code, detail = "invalid", f"no tool_use (stop_reason={call.stop_reason})"
            continue
        try:
            result = FitResult.model_validate(call.tool_input)
        except ValidationError as exc:
            error_code, detail = "invalid", exc.json(include_url=False)[:2000]
            continue
        return Outcome(result, None, None, tokens_in, tokens_out, _ms(started))
    return Outcome(None, error_code, detail, tokens_in, tokens_out, _ms(started))


def _ms(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


async def load_images(
    session: AsyncSession, storage: Storage, ids: list[str], label: str
) -> list[tuple[str, bytes, str]]:
    if not ids:
        return []
    uuids = [uuid.UUID(i) for i in ids]
    rows = (await session.scalars(select(Upload).where(Upload.id.in_(uuids)))).all()
    by_id = {str(u.id): u for u in rows}
    out: list[tuple[str, bytes, str]] = []
    for n, upload_id in enumerate(ids, start=1):
        upload = by_id.get(upload_id)
        if upload is None or upload.deleted_at is not None:
            continue
        out.append((f"{label} {n}", await storage.read(upload.path), upload.mime))
    return out


async def read_product_page(url: str | None, redis: Redis) -> product_page.ProductPage | None:
    """The product card by the buyer's link (import engine, OCR if on), or None. Best-effort."""
    try:
        result = await bridge.fetch_product(url, redis=redis, ocr=True)
    except Exception:  # the engine answers with a status; this is a last resort
        log.exception("product import crashed")
        return None
    return bridge.as_page(result) if bridge.is_read(result) and result else None


async def page_photos(page: product_page.ProductPage) -> list[tuple[str, bytes, str]]:
    """Photos from the product page, normalised like uploads. Best-effort."""
    out: list[tuple[str, bytes, str]] = []
    try:
        raws = await product_page.download_photos(page)
    except Exception:
        log.warning("product photos download failed")
        return out
    max_side = get_settings().image_max_side
    for n, raw in enumerate(raws, start=1):
        try:
            img = process_image(raw, max_side=max_side)
        except Exception as exc:  # ImageError or a broken file: skip it
            log.warning("product photo skipped", extra={"data": {"error": type(exc).__name__}})
            continue
        out.append((f"Фото со страницы товара {n}", img.data, img.mime))
    return out


async def run_analysis(
    maker: async_sessionmaker[AsyncSession],
    analysis_id: uuid.UUID,
    *,
    storage: Storage,
    claude: ClaudeClient,
    redis: Redis,
) -> None:
    async with maker() as session:
        analysis = await session.get(Analysis, analysis_id)
        if analysis is None or analysis.status not in ("queued", "processing"):
            return
        analysis.status = "processing"
        await session.commit()

        cfg = await get_check_settings(session)
        prompt = analysis.prompt_version
        try:
            if prompt is None:
                raise PromptTemplateError("analysis has no prompt version")
            product_ctx, buyer_ctx = template_context(analysis)
            user_text = render_user_template(prompt.user_template, product_ctx, buyer_ctx)
            images = await load_images(
                session, storage, analysis.product.screen_ids or [], "Скрин товара"
            )
            images += await load_images(
                session, storage, analysis.buyer_input.photo_ids or [], "Фото покупателя"
            )
        except PromptTemplateError as exc:
            await _fail(session, analysis, "template", str(exc))
            return
        except Exception as exc:  # storage or unexpected errors
            log.exception("analysis preparation failed")
            await _fail(session, analysis, "internal", type(exc).__name__)
            return

        page = await read_product_page(analysis.product.source_url, redis)
        if page is None and analysis.product.source_url:
            user_text = f"{PAGE_UNAVAILABLE_NOTE}\n\n{user_text}"
        if page is not None:
            user_text = f"{page.as_prompt_block()}\n\n{user_text}"
            images += await page_photos(page)
            if page.title and not analysis.product.title:
                analysis.product.title = page.title[:300]
            if page.garment_type and not analysis.product.garment_type:
                analysis.product.garment_type = page.garment_type  # for the admin history

        content = await build_content(images, user_text)
        try:
            outcome = await call_claude(
                claude,
                model=analysis.model,
                system=prompt.system_prompt,
                content=content,
                temperature=cfg.temperature,
                max_tokens=cfg.max_tokens,
            )
        except Exception as exc:  # never leave an analysis stuck in "processing"
            log.exception("claude call crashed")
            await _fail(session, analysis, "internal", type(exc).__name__)
            return
        analysis.tokens_in = outcome.tokens_in
        analysis.tokens_out = outcome.tokens_out
        analysis.latency_ms = outcome.latency_ms
        if outcome.result is None:
            await _fail(session, analysis, outcome.error_code or "internal", outcome.error_detail)
            return

        result_json = outcome.result.model_dump(mode="json")
        analysis.result_json = result_json
        analysis.result_text = render_result_text(outcome.result)
        analysis.status = "done"
        analysis.finished_at = utcnow()
        if outcome.result.size_chart_extracted and not analysis.product.size_chart:
            analysis.product.size_chart = outcome.result.size_chart_extracted
        await session.commit()
        log.info(
            "analysis done",
            extra={
                "data": {
                    "analysis_id": str(analysis.id),
                    "latency_ms": outcome.latency_ms,
                    "tokens_in": outcome.tokens_in,
                    "tokens_out": outcome.tokens_out,
                }
            },
        )
        try:
            await set_cached(redis, analysis.input_hash, result_json, cfg.cache_ttl_seconds)
        except Exception:  # cache is best-effort
            log.warning("cache write failed")


async def _fail(session: AsyncSession, analysis: Analysis, code: str, detail: str | None) -> None:
    analysis.status = "failed"
    analysis.error = f"{code}: {detail}" if detail else code
    analysis.finished_at = utcnow()
    await session.commit()
    log.warning("analysis failed", extra={"data": {"analysis_id": str(analysis.id), "code": code}})


def public_error(error: str | None) -> str | None:
    if not error:
        return None
    code = error.split(":", 1)[0]
    return PUBLIC_ERRORS.get(code, PUBLIC_ERRORS["internal"])
