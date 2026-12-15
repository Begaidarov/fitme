import uuid
from datetime import timedelta

from sqlalchemy import select

from app.models import Analysis, Upload, utcnow
from app.services.fit_analyzer import run_analysis
from app.workers.tasks import cleanup_expired_uploads
from tests.conftest import VALID_RESULT, FakeClaude, png_bytes

BUYER = {"height_cm": 168, "weight_kg": 60, "chest": 88, "fit_preference": "regular"}


async def upload(client, kind: str = "product_screen") -> str:
    r = await client.post(
        "/api/uploads",
        files={"file": ("chart.png", png_bytes(), "image/png")},
        data={"kind": kind},
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


async def login(client) -> None:
    r = await client.post(
        "/api/admin/login", json={"email": "admin@fitme.test", "password": "secret123"}
    )
    assert r.status_code == 200, r.text


async def test_health(client) -> None:
    r = await client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "postgres": True, "redis": True}


async def test_public_config(client) -> None:
    r = await client.get("/api/config")
    assert r.status_code == 200
    assert r.json()["max_screens"] == 5


async def test_upload_rejects_non_image(client) -> None:
    r = await client.post(
        "/api/uploads",
        files={"file": ("x.png", b"hello", "image/png")},
        data={"kind": "product_screen"},
    )
    assert r.status_code == 415


async def test_buyer_photo_gets_expiry(client, maker) -> None:
    photo_id = await upload(client, "buyer_photo")
    async with maker() as s:
        u = await s.get(Upload, uuid.UUID(photo_id))
        assert u.expires_at is not None


async def test_requires_link_or_screen(client) -> None:
    r = await client.post("/api/analyses", json={"product": {}, "buyer": BUYER})
    assert r.status_code == 422
    assert "ссылку" in r.text


async def test_shoulders_saved_and_validated(client) -> None:
    product = {"source_url": "https://kaspi.kz/shop/p/x-12345678/"}
    bad = await client.post(
        "/api/analyses", json={"product": product, "buyer": {**BUYER, "shoulders": 10}}
    )
    assert bad.status_code == 422
    girth = await client.post(  # shoulder girth entered instead of width
        "/api/analyses", json={"product": product, "buyer": {**BUYER, "shoulders": 80}}
    )
    assert girth.status_code == 422
    bad_sleeve = await client.post(
        "/api/analyses", json={"product": product, "buyer": {**BUYER, "sleeve_length": 5}}
    )
    assert bad_sleeve.status_code == 422
    r = await client.post(
        "/api/analyses",
        json={"product": product, "buyer": {**BUYER, "shoulders": 42, "sleeve_length": 61}},
    )
    assert r.status_code == 201, r.text
    data = (await client.get(f"/api/analyses/{r.json()['id']}")).json()
    assert data["buyer"]["shoulders"] == 42
    assert data["buyer"]["sleeve_length"] == 61


async def test_garment_type_saved_and_validated(client) -> None:
    product = {"source_url": "https://kaspi.kz/shop/p/x-12345678/"}
    bad = await client.post(
        "/api/analyses", json={"product": {**product, "garment_type": "hat"}, "buyer": BUYER}
    )
    assert bad.status_code == 422
    r = await client.post(
        "/api/analyses",
        json={"product": {**product, "garment_type": "bottom"}, "buyer": {**BUYER, "waist": 70}},
    )
    assert r.status_code == 201, r.text
    data = (await client.get(f"/api/analyses/{r.json()['id']}")).json()
    assert data["product"]["garment_type"] == "bottom"


async def test_body_type_saved_and_validated(client) -> None:
    product = {"source_url": "https://kaspi.kz/shop/p/x-12345678/"}
    bad = await client.post(
        "/api/analyses", json={"product": product, "buyer": {**BUYER, "body_type": "banana"}}
    )
    assert bad.status_code == 422
    bad_gender = await client.post(
        "/api/analyses", json={"product": product, "buyer": {**BUYER, "gender": "x"}}
    )
    assert bad_gender.status_code == 422
    r = await client.post(
        "/api/analyses",
        json={"product": product, "buyer": {**BUYER, "gender": "male", "body_type": "trapezoid"}},
    )
    assert r.status_code == 201, r.text
    data = (await client.get(f"/api/analyses/{r.json()['id']}")).json()
    assert data["buyer"]["gender"] == "male"
    assert data["buyer"]["body_type"] == "trapezoid"


async def test_fit_extras_saved_and_validated(client) -> None:
    product = {"source_url": "https://kaspi.kz/shop/p/x-12345678/"}
    for bad in ({"inseam": 20}, {"thigh": 120}, {"neck": 80}, {"reference_item": "x" * 301}):
        r = await client.post("/api/analyses", json={"product": product, "buyer": {**BUYER, **bad}})
        assert r.status_code == 422, bad
    extras = {"inseam": 80, "thigh": 55, "neck": 39, "reference_item": "  Levi's 501, W30 L32  "}
    r = await client.post("/api/analyses", json={"product": product, "buyer": {**BUYER, **extras}})
    assert r.status_code == 201, r.text
    buyer = (await client.get(f"/api/analyses/{r.json()['id']}")).json()["buyer"]
    assert (buyer["inseam"], buyer["thigh"], buyer["neck"]) == (80, 55, 39)
    assert buyer["reference_item"] == "Levi's 501, W30 L32"


async def test_shoes_saved_and_validated(client) -> None:
    product = {"source_url": "https://kaspi.kz/shop/p/x-12345678/", "garment_type": "shoes"}
    for bad in ({"foot_length": 5}, {"foot_length": 40}, {"foot_width": 20}):
        r = await client.post("/api/analyses", json={"product": product, "buyer": {**BUYER, **bad}})
        assert r.status_code == 422, bad
    feet = {"foot_length": 24.56, "foot_width": 9.5}
    r = await client.post("/api/analyses", json={"product": product, "buyer": {**BUYER, **feet}})
    assert r.status_code == 201, r.text
    data = (await client.get(f"/api/analyses/{r.json()['id']}")).json()
    assert data["product"]["garment_type"] == "shoes"
    assert (data["buyer"]["foot_length"], data["buyer"]["foot_width"]) == (24.6, 9.5)


async def test_link_without_screen_is_enough(client) -> None:
    r = await client.post(
        "/api/analyses",
        json={"product": {"source_url": "https://kaspi.kz/shop/p/x-1/"}, "buyer": BUYER},
    )
    assert r.status_code == 201


async def test_photo_requires_consent(client) -> None:
    photo_id = await upload(client, "buyer_photo")
    r = await client.post(
        "/api/analyses",
        json={"product": {"size_text": "M 92"}, "buyer": {**BUYER, "photo_ids": [photo_id]}},
    )
    assert r.status_code == 422
    assert "согласие" in r.text


async def test_wrong_upload_kind_rejected(client) -> None:
    photo_id = await upload(client, "buyer_photo")
    r = await client.post(
        "/api/analyses", json={"product": {"screen_ids": [photo_id]}, "buyer": BUYER}
    )
    assert r.status_code == 422


async def test_full_flow_with_worker_and_cache(client, maker, queue, claude, storage, redis):
    screen_id = await upload(client)
    body = {
        "product": {"source_url": "https://www.wildberries.ru/catalog/1/detail.aspx",
                    "screen_ids": [screen_id],
                    "characteristics": {"composition": "хлопок 95%"}},
        "buyer": BUYER,
    }
    r = await client.post("/api/analyses", json=body)
    assert r.status_code == 201, r.text
    analysis_id = r.json()["id"]
    assert r.json()["status"] == "queued"
    assert queue.jobs == [("analyze", (analysis_id,))]

    await run_analysis(maker, uuid.UUID(analysis_id), storage=storage, claude=claude, redis=redis)
    content = claude.calls[0]["content"]
    assert content[1]["type"] == "image"
    assert "Состав: хлопок 95%" in content[-1]["text"]

    r = await client.get(f"/api/analyses/{analysis_id}")
    data = r.json()
    assert data["status"] == "done"
    assert data["result"]["recommended_size"] == "M"
    assert data["product"]["marketplace"] == "Wildberries"

    # same input → served from cache, no new job
    r2 = await client.post("/api/analyses", json=body)
    assert r2.json()["status"] == "done"
    assert len(queue.jobs) == 1

    fb = await client.post(f"/api/analyses/{analysis_id}/feedback", json={"value": "up"})
    assert fb.status_code == 204


async def test_invalid_answer_retried_then_failed(client, maker, storage, redis) -> None:
    r = await client.post("/api/analyses", json={"product": {"size_text": "S 86"}, "buyer": BUYER})
    analysis_id = uuid.UUID(r.json()["id"])
    bad = FakeClaude([{"verdict": "nope"}, None])
    await run_analysis(maker, analysis_id, storage=storage, claude=bad, redis=redis)
    assert len(bad.calls) == 2
    data = (await client.get(f"/api/analyses/{analysis_id}")).json()
    assert data["status"] == "failed"
    assert data["error"]  # human-readable message, no internals
    assert "nope" not in data["error"]


async def test_retry_succeeds_second_time(client, maker, storage, redis) -> None:
    r = await client.post("/api/analyses", json={"product": {"size_text": "S 86"}, "buyer": BUYER})
    analysis_id = uuid.UUID(r.json()["id"])
    flaky = FakeClaude([{"verdict": "nope"}, VALID_RESULT])
    await run_analysis(maker, analysis_id, storage=storage, claude=flaky, redis=redis)
    async with maker() as s:
        a = await s.get(Analysis, analysis_id)
        assert a.status == "done" and a.tokens_in == 2000


async def test_rate_limit(client) -> None:
    await login(client)
    settings = (await client.get("/api/admin/settings")).json()
    payload = {k: settings[k] for k in (
        "model", "temperature", "max_tokens", "required_fields", "max_photos", "max_screens",
        "photo_retention_days", "cache_ttl_seconds")}
    r = await client.put("/api/admin/settings", json={**payload, "rate_limit_per_hour": 2})
    assert r.status_code == 200
    body = {"product": {"size_text": "S 86"}, "buyer": BUYER}
    codes = [
        (await client.post("/api/analyses", json={**body, "buyer": {**BUYER, "weight_kg": w}}))
        .status_code for w in (60, 61, 62)
    ]
    assert codes == [201, 201, 429]


async def test_admin_requires_login(client) -> None:
    assert (await client.get("/api/admin/prompts")).status_code == 401
    bad = await client.post("/api/admin/login", json={"email": "admin@fitme.test",
                                                      "password": "wrong"})
    assert bad.status_code == 401


async def test_prompt_versioning_and_activation(client) -> None:
    await login(client)
    versions = (await client.get("/api/admin/prompts")).json()
    assert [v["version"] for v in versions] == [1]
    v1 = versions[0]
    r = await client.post("/api/admin/prompts", json={
        "system_prompt": v1["system_prompt"] + "\nНовое правило.",
        "user_template": v1["user_template"],
        "comment": "test",
    })
    assert r.status_code == 201
    v2 = r.json()
    assert v2["version"] == 2 and v2["is_active"] is False

    bad = await client.post("/api/admin/prompts", json={
        "system_prompt": "x", "user_template": "{{ broken "})
    assert bad.status_code == 422

    act = await client.patch(f"/api/admin/prompts/{v2['id']}", json={"is_active": True})
    assert act.json()["is_active"] is True
    versions = (await client.get("/api/admin/prompts")).json()
    assert [v["is_active"] for v in versions] == [True, False]


async def test_prompt_test_run_on_history(client, claude) -> None:
    r = await client.post("/api/analyses", json={"product": {"size_text": "S 86"}, "buyer": BUYER})
    analysis_id = r.json()["id"]
    await login(client)
    r = await client.post("/api/admin/prompts/test", json={
        "system_prompt": "test", "user_template": "Рост {{ buyer.height_cm }}",
        "analysis_id": analysis_id,
    })
    assert r.status_code == 200, r.text
    assert r.json()["result"]["recommended_size"] == "M"
    assert claude.calls[-1]["content"][-1]["text"] == "Рост 168"


async def test_history_list_and_detail(client, maker, storage, redis, claude) -> None:
    r = await client.post("/api/analyses", json={"product": {"size_text": "S 86"}, "buyer": BUYER})
    analysis_id = r.json()["id"]
    await run_analysis(maker, uuid.UUID(analysis_id), storage=storage, claude=claude, redis=redis)
    await login(client)
    data = (await client.get("/api/admin/analyses")).json()
    assert data["total"] == 1
    assert data["items"][0]["verdict"] == "fits_with_caveats"
    assert data["summary"]["tokens_in"] == 1000
    filtered = (await client.get("/api/admin/analyses", params={"verdict": "fits"})).json()
    assert filtered["total"] == 0
    detail = (await client.get(f"/api/admin/analyses/{analysis_id}")).json()
    assert detail["buyer"]["photos_count"] == 0
    assert detail["prompt_version"] == 1


async def test_cleanup_removes_expired_photos(client, maker, storage) -> None:
    photo_id = await upload(client, "buyer_photo")
    async with maker() as s:
        u = await s.get(Upload, uuid.UUID(photo_id))
        u.expires_at = utcnow() - timedelta(minutes=1)
        path = u.path
        await s.commit()
    assert path in storage.files
    removed = await cleanup_expired_uploads({"sessionmaker": maker, "storage": storage})
    assert removed == 1
    assert path not in storage.files
    async with maker() as s:
        u = await s.scalar(select(Upload).where(Upload.id == uuid.UUID(photo_id)))
        assert u.deleted_at is not None
