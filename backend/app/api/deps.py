from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.db import get_session
from app.core.security import COOKIE_NAME, decode_token
from app.models import AdminUser
from app.services.claude_client import ClaudeClient
from app.services.storage import Storage


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_redis(request: Request) -> Redis:
    return request.app.state.redis


def get_storage(request: Request) -> Storage:
    return request.app.state.storage


def get_queue(request: Request) -> Any:
    """arq pool (or a test double) with an async enqueue_job(name, *args)."""
    return request.app.state.queue


def get_claude(request: Request) -> ClaudeClient:
    return request.app.state.claude


SessionDep = Annotated[AsyncSession, Depends(get_session)]
SettingsDep = Annotated[Settings, Depends(get_app_settings)]
RedisDep = Annotated[Redis, Depends(get_redis)]
StorageDep = Annotated[Storage, Depends(get_storage)]
QueueDep = Annotated[Any, Depends(get_queue)]
ClaudeDep = Annotated[ClaudeClient, Depends(get_claude)]


async def get_current_admin(
    request: Request, session: SessionDep, settings: SettingsDep
) -> AdminUser:
    token = request.cookies.get(COOKIE_NAME)
    email = decode_token(token, settings.jwt_secret.get_secret_value()) if token else None
    admin = (
        await session.scalar(select(AdminUser).where(AdminUser.email == email)) if email else None
    )
    if admin is None:
        raise HTTPException(status_code=401, detail="Нужно войти в админку")
    return admin


AdminDep = Annotated[AdminUser, Depends(get_current_admin)]
