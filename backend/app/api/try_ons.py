import uuid
from datetime import UTC

from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import aliased

from app.api.analyses import _check_uploads, _validation_error
from app.api.deps import QueueDep, RedisDep, SessionDep, SettingsDep, StorageDep
from app.models import Analysis, TryOn, Upload, utcnow
from app.schemas.analysis import AnalysisCreated, TryOnCreate, TryOnPublic
from app.schemas.fit_result import FitResult
from app.services import rate_limit
from app.services.try_on import find_option, public_error

router = APIRouter(prefix="/api", tags=["try-on"])

TRY_ON_LIMIT_PER_HOUR = 10  # each picture costs money: keep it lower than analyses


async def _reusable_try_on(
    session: SessionDep, analysis: Analysis, size: str, photo: Upload
) -> TryOn | None:
    """A try-on already made (or in progress) for the same picture: no second charge.

    Same photo content, same size and the same analysis input (a cached analysis has
    the same answer, so the same picture) — the photo still on hand.
    """
    used = aliased(Upload)
    return await session.scalar(
        select(TryOn)
        .join(Analysis, Analysis.id == TryOn.analysis_id)
        .join(used, used.id == TryOn.photo_id)
        .where(
            TryOn.size == size,
            TryOn.status != "failed",
            used.sha256 == photo.sha256,
            used.deleted_at.is_(None),
            (Analysis.id == analysis.id) | (Analysis.input_hash == analysis.input_hash),
        )
        .order_by((Analysis.id == analysis.id).desc(), TryOn.created_at.desc())
        .limit(1)
    )


@router.post("/analyses/{analysis_id}/try-ons", response_model=AnalysisCreated, status_code=201)
async def create_try_on(
    analysis_id: uuid.UUID,
    body: TryOnCreate,
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    redis: RedisDep,
    queue: QueueDep,
) -> AnalysisCreated:
    if settings.try_on_provider is None:
        raise HTTPException(503, "Примерка пока недоступна")
    analysis = await session.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(404, "Анализ не найден")
    if analysis.status != "done" or not analysis.result_json:
        raise HTTPException(409, "Примерка доступна после подбора размера")
    option = find_option(FitResult.model_validate(analysis.result_json), body.size)
    if option is None:
        raise _validation_error("size", "Для этого размера примерка недоступна")

    if body.photo_id is not None:
        if not body.consent:
            raise _validation_error("consent", "Нужно согласие на обработку фото")
        await _check_uploads(session, [body.photo_id], "buyer_photo", "photo_id")
        photo_id = body.photo_id
        upload = await session.get(Upload, photo_id)
    else:
        # The photo from the form, consented together with the analysis.
        buyer = analysis.buyer_input
        form_photos = buyer.photo_ids or []
        if not form_photos or buyer.consent_at is None:
            raise _validation_error("photo_id", "Загрузите фото для примерки")
        photo_id = uuid.UUID(form_photos[0])
        upload = await session.get(Upload, photo_id)
        if upload is None or upload.deleted_at is not None:
            raise _validation_error("photo_id", "Фото уже удалено — загрузите его ещё раз")

    # The result page starts a try-on by itself, buyers press the button twice or upload
    # the same photo again: none of it pays for a second picture.
    if upload is not None:
        existing = await _reusable_try_on(session, analysis, option.size, upload)
        if existing is not None:
            return AnalysisCreated(id=existing.id, status=existing.status)

    ip = rate_limit.client_ip(request, settings.trust_proxy)
    ident = rate_limit.ip_key(ip, settings.jwt_secret.get_secret_value())
    await rate_limit.hit(redis, "try_on", ident, TRY_ON_LIMIT_PER_HOUR, 3600)

    try_on = TryOn(
        analysis_id=analysis.id,
        size=option.size,
        photo_id=photo_id,
        status="queued",
        model=settings.try_on_model,
        consent_at=utcnow(),
    )
    session.add(try_on)
    await session.commit()
    await queue.enqueue_job("try_on", str(try_on.id))
    return AnalysisCreated(id=try_on.id, status=try_on.status)


async def _get_try_on(session: SessionDep, try_on_id: uuid.UUID) -> TryOn:
    try_on = await session.get(TryOn, try_on_id)
    if try_on is None:
        raise HTTPException(404, "Примерка не найдена")
    return try_on


@router.get("/try-ons/{try_on_id}", response_model=TryOnPublic)
async def get_try_on(try_on_id: uuid.UUID, session: SessionDep) -> TryOnPublic:
    t = await _get_try_on(session, try_on_id)
    return TryOnPublic(
        id=t.id,
        status=t.status,  # type: ignore[arg-type]
        size=t.size,
        fit_summary=t.fit_summary,
        image_url=f"/api/try-ons/{t.id}/image" if t.status == "done" and t.result_id else None,
        error=public_error(t.error) if t.status == "failed" else None,
    )


@router.get("/try-ons/{try_on_id}/image")
async def get_try_on_image(
    try_on_id: uuid.UUID, session: SessionDep, storage: StorageDep
) -> Response:
    """The picture is personal data: unguessable id, private cache, gone after expiry.

    A picture never changes, so the browser keeps it as long as we do.
    """
    t = await _get_try_on(session, try_on_id)
    upload = await session.get(Upload, t.result_id) if t.result_id else None
    if upload is None or upload.deleted_at is not None:
        raise HTTPException(404, "Картинка уже удалена")
    try:
        data = await storage.read(upload.path)
    except FileNotFoundError as exc:
        raise HTTPException(404, "Картинка уже удалена") from exc
    return Response(
        content=data,
        media_type=upload.mime,
        headers={
            "Cache-Control": f"private, max-age={_image_max_age(upload)}, immutable",
            "X-Robots-Tag": "noindex",
        },
    )


def _image_max_age(upload: Upload) -> int:
    """Seconds until the picture is deleted (at least a minute, at most 30 days)."""
    if upload.expires_at is None:
        return 30 * 86400
    expires = upload.expires_at
    if expires.tzinfo is None:  # SQLite in tests drops the zone
        expires = expires.replace(tzinfo=UTC)
    left = int((expires - utcnow()).total_seconds())
    return max(60, min(left, 30 * 86400))
