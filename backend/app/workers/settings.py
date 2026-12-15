"""arq worker entry point: `arq app.workers.settings.WorkerSettings`."""

from typing import Any

from arq import cron
from arq.connections import RedisSettings
from redis.asyncio import Redis

from app.core.config import get_settings
from app.core.db import make_sessionmaker
from app.core.logging import setup_logging
from app.services.claude_client import AnthropicClaudeClient
from app.services.image_editor import GeminiImageEditor
from app.services.storage import make_storage
from app.workers.tasks import analyze, cleanup_expired_uploads, try_on

_settings = get_settings()


async def startup(ctx: dict[str, Any]) -> None:
    setup_logging(_settings.log_level)
    if _settings.sentry_dsn:
        import sentry_sdk

        sentry_sdk.init(dsn=_settings.sentry_dsn, send_default_pii=False)
    ctx["sessionmaker"] = make_sessionmaker(_settings.database_url)
    ctx["storage"] = make_storage(_settings)
    ctx["claude"] = AnthropicClaudeClient(
        _settings.anthropic_api_key.get_secret_value(), _settings.anthropic_timeout_seconds
    )
    ctx["app_redis"] = Redis.from_url(_settings.redis_url)
    ctx["image_editor"] = GeminiImageEditor(
        _settings.gemini_api_key.get_secret_value(),
        _settings.gemini_image_model,
        _settings.gemini_timeout_seconds,
    )


async def shutdown(ctx: dict[str, Any]) -> None:
    await ctx["app_redis"].aclose()
    await ctx["sessionmaker"].kw["bind"].dispose()


class WorkerSettings:
    functions = [analyze, try_on, cleanup_expired_uploads]
    cron_jobs = [cron(cleanup_expired_uploads, minute={5, 35}, run_at_startup=True)]
    on_startup = startup
    on_shutdown = shutdown
    redis_settings = RedisSettings.from_dsn(_settings.redis_url)
    job_timeout = 240
    max_tries = 1
    max_jobs = 8
