import io
from collections.abc import AsyncIterator
from typing import Any

import fakeredis.aioredis
import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app import models  # noqa: F401
from app.core.config import Settings
from app.core.db import Base
from app.core.security import hash_password
from app.main import create_app
from app.models import AdminUser, PromptTemplate
from app.services.claude_client import ClaudeCall
from app.services.prompts import PROMPT_KEY, load_seed

VALID_RESULT: dict[str, Any] = {
    "recommended_size": "M",
    "alternative_size": "L",
    "alternative_reason": "свободнее в бёдрах",
    "confidence": "high",
    "verdict": "fits_with_caveats",
    "fit_by_zone": [
        {"zone": "грудь", "status": "perfect", "note": "запас 4 см"},
        {"zone": "бёдра", "status": "tight"},
    ],
    "size_chart_extracted": {"M": {"грудь": 92}},
    "explanation": "По сетке M подходит.",
    "style_tips": ["Тонкий ремень"],
    "missing_data": ["длина рукава"],
}


class FakeQueue:
    def __init__(self) -> None:
        self.jobs: list[tuple[str, tuple[Any, ...]]] = []

    async def enqueue_job(self, name: str, *args: Any) -> None:
        self.jobs.append((name, args))


class FakeClaude:
    def __init__(self, responses: list[dict[str, Any] | None] | None = None) -> None:
        self.responses = list(responses or [VALID_RESULT])
        self.calls: list[dict[str, Any]] = []

    async def submit_fit(self, **kwargs: Any) -> ClaudeCall:
        self.calls.append(kwargs)
        data = self.responses.pop(0) if self.responses else VALID_RESULT
        return ClaudeCall(tool_input=data, tokens_in=1000, tokens_out=200, stop_reason="tool_use")


class MemoryStorage:
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    async def save(self, key: str, data: bytes, mime: str) -> None:
        self.files[key] = data

    async def read(self, key: str) -> bytes:
        return self.files[key]

    async def delete(self, key: str) -> None:
        self.files.pop(key, None)


def png_bytes(size: tuple[int, int] = (400, 300), color: str = "red") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture(autouse=True)
def no_product_page_network(monkeypatch) -> None:
    """Tests never fetch real marketplace pages.

    Preview, analysis and try-on read links through bridge.fetch_product: tests patch it.
    Engine tests call engine.import_product with a mock HTTP client.
    """
    from app.services.product_import import bridge

    async def _none(*_args: Any, **_kwargs: Any) -> None:
        return None

    monkeypatch.setattr(bridge, "fetch_product", _none)


@pytest.fixture
def settings() -> Settings:
    return Settings(
        database_url="sqlite+aiosqlite:///:memory:",
        jwt_secret="test-secret",  # type: ignore[arg-type]
        frontend_url="http://test",
        storage_local_dir="/tmp/fitme-test",
    )


@pytest.fixture
async def maker(tmp_path) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    system_prompt, user_template = load_seed()
    async with maker() as session:
        session.add(PromptTemplate(key=PROMPT_KEY, version=1, system_prompt=system_prompt,
                                   user_template=user_template, is_active=True))
        session.add(AdminUser(email="admin@fitme.test", password_hash=hash_password("secret123")))
        await session.commit()
    yield maker
    await engine.dispose()


@pytest.fixture
def redis() -> fakeredis.aioredis.FakeRedis:
    return fakeredis.aioredis.FakeRedis()


@pytest.fixture
def queue() -> FakeQueue:
    return FakeQueue()


@pytest.fixture
def claude() -> FakeClaude:
    return FakeClaude()


@pytest.fixture
def storage() -> MemoryStorage:
    return MemoryStorage()


@pytest.fixture
async def client(settings, maker, redis, queue, claude, storage) -> AsyncIterator[AsyncClient]:
    app = create_app(settings)
    app.state.sessionmaker = maker
    app.state.redis = redis
    app.state.queue = queue
    app.state.claude = claude
    app.state.storage = storage
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
