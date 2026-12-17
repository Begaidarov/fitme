import logging
import re
import uuid
from urllib.parse import urlparse

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select

from app.api.deps import QueueDep, RedisDep, SessionDep, SettingsDep
from app.models import Analysis, BuyerInput, Product, TryOn, Upload, utcnow
from app.schemas.analysis import (
    AnalysisCreate,
    AnalysisCreated,
    AnalysisPublic,
    BuyerSummary,
    FeedbackIn,
    ProductPreview,
    ProductSummary,
    TryOnBrief,
    TryOnSize,
)
from app.schemas.fit_result import FitResult, render_result_text
from app.services import rate_limit
from app.services.cache import get_cached, input_hash
from app.services.fit_analyzer import public_error
from app.services.product_import import bridge
from app.services.prompts import get_active_prompt, get_check_settings
from app.services.try_on import size_options

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["analyses"])

MARKETPLACES = {
    "wildberries": "Wildberries",
    "wb.ru": "Wildberries",
    "ozon": "Ozon",
    "kaspi": "Kaspi",
    "lamoda": "Lamoda",
    "1688": "1688",
    "taobao": "Taobao",
}


def detect_marketplace(url: str | None) -> str | None:
    if not url:
        return None
    host = (urlparse(url if "://" in url else f"https://{url}").hostname or "").lower()
    for needle, name in MARKETPLACES.items():
        if needle in host:
            return name
    return "Другой"


def _validation_error(field: str, message: str) -> HTTPException:
    return HTTPException(status_code=422, detail=[{"loc": ["body", *field.split(".")],
                                                  "msg": message, "type": "value_error"}])


async def _check_uploads(
    session: SessionDep, ids: list[uuid.UUID], kind: str, field: str
) -> list[Upload]:
    if not ids:
        return []
    if len(set(ids)) != len(ids):
        raise _validation_error(field, "Один и тот же файл добавлен дважды")
    rows = (await session.scalars(select(Upload).where(Upload.id.in_(ids)))).all()
    by_id = {u.id: u for u in rows}
    ordered: list[Upload] = []
    for upload_id in ids:
        upload = by_id.get(upload_id)
        if upload is None or upload.kind != kind or upload.deleted_at is not None:
            raise _validation_error(field, "Файл не найден — загрузите его ещё раз")
        ordered.append(upload)
    return ordered


PREVIEW_LIMIT_PER_HOUR = 60
LINK_RE = re.compile(r"^https?://[^\s/]+\.[^\s/]+(?:/\S*)?$", re.I)


@router.get("/product-preview", response_model=ProductPreview)
async def product_preview(
    url: str, request: Request, settings: SettingsDep, redis: RedisDep
) -> ProductPreview:
    """What the import engine read by the link: the form fills the garment type and tells the
    buyer whether the card (sizes, size table) was read or screenshots are needed.

    The result is cached, so the analysis and the try-on reuse it without a new request.
    """
    if not LINK_RE.match(url.strip()):
        return ProductPreview(title=None, garment_type=None)
    ip = rate_limit.client_ip(request, settings.trust_proxy)
    ident = rate_limit.ip_key(ip, settings.jwt_secret.get_secret_value())
    await rate_limit.hit(redis, "preview", ident, PREVIEW_LIMIT_PER_HOUR, 3600)
    result = await bridge.fetch_product(url, redis=redis)
    if result is None:
        return ProductPreview(title=None, garment_type=None)
    sizes = [s.label for s in result.sizes] or list(
        dict.fromkeys(v.size for v in result.variants if v.size))
    return ProductPreview(
        title=result.product.title,
        garment_type=result.product.garment_type,
        status=result.status,
        message=result.message,
        sizes=sizes[:40],
        size_table=bool(result.size_tables),
    )


@router.post("/analyses", response_model=AnalysisCreated, status_code=201)
async def create_analysis(
    body: AnalysisCreate,
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    redis: RedisDep,
    queue: QueueDep,
) -> AnalysisCreated:
    cfg = await get_check_settings(session)
    product_in, buyer_in = body.product, body.buyer
    required = set(cfg.required_fields or [])

    if "height" in required and buyer_in.height_cm is None:
        raise _validation_error("buyer.height_cm", "Укажите рост")
    if "weight" in required and buyer_in.weight_kg is None:
        raise _validation_error("buyer.weight_kg", "Укажите вес")
    if buyer_in.height_cm is None or buyer_in.weight_kg is None:
        # buyer_inputs.height_cm / weight_kg are NOT NULL in the PRD data model.
        raise _validation_error("buyer.height_cm", "Укажите рост и вес")
    # The item must be identified somehow: a link is enough, a screen is optional.
    if "screens_or_size_text" in required and not (
        product_in.source_url or product_in.screen_ids or product_in.size_text
    ):
        raise _validation_error("product.source_url", "Вставьте ссылку на товар или добавьте скрин")
    if "measurements" in required and not (
        buyer_in.chest
        or buyer_in.waist
        or buyer_in.hips
        or buyer_in.shoulders
        or buyer_in.sleeve_length
        or buyer_in.inseam
        or buyer_in.thigh
        or buyer_in.neck
        or buyer_in.foot_length
        or buyer_in.foot_width
    ):
        raise _validation_error("buyer.chest", "Укажите хотя бы один обхват")
    if len(product_in.screen_ids) > cfg.max_screens:
        raise _validation_error("product.screen_ids", f"Не больше {cfg.max_screens} скринов")
    if len(buyer_in.photo_ids) > cfg.max_photos:
        raise _validation_error("buyer.photo_ids", f"Не больше {cfg.max_photos} фото")
    if buyer_in.photo_ids and not buyer_in.consent:
        raise _validation_error("buyer.consent", "Нужно согласие на обработку фото")

    screens = await _check_uploads(
        session, product_in.screen_ids, "product_screen", "product.screen_ids"
    )
    photos = await _check_uploads(session, buyer_in.photo_ids, "buyer_photo", "buyer.photo_ids")

    ip = rate_limit.client_ip(request, settings.trust_proxy)
    ident = rate_limit.ip_key(ip, settings.jwt_secret.get_secret_value())
    await rate_limit.hit(redis, "analysis", ident, cfg.rate_limit_per_hour, 3600)

    try:
        prompt = await get_active_prompt(session)
    except LookupError as exc:
        log.error("no active prompt")
        raise HTTPException(503, "Сервис ещё не настроен. Попробуйте позже.") from exc

    characteristics = product_in.characteristics.as_text()
    hash_payload = {
        "product": {
            "source_url": product_in.source_url,
            "size_text": product_in.size_text,
            "characteristics": characteristics,
            "details": product_in.details,
            "garment_type": product_in.garment_type,
            "screens": [u.sha256 for u in screens],
        },
        "buyer": {
            **buyer_in.model_dump(exclude={"photo_ids", "consent"}),
            "photos": [u.sha256 for u in photos],
        },
    }
    digest = input_hash(hash_payload, prompt.id, cfg.model)

    product = Product(
        source_url=product_in.source_url,
        marketplace=detect_marketplace(product_in.source_url),
        size_text=product_in.size_text,
        characteristics=characteristics,
        details=product_in.details,
        garment_type=product_in.garment_type,
        screen_ids=[str(u.id) for u in screens],
    )
    buyer = BuyerInput(
        height_cm=buyer_in.height_cm,
        weight_kg=buyer_in.weight_kg,
        chest=buyer_in.chest,
        waist=buyer_in.waist,
        hips=buyer_in.hips,
        shoulders=buyer_in.shoulders,
        sleeve_length=buyer_in.sleeve_length,
        inseam=buyer_in.inseam,
        thigh=buyer_in.thigh,
        neck=buyer_in.neck,
        foot_length=buyer_in.foot_length,
        foot_width=buyer_in.foot_width,
        reference_item=buyer_in.reference_item,
        gender=buyer_in.gender,
        body_type=buyer_in.body_type,
        usual_size=buyer_in.usual_size,
        fit_preference=buyer_in.fit_preference,
        description=buyer_in.description,
        photo_ids=[str(u.id) for u in photos],
        consent_at=utcnow() if buyer_in.consent else None,
    )
    analysis = Analysis(
        product=product,
        buyer_input=buyer,
        prompt_version_id=prompt.id,
        model=cfg.model,
        status="queued",
        input_hash=digest,
    )

    cached = None
    try:
        cached = await get_cached(redis, digest)
    except Exception:
        log.warning("cache read failed")
    if cached:
        try:
            result = FitResult.model_validate(cached)
        except ValueError:
            result = None
        if result is not None:
            analysis.status = "done"
            analysis.cached = True
            analysis.result_json = cached
            analysis.result_text = render_result_text(result)
            analysis.latency_ms = 0
            analysis.finished_at = utcnow()

    session.add(analysis)
    await session.commit()

    if analysis.status == "queued":
        await queue.enqueue_job("analyze", str(analysis.id))
    return AnalysisCreated(id=analysis.id, status=analysis.status)


async def _get_analysis(session: SessionDep, analysis_id: uuid.UUID) -> Analysis:
    analysis = await session.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(404, "Анализ не найден")
    return analysis


@router.get("/analyses/{analysis_id}", response_model=AnalysisPublic)
async def get_analysis(analysis_id: uuid.UUID, session: SessionDep) -> AnalysisPublic:
    a = await _get_analysis(session, analysis_id)
    result = FitResult.model_validate(a.result_json) if a.result_json else None
    try_ons = (
        await session.scalars(
            select(TryOn).where(TryOn.analysis_id == a.id).order_by(TryOn.created_at.desc())
        )
    ).all()
    return AnalysisPublic(
        id=a.id,
        status=a.status,  # type: ignore[arg-type]
        created_at=a.created_at,
        result=result,
        try_on_sizes=[
            TryOnSize(size=o.size, summary=o.summary) for o in size_options(result)
        ]
        if result
        else [],
        try_ons=[TryOnBrief(id=t.id, size=t.size, status=t.status) for t in try_ons],
        error=public_error(a.error) if a.status == "failed" else None,
        feedback=a.feedback,  # type: ignore[arg-type]
        product=ProductSummary(
            marketplace=a.product.marketplace,
            source_url=a.product.source_url,
            title=a.product.title,
            characteristics=a.product.characteristics,
            screens_count=len(a.product.screen_ids or []),
            garment_type=a.product.garment_type,  # type: ignore[arg-type]
        ),
        buyer=BuyerSummary(
            height_cm=a.buyer_input.height_cm,
            weight_kg=a.buyer_input.weight_kg,
            chest=a.buyer_input.chest,
            waist=a.buyer_input.waist,
            hips=a.buyer_input.hips,
            shoulders=a.buyer_input.shoulders,
            sleeve_length=a.buyer_input.sleeve_length,
            inseam=a.buyer_input.inseam,
            thigh=a.buyer_input.thigh,
            neck=a.buyer_input.neck,
            foot_length=a.buyer_input.foot_length,
            foot_width=a.buyer_input.foot_width,
            reference_item=a.buyer_input.reference_item,
            gender=a.buyer_input.gender,  # type: ignore[arg-type]
            body_type=a.buyer_input.body_type,  # type: ignore[arg-type]
            usual_size=a.buyer_input.usual_size,
            fit_preference=a.buyer_input.fit_preference,
            photos_count=len(a.buyer_input.photo_ids or []),
        ),
    )


@router.post("/analyses/{analysis_id}/feedback", status_code=204)
async def set_feedback(analysis_id: uuid.UUID, body: FeedbackIn, session: SessionDep) -> None:
    a = await _get_analysis(session, analysis_id)
    if a.status != "done":
        raise HTTPException(409, "Отзыв можно оставить после получения результата")
    a.feedback = body.value
    await session.commit()
