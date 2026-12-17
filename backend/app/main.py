from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import admin, analyses, health, products, try_ons, uploads
from app.core.config import Settings, get_settings
from app.core.logging import setup_logging


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Create shared resources unless a test already put them on app.state."""
    settings: Settings = app.state.settings
    created: list[str] = []
    state = app.state
    if not hasattr(state, "sessionmaker"):
        from app.core.db import make_sessionmaker

        state.sessionmaker = make_sessionmaker(settings.database_url)
        created.append("sessionmaker")
    if not hasattr(state, "redis"):
        from redis.asyncio import Redis

        state.redis = Redis.from_url(settings.redis_url)
        created.append("redis")
    if not hasattr(state, "queue"):
        from arq import create_pool
        from arq.connections import RedisSettings

        state.queue = await create_pool(RedisSettings.from_dsn(settings.redis_url))
        created.append("queue")
    if not hasattr(state, "storage"):
        from app.services.storage import make_storage

        state.storage = make_storage(settings)
    if not hasattr(state, "claude"):
        from app.services.claude_client import AnthropicClaudeClient

        state.claude = AnthropicClaudeClient(
            settings.anthropic_api_key.get_secret_value(), settings.anthropic_timeout_seconds
        )
    yield
    if "queue" in created:
        await state.queue.aclose()
    if "redis" in created:
        await state.redis.aclose()
    if "sessionmaker" in created:
        await state.sessionmaker.kw["bind"].dispose()


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    setup_logging(settings.log_level)
    if settings.sentry_dsn:
        import sentry_sdk

        sentry_sdk.init(dsn=settings.sentry_dsn, send_default_pii=False, traces_sample_rate=0.1)

    app = FastAPI(title="FitMe API", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )
    for module in (health, uploads, analyses, try_ons, products, admin):
        app.include_router(module.router)
    return app


app = create_app()
