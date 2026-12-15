from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.deps import RedisDep, SessionDep, SettingsDep
from app.schemas.analysis import PublicConfig
from app.services.prompts import get_check_settings

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
async def health(session: SessionDep, redis: RedisDep) -> JSONResponse:
    checks = {"postgres": False, "redis": False}
    try:
        await session.execute(text("SELECT 1"))
        checks["postgres"] = True
    except Exception:  # noqa: S110 — reported in the response
        pass
    try:
        checks["redis"] = bool(await redis.ping())
    except Exception:  # noqa: S110
        pass
    ok = all(checks.values())
    return JSONResponse(
        status_code=200 if ok else 503, content={"status": "ok" if ok else "degraded", **checks}
    )


@router.get("/config", response_model=PublicConfig)
async def public_config(session: SessionDep, settings: SettingsDep) -> PublicConfig:
    """Form limits for the frontend (from check_settings)."""
    cfg = await get_check_settings(session)
    return PublicConfig(
        max_screens=cfg.max_screens,
        max_photos=cfg.max_photos,
        required_fields=list(cfg.required_fields or []),
        photo_retention_days=cfg.photo_retention_days,
        max_upload_mb=settings.max_upload_mb,
        try_on_enabled=settings.try_on_provider is not None,
        try_on_provider=settings.try_on_provider,
    )
