"""arq background tasks: Claude analysis and personal-data cleanup."""

import logging
import uuid
from typing import Any

from sqlalchemy import select

from app.models import Upload, utcnow
from app.services.fit_analyzer import run_analysis
from app.services.try_on import run_try_on

log = logging.getLogger(__name__)


async def analyze(ctx: dict[str, Any], analysis_id: str) -> None:
    await run_analysis(
        ctx["sessionmaker"],
        uuid.UUID(analysis_id),
        storage=ctx["storage"],
        claude=ctx["claude"],
        redis=ctx["app_redis"],
    )


async def try_on(ctx: dict[str, Any], try_on_id: str) -> None:
    await run_try_on(
        ctx["sessionmaker"],
        uuid.UUID(try_on_id),
        storage=ctx["storage"],
        editor=ctx["image_editor"],
        redis=ctx["app_redis"],
    )


async def cleanup_expired_uploads(ctx: dict[str, Any]) -> int:
    """Delete buyer photos and try-on pictures whose expires_at has passed."""
    maker, storage = ctx["sessionmaker"], ctx["storage"]
    removed = 0
    async with maker() as session:
        rows = (
            await session.scalars(
                select(Upload).where(
                    Upload.expires_at.is_not(None),
                    Upload.expires_at < utcnow(),
                    Upload.deleted_at.is_(None),
                )
            )
        ).all()
        for upload in rows:
            try:
                await storage.delete(upload.path)
            except FileNotFoundError:
                pass
            except Exception:
                log.exception("failed to delete upload")
                continue
            upload.deleted_at = utcnow()
            removed += 1
        await session.commit()
    if removed:
        log.info("expired uploads removed", extra={"data": {"count": removed}})
    return removed
