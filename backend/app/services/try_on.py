"""Virtual try-on: the buyer's photo wearing the item in a chosen size.

Plain try-on models tailor the garment to the body. Here the fit comes from the
Claude analysis instead: `size_looks[].look` says where each edge ends on this
body and how loose or tight each zone is, and the image model is told to draw
exactly that — too big, too tight or too short included.
"""

import asyncio
import dataclasses
import logging
import time
import uuid
from datetime import timedelta

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.models import Analysis, TryOn, Upload, utcnow
from app.schemas.fit_result import FitResult
from app.services import product_page
from app.services.fit_analyzer import load_images
from app.services.image_editor import (
    EditRefusedError,
    EditRequestError,
    EditUnavailableError,
    ImageEditor,
)
from app.services.images import process_image
from app.services.product_import import bridge
from app.services.prompts import get_check_settings
from app.services.storage import Storage

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 2
GARMENT_PHOTOS = 2  # the first gallery photos show the item; the last ones are size charts

PUBLIC_ERRORS = {
    "unavailable": "Сервис примерки сейчас перегружен. Попробуйте ещё раз через минуту.",
    "refused": "Не получилось сделать примерку по этому фото. Попробуйте другое: "
    "в полный рост, один человек, хороший свет.",
    "no_garment": "Не нашли фото товара. Добавьте ссылку на Wildberries или Kaspi "
    "или скрин товара и сделайте подбор заново.",
    "photo_expired": "Фото уже удалено. Загрузите его ещё раз.",
    "internal": "Что-то пошло не так. Попробуйте ещё раз.",
}

ZONE_EN = {
    "плечи": "shoulders",
    "грудь": "chest",
    "талия": "waist",
    "бёдра": "hips",
    "длина": "length",
    "рукав": "sleeves",
    "стопа": "foot length",
    "полнота": "foot width",
}
STATUS_EN = {
    "loose": "visibly loose, with extra fabric",
    "tight": "tight, the fabric visibly pulls and strains",
    "perfect": "fits well",
}
GARMENT_EN = {
    "top": "a top (shirt, sweater, jacket or similar)",
    "bottom": "a bottom (trousers, jeans, skirt or shorts)",
    "full": "a dress, jumpsuit or suit",
    "shoes": "a pair of shoes",
}


@dataclasses.dataclass
class SizeOption:
    size: str
    summary: str
    look: str


def size_options(result: FitResult) -> list[SizeOption]:
    """Sizes that can be tried on: those Claude described, else the recommended one."""
    options = [SizeOption(s.size, s.summary, s.look) for s in result.size_looks]
    if options or not result.recommended_size:
        return options
    # Older analyses (before size_looks) — build the look from the zone verdicts.
    zones = [
        f"{ZONE_EN[z.zone]}: {STATUS_EN[z.status]}" + (f" ({z.note})" if z.note else "")
        for z in result.fit_by_zone
        if z.status != "unknown"
    ]
    if not zones:
        return []
    summary = result.alternative_reason or "Рекомендованный размер."
    return [SizeOption(result.recommended_size, summary, "; ".join(zones))]


def find_option(result: FitResult, size: str) -> SizeOption | None:
    want = size.strip().casefold()
    return next((o for o in size_options(result) if o.size.strip().casefold() == want), None)


def build_prompt(analysis: Analysis, option: SizeOption) -> str:
    buyer = analysis.buyer_input
    kind = analysis.product.garment_type
    what = GARMENT_EN.get(kind or "", "the clothing item")
    replace = (
        "Replace only the footwear."
        if kind == "shoes"
        else "Replace only the clothing this item would cover; keep everything else."
    )
    body = [f"height {buyer.height_cm} cm", f"weight {buyer.weight_kg} kg"]
    for name, value in (
        ("chest", buyer.chest),
        ("waist", buyer.waist),
        ("hips", buyer.hips),
        ("inside leg", buyer.inseam),
        ("foot length", buyer.foot_length),
    ):
        if value:
            body.append(f"{name} {value} cm")
    return (
        "Virtual fitting room. The first image is a photo of a real person. The other "
        f"images show {what} from an online store.\n"
        f"Dress the person in exactly this item — same colour, fabric, print and details — "
        f"in size {option.size}. {replace} Keep the face, body shape, pose, hands, "
        "background and lighting of the first image unchanged.\n"
        "The fit must be honest for THIS body in THIS size. Do not idealise it and do not "
        "tailor the item to the body. Show it exactly like this:\n"
        f"{option.look}\n"
        f"The person: {', '.join(body)}.\n"
        "If the store images show a model, ignore the model's body and take only the item. "
        "Photorealistic, same framing as the first image."
    )


async def garment_images(
    session: AsyncSession, storage: Storage, analysis: Analysis, redis: Redis | None = None
) -> list[tuple[str, bytes, str]]:
    """Photos of the item: from the product card (cached import), else the buyer's screens."""
    out: list[tuple[str, bytes, str]] = []
    try:
        result = await bridge.fetch_product(analysis.product.source_url, redis=redis)
    except Exception:
        log.exception("try-on: product import crashed")
        result = None
    if result is not None and (urls := bridge.garment_photo_urls(result, GARMENT_PHOTOS)):
        head = product_page.ProductPage(result.source.marketplace or "web", None, photo_urls=urls)
        try:
            raws = await product_page.download_photos(head)
        except Exception:
            log.warning("try-on: product photos download failed")
            raws = []
        max_side = get_settings().image_max_side
        for raw in raws:
            try:
                img = await asyncio.to_thread(process_image, raw, max_side)
            except Exception as exc:  # a broken file: skip it
                log.warning("try-on: product photo skipped", extra={"data": {
                    "error": type(exc).__name__}})
                continue
            out.append(("Store photo of the item:", img.data, img.mime))
    if out:
        return out
    screens = await load_images(
        session, storage, (analysis.product.screen_ids or [])[:GARMENT_PHOTOS], "Store screenshot"
    )
    return [(f"{label}:", data, mime) for label, data, mime in screens]


async def run_try_on(
    maker: async_sessionmaker[AsyncSession],
    try_on_id: uuid.UUID,
    *,
    storage: Storage,
    editor: ImageEditor | None,
    redis: Redis | None = None,
) -> None:
    async with maker() as session:
        try_on = await session.get(TryOn, try_on_id)
        if try_on is None or try_on.status not in ("queued", "processing"):
            return
        if editor is None:  # the key was removed after the job was queued
            await _fail(session, try_on, "internal", "no image editor configured")
            return
        try_on.status = "processing"
        await session.commit()
        started = time.monotonic()

        try:
            analysis = await session.get(Analysis, try_on.analysis_id)
            result = (
                FitResult.model_validate(analysis.result_json)
                if analysis and analysis.result_json
                else None
            )
            option = find_option(result, try_on.size) if result else None
            if analysis is None or option is None:
                await _fail(session, try_on, "internal", "no fit description")
                return
            photo = await session.get(Upload, try_on.photo_id)
            if photo is None or photo.deleted_at is not None:
                await _fail(session, try_on, "photo_expired", None)
                return
            person = ("Photo of the person:", await storage.read(photo.path), photo.mime)
            items = await garment_images(session, storage, analysis, redis)
            if not items:
                await _fail(session, try_on, "no_garment", None)
                return
            prompt = build_prompt(analysis, option)
        except Exception as exc:
            log.exception("try-on preparation failed")
            await _fail(session, try_on, "internal", type(exc).__name__)
            return

        code, detail, image = "internal", None, None
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                image = await editor.edit(prompt=prompt, images=[person, *items])
                break
            except EditUnavailableError as exc:
                code, detail = "unavailable", str(exc)
                log.warning("try-on model unavailable", extra={"data": {"attempt": attempt}})
            except EditRefusedError as exc:
                code, detail = "refused", str(exc)
                break
            except EditRequestError as exc:
                code, detail = "internal", str(exc)
                break
            except Exception as exc:
                log.exception("try-on call crashed")
                code, detail = "internal", type(exc).__name__
                break
        try_on.latency_ms = int((time.monotonic() - started) * 1000)
        if image is None:
            await _fail(session, try_on, code, detail)
            return

        try:
            saved = await save_result(session, storage, image)
        except Exception as exc:
            log.exception("try-on result could not be saved")
            await _fail(session, try_on, "internal", type(exc).__name__)
            return
        try_on.result_id = saved.id
        try_on.fit_summary = option.summary
        try_on.status = "done"
        try_on.finished_at = utcnow()
        await session.commit()
        log.info(
            "try-on done",
            extra={"data": {"try_on_id": str(try_on.id), "latency_ms": try_on.latency_ms}},
        )


async def save_result(session: AsyncSession, storage: Storage, raw: bytes) -> Upload:
    """The picture shows the buyer, so it is personal data and expires like their photo."""
    cfg = await get_check_settings(session)
    img = await asyncio.to_thread(process_image, raw, get_settings().image_max_side)
    upload_id = uuid.uuid4()
    key = f"try_on_result/{upload_id}.jpg"
    await storage.save(key, img.data, img.mime)
    upload = Upload(
        id=upload_id,
        kind="try_on_result",
        path=key,
        mime=img.mime,
        size=len(img.data),
        width=img.width,
        height=img.height,
        sha256=img.sha256,
        expires_at=utcnow() + timedelta(days=cfg.photo_retention_days),
    )
    session.add(upload)
    return upload


async def _fail(session: AsyncSession, try_on: TryOn, code: str, detail: str | None) -> None:
    try_on.status = "failed"
    try_on.error = f"{code}: {detail}" if detail else code
    try_on.finished_at = utcnow()
    await session.commit()
    log.warning("try-on failed", extra={"data": {"try_on_id": str(try_on.id), "code": code}})


def public_error(error: str | None) -> str | None:
    if not error:
        return None
    return PUBLIC_ERRORS.get(error.split(":", 1)[0], PUBLIC_ERRORS["internal"])
