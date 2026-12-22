import base64
import uuid
from typing import Any

import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app.models import Analysis, TryOn, Upload, utcnow
from app.schemas.fit_result import FitResult
from app.schemas.product_import import Image, ImportedProduct, Source
from app.services import product_page
from app.services.fit_analyzer import run_analysis
from app.services.image_editor import (
    EditRefusedError,
    EditRequestError,
    EditUnavailableError,
    GeminiImageEditor,
    OpenAIImageEditor,
    build_request,
    extract_image,
    make_image_editor,
    openai_error,
    openai_form,
)
from app.services.product_import import bridge
from app.services.try_on import build_prompt, find_option, run_try_on, size_options
from tests.conftest import VALID_RESULT, FakeClaude, png_bytes
from tests.test_api import BUYER, upload

LOOKS = [
    {"size": "M", "summary": "Сядет по фигуре, брюки чуть коротковаты.",
     "look": "Trouser hem ends 4 cm above the ankle bone, ankles exposed."},
    {"size": "S", "summary": "Будет мала в бёдрах.",
     "look": "Fabric pulls across the hips with horizontal strain wrinkles."},
]
RESULT_WITH_LOOKS: dict[str, Any] = {**VALID_RESULT, "size_looks": LOOKS}


class FakeEditor:
    def __init__(self, outcomes: list[Any] | None = None) -> None:
        self.outcomes = list(outcomes or [png_bytes((300, 400), "blue")])
        self.calls: list[dict[str, Any]] = []

    async def edit(self, *, prompt: str, images: list[tuple[str, bytes, str]]) -> bytes:
        self.calls.append({"prompt": prompt, "images": images})
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture
def enabled(settings) -> None:
    settings.gemini_api_key = SecretStr("test-key")


async def done_analysis(client, maker, storage, redis, result=RESULT_WITH_LOOKS) -> str:
    screen_id = await upload(client)
    r = await client.post(
        "/api/analyses",
        json={"product": {"screen_ids": [screen_id], "garment_type": "bottom"},
              "buyer": {**BUYER, "inseam": 78}},
    )
    analysis_id = r.json()["id"]
    await run_analysis(
        maker, uuid.UUID(analysis_id), storage=storage, claude=FakeClaude([result]), redis=redis
    )
    return analysis_id


# ---------- units ----------


def test_size_looks_are_trimmed_not_rejected() -> None:
    long = {"size": "M", "summary": "ок", "look": "x" * 5000}
    r = FitResult.model_validate({**VALID_RESULT, "size_looks": [long] * 6})
    assert len(r.size_looks) == 4 and len(r.size_looks[0].look) == 1500


def test_size_options_fall_back_to_zones() -> None:
    old = FitResult.model_validate(VALID_RESULT)  # an analysis made before size_looks
    [option] = size_options(old)
    assert option.size == "M"
    assert "chest: fits well (запас 4 см)" in option.look
    assert "hips: tight" in option.look
    new = FitResult.model_validate(RESULT_WITH_LOOKS)
    assert [o.size for o in size_options(new)] == ["M", "S"]
    assert find_option(new, " s ") is not None and find_option(new, "XL") is None


def test_gemini_request_and_response() -> None:
    body = build_request("do it", [("Person:", b"abc", "image/jpeg")])
    parts = body["contents"][0]["parts"]
    assert parts[0] == {"text": "Person:"}
    assert parts[1]["inline_data"] == {"mime_type": "image/jpeg", "data": "YWJj"}
    assert parts[-1] == {"text": "do it"}
    assert body["generationConfig"]["responseModalities"] == ["IMAGE"]

    data = base64.b64encode(b"img").decode()
    answer = {"candidates": [{"content": {"parts": [{"text": "hi"},
                                                    {"inlineData": {"data": data}}]}}]}
    assert extract_image(answer) == b"img"
    with pytest.raises(EditRefusedError, match="SAFETY"):
        extract_image({"promptFeedback": {"blockReason": "SAFETY"}})
    with pytest.raises(EditRefusedError, match="IMAGE_SAFETY"):
        extract_image({"candidates": [{"finishReason": "IMAGE_SAFETY", "content": {}}]})


def test_openai_request_and_errors() -> None:
    data, files = openai_form(
        "dress her", [("Photo of the person:", b"p", "image/jpeg"),
                      ("Store photo of the item:", b"g", "image/png")], "gpt-image-2", "medium")
    assert data["model"] == "gpt-image-2" and data["quality"] == "medium"
    assert data["size"] == "1024x1536" and data["output_format"] == "jpeg"
    assert data["prompt"].startswith("Input image 1: Photo of the person:\n"
                                     "Input image 2: Store photo of the item:")
    assert data["prompt"].endswith("dress her")
    assert [(name, f[1], f[2]) for name, f in files] == [
        ("image[]", b"p", "image/jpeg"), ("image[]", b"g", "image/png")]

    blocked = {"error": {"type": "image_generation_user_error", "code": "moderation_blocked"}}
    assert isinstance(openai_error(400, blocked), EditRefusedError)
    assert isinstance(openai_error(429, {"error": {"code": "rate_limit_exceeded"}}),
                      EditUnavailableError)
    assert isinstance(openai_error(429, {"error": {"code": "insufficient_quota"}}),
                      EditRequestError)
    assert isinstance(openai_error(503, None), EditUnavailableError)
    assert isinstance(openai_error(401, {"error": {"message": "bad key"}}), EditRequestError)


def test_provider_choice(settings) -> None:
    assert settings.try_on_provider is None and make_image_editor(settings) is None
    settings.gemini_api_key = SecretStr("g")
    assert isinstance(make_image_editor(settings), GeminiImageEditor)
    settings.openai_api_key = SecretStr("o")  # OpenAI wins when both are set
    assert isinstance(make_image_editor(settings), OpenAIImageEditor)
    assert settings.try_on_model == "gpt-image-2"


# ---------- API + worker ----------


async def test_openai_config(client, settings) -> None:
    settings.openai_api_key = SecretStr("o")
    cfg = (await client.get("/api/config")).json()
    assert cfg["try_on_enabled"] is True and cfg["try_on_provider"] == "openai"


async def test_disabled_without_key(client, maker, storage, redis) -> None:
    assert (await client.get("/api/config")).json()["try_on_enabled"] is False
    analysis_id = await done_analysis(client, maker, storage, redis)
    photo_id = await upload(client, "buyer_photo")
    r = await client.post(f"/api/analyses/{analysis_id}/try-ons",
                          json={"size": "M", "photo_id": photo_id, "consent": True})
    assert r.status_code == 503


async def test_validation(client, maker, storage, redis, enabled) -> None:
    assert (await client.get("/api/config")).json()["try_on_enabled"] is True
    pending = (await client.post(
        "/api/analyses", json={"product": {"size_text": "S 86"}, "buyer": BUYER})).json()["id"]
    analysis_id = await done_analysis(client, maker, storage, redis)
    photo_id = await upload(client, "buyer_photo")
    screen_id = await upload(client)
    url = f"/api/analyses/{analysis_id}/try-ons"
    ok = {"size": "M", "photo_id": photo_id, "consent": True}

    r = await client.post(f"/api/analyses/{pending}/try-ons", json=ok)
    assert r.status_code == 409
    r = await client.post(url, json={**ok, "consent": False})
    assert r.status_code == 422 and "согласие" in r.text
    r = await client.post(url, json={**ok, "size": "XXL"})
    assert r.status_code == 422
    r = await client.post(url, json={**ok, "photo_id": screen_id})
    assert r.status_code == 422


async def test_full_flow(client, maker, storage, redis, queue, enabled) -> None:
    analysis_id = await done_analysis(client, maker, storage, redis)
    sizes = (await client.get(f"/api/analyses/{analysis_id}")).json()["try_on_sizes"]
    assert sizes == [{"size": "M", "summary": LOOKS[0]["summary"]},
                     {"size": "S", "summary": LOOKS[1]["summary"]}]

    photo_id = await upload(client, "buyer_photo")
    r = await client.post(f"/api/analyses/{analysis_id}/try-ons",
                          json={"size": "S", "photo_id": photo_id, "consent": True})
    assert r.status_code == 201, r.text
    try_on_id = r.json()["id"]
    assert queue.jobs[-1] == ("try_on", (try_on_id,))

    editor = FakeEditor([EditUnavailableError("503"), png_bytes((300, 400), "blue")])
    await run_try_on(maker, uuid.UUID(try_on_id), storage=storage, editor=editor)
    assert len(editor.calls) == 2  # one retry after overload
    call = editor.calls[-1]
    assert call["images"][0][0] == "Photo of the person:"
    assert call["images"][1][0] == "Store screenshot 1:"  # no product page → buyer's screen
    assert LOOKS[1]["look"] in call["prompt"]
    assert "in size S" in call["prompt"] and "inside leg 78 cm" in call["prompt"]

    data = (await client.get(f"/api/try-ons/{try_on_id}")).json()
    assert data["status"] == "done", data
    assert data["fit_summary"] == LOOKS[1]["summary"]
    img = await client.get(data["image_url"])
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
    assert "private" in img.headers["cache-control"]
    async with maker() as s:
        saved = await s.scalar(select(Upload).where(Upload.kind == "try_on_result"))
        assert saved is not None and saved.expires_at is not None


async def test_photo_from_the_form(client, maker, storage, redis, queue, enabled) -> None:
    photo_id = await upload(client, "buyer_photo")
    r = await client.post("/api/analyses", json={
        "product": {"size_text": "M 92"},
        "buyer": {**BUYER, "photo_ids": [photo_id], "consent": True},
    })
    analysis_id = r.json()["id"]
    await run_analysis(maker, uuid.UUID(analysis_id), storage=storage,
                       claude=FakeClaude([RESULT_WITH_LOOKS]), redis=redis)
    url = f"/api/analyses/{analysis_id}/try-ons"

    first = await client.post(url, json={"size": "M"})  # no photo_id: the form photo
    assert first.status_code == 201, first.text
    again = await client.post(url, json={"size": "M"})  # page reopened: no second charge
    assert again.json()["id"] == first.json()["id"]
    assert [j for j in queue.jobs if j[0] == "try_on"] == [("try_on", (first.json()["id"],))]
    async with maker() as s:
        t = await s.get(TryOn, uuid.UUID(first.json()["id"]))
        assert str(t.photo_id) == photo_id

    data = (await client.get(f"/api/analyses/{analysis_id}")).json()
    assert data["buyer"]["photos_count"] == 1
    assert [(t["size"], t["status"]) for t in data["try_ons"]] == [("M", "queued")]

    other = await done_analysis(client, maker, storage, redis)  # made without a photo
    r = await client.post(f"/api/analyses/{other}/try-ons", json={"size": "M"})
    assert r.status_code == 422 and "Загрузите фото" in r.text


async def test_product_page_photos_preferred(client, maker, storage, redis, enabled,
                                             monkeypatch) -> None:
    analysis_id = await done_analysis(client, maker, storage, redis)
    card = ImportedProduct(
        status="ok", message="", source=Source(url="https://x", marketplace="wildberries"),
        images=[Image(url="https://x/chart.webp", kind="size_chart"),
                Image(url="https://x/1.webp"), Image(url="https://x/2.webp"),
                Image(url="https://x/3.webp")],
    )
    asked: list[list[str]] = []

    async def fake_fetch(*_a: Any, **_k: Any) -> ImportedProduct:
        return card

    async def fake_download(p: product_page.ProductPage, *_a: Any) -> list[bytes]:
        asked.append(p.photo_urls)
        return [png_bytes() for _ in p.photo_urls]

    monkeypatch.setattr(bridge, "fetch_product", fake_fetch)
    monkeypatch.setattr(product_page, "download_photos", fake_download)
    photo_id = await upload(client, "buyer_photo")
    r = await client.post(f"/api/analyses/{analysis_id}/try-ons",
                          json={"size": "M", "photo_id": photo_id, "consent": True})
    editor = FakeEditor()
    await run_try_on(maker, uuid.UUID(r.json()["id"]), storage=storage, editor=editor)
    assert asked == [["https://x/1.webp", "https://x/2.webp"]]  # not the size chart
    assert [label for label, *_ in editor.calls[0]["images"]][1:] == [
        "Store photo of the item:", "Store photo of the item:"]


async def test_refused_and_expired_photo(client, maker, storage, redis, enabled) -> None:
    analysis_id = await done_analysis(client, maker, storage, redis)
    url = f"/api/analyses/{analysis_id}/try-ons"

    photo_id = await upload(client, "buyer_photo")
    r = await client.post(url, json={"size": "M", "photo_id": photo_id, "consent": True})
    refusing = FakeEditor([EditRefusedError("SAFETY")])
    await run_try_on(maker, uuid.UUID(r.json()["id"]), storage=storage, editor=refusing)
    data = (await client.get(f"/api/try-ons/{r.json()['id']}")).json()
    assert data["status"] == "failed" and "другое" in data["error"]
    assert "SAFETY" not in data["error"] and data["image_url"] is None

    photo_id = await upload(client, "buyer_photo")
    r = await client.post(url, json={"size": "M", "photo_id": photo_id, "consent": True})
    async with maker() as s:
        u = await s.get(Upload, uuid.UUID(photo_id))
        u.deleted_at = utcnow()
        await s.commit()
    editor = FakeEditor()
    await run_try_on(maker, uuid.UUID(r.json()["id"]), storage=storage, editor=editor)
    data = (await client.get(f"/api/try-ons/{r.json()['id']}")).json()
    assert data["status"] == "failed" and "удалено" in data["error"]
    assert editor.calls == []


async def test_prompt_for_shoes_replaces_only_footwear(client, maker, storage, redis) -> None:
    analysis_id = await done_analysis(client, maker, storage, redis)
    async with maker() as s:
        a = await s.get(Analysis, uuid.UUID(analysis_id))
        a.product.garment_type = "shoes"
        option = find_option(FitResult.model_validate(a.result_json), "M")
        prompt = build_prompt(a, option)
    assert "Replace only the footwear." in prompt and "a pair of shoes" in prompt


async def test_same_photo_and_size_reuses_the_picture(
    client, maker, storage, redis, queue, enabled
) -> None:
    analysis_id = await done_analysis(client, maker, storage, redis)
    url = f"/api/analyses/{analysis_id}/try-ons"
    first = await client.post(
        url, json={"size": "M", "photo_id": await upload(client, "buyer_photo"), "consent": True}
    )
    # The same picture uploaded again (new id, same bytes): no second job, no second charge.
    again = await client.post(
        url, json={"size": "M", "photo_id": await upload(client, "buyer_photo"), "consent": True}
    )
    assert again.status_code == 201 and again.json()["id"] == first.json()["id"]
    other_size = await client.post(
        url, json={"size": "S", "photo_id": await upload(client, "buyer_photo"), "consent": True}
    )
    assert other_size.json()["id"] != first.json()["id"]
    assert len([j for j in queue.jobs if j[0] == "try_on"]) == 2

    # Done: the browser keeps the picture until it is deleted, not just an hour.
    await run_try_on(maker, uuid.UUID(first.json()["id"]), storage=storage, editor=FakeEditor())
    data = (await client.get(f"/api/try-ons/{first.json()['id']}")).json()
    img = await client.get(data["image_url"])
    cache = img.headers["cache-control"]
    assert "private" in cache and "immutable" in cache
    assert int(cache.split("max-age=")[1].split(",")[0]) > 3600
