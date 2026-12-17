from fastapi import APIRouter, Request

from app.api.deps import RedisDep, SettingsDep
from app.schemas.product_import import ImportedProduct, ImportRequest
from app.services import rate_limit
from app.services.product_import import bridge, engine

router = APIRouter(prefix="/api/v1/products", tags=["products"])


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
    return await engine.import_product(
        body.url,
        settings=settings,
        redis=redis,
        ocr=body.ocr,
        browser=bridge.browser(),
        ocr_engine=bridge.ocr_engine() if body.ocr else None,
    )
