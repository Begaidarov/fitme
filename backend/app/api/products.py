from typing import Any

from fastapi import APIRouter, Request

from app.api.deps import RedisDep, SettingsDep
from app.schemas.product_import import ImportedProduct, ImportRequest
from app.services import rate_limit
from app.services.product_import import engine
from app.services.product_import.browser import make_browser
from app.services.product_import.ocr import make_ocr_engine

router = APIRouter(prefix="/api/v1/products", tags=["products"])


def _optional(request: Request, name: str, factory: Any) -> Any:
    """Browser / OCR engine, created once per app on first use (None when off)."""
    state = request.app.state
    if not hasattr(state, name):
        setattr(state, name, factory())
    return getattr(state, name)


@router.post("/import", response_model=ImportedProduct)
async def import_product(
    body: ImportRequest, request: Request, settings: SettingsDep, redis: RedisDep
) -> ImportedProduct:
    """Product card by link → unified JSON for try-on and size matching.

    Always 200 with a `status` (ok / partial / blocked / not_found / unsupported /
    invalid_url / throttled / error); 429 when this client sends too many links.
    """
    ip = rate_limit.client_ip(request, settings.trust_proxy)
    ident = rate_limit.ip_key(ip, settings.jwt_secret.get_secret_value())
    await rate_limit.hit(redis, "import", ident, settings.import_limit_per_hour, 3600)
    browser = _optional(request, "import_browser",
                        lambda: make_browser(settings.import_browser_enabled, engine.USER_AGENT))
    ocr_engine = (
        _optional(request, "import_ocr", lambda: make_ocr_engine(settings.import_ocr_enabled))
        if body.ocr else None
    )
    return await engine.import_product(
        body.url,
        settings=settings,
        redis=redis,
        ocr=body.ocr,
        client=getattr(request.app.state, "import_client", None),
        browser=browser,
        ocr_engine=ocr_engine,
    )
