import asyncio
import json
import uuid
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response
from sqlalchemy import String, and_, case, cast, func, or_, select, update

from app.api.deps import AdminDep, ClaudeDep, RedisDep, SessionDep, SettingsDep, StorageDep
from app.core.security import COOKIE_NAME, create_token, verify_password
from app.models import AdminUser, Analysis, Product, PromptTemplate, utcnow
from app.schemas.admin import (
    AdminMe,
    AnalysisDetail,
    AnalysisList,
    AnalysisListItem,
    HistorySummary,
    LoginIn,
    PromptCreate,
    PromptOut,
    PromptPatch,
    PromptTestIn,
    PromptTestOut,
    SettingsIn,
    SettingsOut,
    TestCaseOut,
)
from app.services import rate_limit
from app.services.fit_analyzer import build_content, call_claude, load_images, template_context
from app.services.images import ImageError, process_image
from app.services.prompts import (
    PROMPT_KEY,
    PromptTemplateError,
    get_check_settings,
    render_user_template,
    validate_template,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])

CASES_DIR = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "cases"
FIXTURES_DIR = CASES_DIR.parent


# ---------- auth ----------

@router.post("/login", response_model=AdminMe)
async def login(
    body: LoginIn,
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    redis: RedisDep,
) -> AdminMe:
    ip = rate_limit.client_ip(request, settings.trust_proxy)
    await rate_limit.hit(
        redis, "login", rate_limit.ip_key(ip, settings.jwt_secret.get_secret_value()), 10, 900
    )
    admin = await session.scalar(
        select(AdminUser).where(AdminUser.email == body.email.strip().lower())
    )
    if admin is None or not verify_password(body.password, admin.password_hash):
        raise HTTPException(401, "Неверный email или пароль")
    token = create_token(
        admin.email, settings.jwt_secret.get_secret_value(), settings.jwt_ttl_hours
    )
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=settings.jwt_ttl_hours * 3600,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    return AdminMe(email=admin.email, role=admin.role)


@router.post("/logout", status_code=204)
async def logout(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")


@router.get("/me", response_model=AdminMe)
async def me(admin: AdminDep) -> AdminMe:
    return AdminMe(email=admin.email, role=admin.role)


# ---------- prompts ----------

@router.get("/prompts", response_model=list[PromptOut])
async def list_prompts(
    session: SessionDep, _: AdminDep, key: str = PROMPT_KEY
) -> list[PromptTemplate]:
    rows = await session.scalars(
        select(PromptTemplate)
        .where(PromptTemplate.key == key)
        .order_by(PromptTemplate.version.desc())
    )
    return list(rows)


@router.get("/prompts/{prompt_id}", response_model=PromptOut)
async def get_prompt(prompt_id: int, session: SessionDep, _: AdminDep) -> PromptTemplate:
    prompt = await session.get(PromptTemplate, prompt_id)
    if prompt is None:
        raise HTTPException(404, "Версия не найдена")
    return prompt


@router.post("/prompts", response_model=PromptOut, status_code=201)
async def create_prompt(body: PromptCreate, session: SessionDep, admin: AdminDep) -> PromptTemplate:
    """Saving always creates a new (inactive) version."""
    try:
        validate_template(body.user_template)
    except PromptTemplateError as exc:
        raise HTTPException(422, str(exc)) from exc
    last = await session.scalar(
        select(func.max(PromptTemplate.version)).where(PromptTemplate.key == body.key)
    )
    prompt = PromptTemplate(
        key=body.key,
        version=(last or 0) + 1,
        system_prompt=body.system_prompt,
        user_template=body.user_template,
        comment=body.comment,
        is_active=False,
        created_by=admin.email,
    )
    session.add(prompt)
    await session.commit()
    await session.refresh(prompt)
    return prompt


@router.patch("/prompts/{prompt_id}", response_model=PromptOut)
async def activate_prompt(
    prompt_id: int, body: PromptPatch, session: SessionDep, _: AdminDep
) -> PromptTemplate:
    prompt = await session.get(PromptTemplate, prompt_id)
    if prompt is None:
        raise HTTPException(404, "Версия не найдена")
    await session.execute(
        update(PromptTemplate)
        .where(PromptTemplate.key == prompt.key, PromptTemplate.id != prompt.id)
        .values(is_active=False)
    )
    prompt.is_active = True
    await session.commit()
    await session.refresh(prompt)
    return prompt


@router.get("/cases", response_model=list[TestCaseOut])
async def list_cases(_: AdminDep) -> list[TestCaseOut]:
    out: list[TestCaseOut] = []
    for path in sorted(CASES_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        out.append(TestCaseOut(name=data.get("name", path.stem),
                               expected_size=(data.get("expected") or {}).get("size")))
    return out


def _load_case(name: str) -> dict[str, Any]:
    for path in CASES_DIR.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("name", path.stem) == name:
            return data
    raise HTTPException(404, "Тестовый кейс не найден")


async def _case_images(paths: list[str], label: str) -> list[tuple[str, bytes, str]]:
    out: list[tuple[str, bytes, str]] = []
    for n, rel in enumerate(paths, start=1):
        path = (FIXTURES_DIR / rel).resolve()
        if not path.is_relative_to(FIXTURES_DIR) or not path.exists():
            continue
        try:
            img = await asyncio.to_thread(process_image, path.read_bytes())
        except ImageError:
            continue
        out.append((f"{label} {n}", img.data, img.mime))
    return out


@router.post("/prompts/test", response_model=PromptTestOut)
async def test_prompt(
    body: PromptTestIn,
    session: SessionDep,
    storage: StorageDep,
    claude: ClaudeDep,
    _: AdminDep,
) -> PromptTestOut:
    """Run a draft prompt on a stored analysis or a fixture case. Nothing is saved."""
    try:
        validate_template(body.user_template)
    except PromptTemplateError as exc:
        raise HTTPException(422, str(exc)) from exc
    cfg = await get_check_settings(session)
    expected: str | None = None

    if body.analysis_id:
        analysis = await session.get(Analysis, body.analysis_id)
        if analysis is None:
            raise HTTPException(404, "Анализ не найден")
        product_ctx, buyer_ctx = template_context(analysis)
        images = await load_images(
            session, storage, analysis.product.screen_ids or [], "Скрин товара"
        )
        images += await load_images(
            session, storage, analysis.buyer_input.photo_ids or [], "Фото покупателя"
        )
    elif body.case_name:
        case_data = _load_case(body.case_name)
        p, b = case_data.get("product", {}), case_data.get("buyer", {})
        fake = SimpleNamespace(
            product=SimpleNamespace(**{k: p.get(k) for k in
                                       ("source_url", "size_text", "characteristics", "details",
                                        "garment_type")},
                                    screen_ids=p.get("screens", [])),
            buyer_input=SimpleNamespace(**{k: b.get(k) for k in
                                           ("height_cm", "weight_kg", "chest", "waist", "hips",
                                            "shoulders", "sleeve_length", "inseam", "thigh",
                                            "neck", "foot_length", "foot_width",
                                            "reference_item", "gender", "body_type",
                                            "usual_size",
                                            "fit_preference", "description")},
                                        photo_ids=b.get("photos", [])),
        )
        product_ctx, buyer_ctx = template_context(fake)
        images = await _case_images(p.get("screens", []), "Скрин товара")
        images += await _case_images(b.get("photos", []), "Фото покупателя")
        expected = (case_data.get("expected") or {}).get("size")
    else:
        raise HTTPException(422, "Выберите анализ из истории или тестовый кейс")

    try:
        user_text = render_user_template(body.user_template, product_ctx, buyer_ctx)
    except PromptTemplateError as exc:
        raise HTTPException(422, str(exc)) from exc

    outcome = await call_claude(
        claude,
        model=cfg.model,
        system=body.system_prompt,
        content=await build_content(images, user_text),
        temperature=cfg.temperature,
        max_tokens=cfg.max_tokens,
    )
    result = outcome.result.model_dump(mode="json") if outcome.result else None
    matched = None
    if expected and outcome.result:
        got = (outcome.result.recommended_size or "").strip().upper()
        acceptable = {expected.upper()}
        matched = got in acceptable
    return PromptTestOut(
        result=result,
        error=None if result else f"{outcome.error_code}: {outcome.error_detail}",
        tokens_in=outcome.tokens_in,
        tokens_out=outcome.tokens_out,
        latency_ms=outcome.latency_ms,
        expected_size=expected,
        size_matched=matched,
    )


# ---------- settings ----------

@router.get("/settings", response_model=SettingsOut)
async def get_settings_endpoint(session: SessionDep, _: AdminDep) -> Any:
    return await get_check_settings(session)


@router.put("/settings", response_model=SettingsOut)
async def put_settings(body: SettingsIn, session: SessionDep, admin: AdminDep) -> Any:
    cfg = await get_check_settings(session)
    for field, value in body.model_dump().items():
        setattr(cfg, field, value)
    cfg.updated_by = admin.email
    cfg.updated_at = utcnow()
    await session.commit()
    await session.refresh(cfg)
    return cfg


# ---------- history ----------

def _product_label(product: Product) -> str:
    text = (product.title or product.characteristics or product.size_text or "").strip()
    if not text:
        text = "Товар со скрина"
    return text if len(text) <= 60 else text[:57] + "…"


@router.get("/analyses", response_model=AnalysisList)
async def list_analyses(
    session: SessionDep,
    settings: SettingsDep,
    _: AdminDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    period_days: int | None = Query(7, ge=1, le=3650),
    status: Literal["queued", "processing", "done", "failed"] | None = None,
    verdict: Literal["fits", "fits_with_caveats", "not_recommended", "insufficient_data"]
    | None = None,
    feedback: Literal["up", "down", "none"] | None = None,
    prompt_version: int | None = None,
    q: str | None = Query(None, max_length=200),
) -> AnalysisList:
    conds = []
    if period_days:
        conds.append(Analysis.created_at >= utcnow() - timedelta(days=period_days))
    if status:
        conds.append(Analysis.status == status)
    if verdict:
        conds.append(Analysis.result_json["verdict"].as_string() == verdict)
    if feedback == "none":
        conds.append(Analysis.feedback.is_(None))
    elif feedback:
        conds.append(Analysis.feedback == feedback)
    if prompt_version:
        conds.append(PromptTemplate.version == prompt_version)
    if q:
        needle = q.strip().lstrip("#").lower().replace("-", "")
        conds.append(
            or_(
                func.replace(func.lower(cast(Analysis.id, String)), "-", "").like(f"{needle}%"),
                func.lower(Product.source_url).like(f"%{q.strip().lower()}%"),
            )
        )
    where = and_(*conds) if conds else None

    base = (
        select(Analysis)
        .join(Product, Analysis.product_id == Product.id)
        .outerjoin(PromptTemplate, Analysis.prompt_version_id == PromptTemplate.id)
    )
    if where is not None:
        base = base.where(where)

    agg = select(
        func.count(Analysis.id),
        func.sum(case((Analysis.feedback == "up", 1), else_=0)),
        func.sum(case((Analysis.feedback.is_not(None), 1), else_=0)),
        func.coalesce(func.sum(Analysis.tokens_in), 0),
        func.coalesce(func.sum(Analysis.tokens_out), 0),
        func.sum(case((Analysis.status == "failed", 1), else_=0)),
    ).select_from(Analysis).join(Product, Analysis.product_id == Product.id).outerjoin(
        PromptTemplate, Analysis.prompt_version_id == PromptTemplate.id
    )
    if where is not None:
        agg = agg.where(where)
    count, up, fb_total, t_in, t_out, failed = (await session.execute(agg)).one()
    count = count or 0

    rows = (
        await session.scalars(
            base.order_by(Analysis.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).unique().all()

    items = [
        AnalysisListItem(
            id=a.id,
            created_at=a.created_at,
            marketplace=a.product.marketplace,
            product_label=_product_label(a.product),
            recommended_size=(a.result_json or {}).get("recommended_size"),
            verdict=(a.result_json or {}).get("verdict"),
            status=a.status,
            tokens_in=a.tokens_in,
            tokens_out=a.tokens_out,
            latency_ms=a.latency_ms,
            feedback=a.feedback,
            prompt_version=a.prompt_version.version if a.prompt_version else None,
            cached=a.cached,
        )
        for a in rows
    ]
    cost = (t_in or 0) / 1e6 * settings.price_input_per_mtok + (
        t_out or 0
    ) / 1e6 * settings.price_output_per_mtok
    return AnalysisList(
        items=items,
        total=count,
        page=page,
        page_size=page_size,
        summary=HistorySummary(
            count=count,
            feedback_up=up or 0,
            feedback_total=fb_total or 0,
            tokens_in=t_in or 0,
            tokens_out=t_out or 0,
            cost_usd=round(cost, 2),
            error_rate=round((failed or 0) / count, 4) if count else 0.0,
        ),
    )


@router.get("/analyses/{analysis_id}", response_model=AnalysisDetail)
async def analysis_detail(analysis_id: uuid.UUID, session: SessionDep, _: AdminDep) -> Any:
    a = await session.get(Analysis, analysis_id)
    if a is None:
        raise HTTPException(404, "Анализ не найден")
    p, b = a.product, a.buyer_input
    return AnalysisDetail(
        id=a.id,
        status=a.status,
        created_at=a.created_at,
        finished_at=a.finished_at,
        model=a.model,
        prompt_version=a.prompt_version.version if a.prompt_version else None,
        tokens_in=a.tokens_in,
        tokens_out=a.tokens_out,
        latency_ms=a.latency_ms,
        cached=a.cached,
        feedback=a.feedback,
        error=a.error,
        product={
            "marketplace": p.marketplace,
            "source_url": p.source_url,
            "size_text": p.size_text,
            "characteristics": p.characteristics,
            "details": p.details,
            "garment_type": p.garment_type,
            "screens_count": len(p.screen_ids or []),
        },
        # Photos are personal data: only their number is shown in the admin panel.
        buyer={
            "height_cm": b.height_cm,
            "weight_kg": b.weight_kg,
            "chest": b.chest,
            "waist": b.waist,
            "hips": b.hips,
            "shoulders": b.shoulders,
            "sleeve_length": b.sleeve_length,
            "inseam": b.inseam,
            "thigh": b.thigh,
            "neck": b.neck,
            "foot_length": b.foot_length,
            "foot_width": b.foot_width,
            "reference_item": b.reference_item,
            "gender": b.gender,
            "body_type": b.body_type,
            "usual_size": b.usual_size,
            "fit_preference": b.fit_preference,
            "description": b.description,
            "photos_count": len(b.photo_ids or []),
            "consent": b.consent_at is not None,
        },
        result_json=a.result_json,
        result_text=a.result_text,
    )
