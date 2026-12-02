import asyncio
import uuid
from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel

from app.api.deps import RedisDep, SessionDep, SettingsDep, StorageDep
from app.models import Upload, utcnow
from app.services import rate_limit
from app.services.images import ImageError, process_image
from app.services.prompts import get_check_settings

router = APIRouter(prefix="/api", tags=["uploads"])

UploadKind = Literal["product_screen", "buyer_photo"]


class UploadOut(BaseModel):
    id: uuid.UUID
    kind: UploadKind
    width: int
    height: int
    size: int


@router.post("/uploads", response_model=UploadOut, status_code=201)
async def create_upload(
    request: Request,
    session: SessionDep,
    settings: SettingsDep,
    redis: RedisDep,
    storage: StorageDep,
    file: UploadFile = File(...),
    kind: UploadKind = Form(...),
) -> UploadOut:
    cfg = await get_check_settings(session)
    ip = rate_limit.client_ip(request, settings.trust_proxy)
    ident = rate_limit.ip_key(ip, settings.jwt_secret.get_secret_value())
    # Each analysis needs up to max_screens + max_photos files.
    upload_limit = cfg.rate_limit_per_hour * (cfg.max_screens + cfg.max_photos + 2)
    await rate_limit.hit(redis, "upload", ident, upload_limit, 3600)

    limit = settings.max_upload_mb * 1024 * 1024
    raw = await file.read(limit + 1)
    if len(raw) > limit:
        raise HTTPException(413, f"Файл больше {settings.max_upload_mb} МБ")
    if not raw:
        raise HTTPException(422, "Пустой файл")

    try:
        image = await asyncio.to_thread(process_image, raw, settings.image_max_side)
    except ImageError as exc:
        raise HTTPException(415, str(exc)) from exc

    upload_id = uuid.uuid4()
    key = f"{kind}/{upload_id}.jpg"
    await storage.save(key, image.data, image.mime)
    expires_at = (
        utcnow() + timedelta(days=cfg.photo_retention_days) if kind == "buyer_photo" else None
    )
    upload = Upload(
        id=upload_id,
        kind=kind,
        path=key,
        mime=image.mime,
        size=len(image.data),
        width=image.width,
        height=image.height,
        sha256=image.sha256,
        expires_at=expires_at,
    )
    session.add(upload)
    await session.commit()
    return UploadOut(
        id=upload_id, kind=kind, width=image.width, height=image.height, size=len(image.data)
    )
