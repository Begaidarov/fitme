"""Image editing for the virtual try-on: OpenAI GPT image or Google Gemini, over REST."""

import base64
from typing import Any, Protocol

import httpx

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class EditUnavailableError(RuntimeError):
    """Overload, timeout, network — worth one retry."""


class EditRequestError(RuntimeError):
    """Bad key, unknown model, request too large — no retry."""


class EditRefusedError(RuntimeError):
    """The model answered without an image (safety block or refusal)."""


class ImageEditor(Protocol):
    async def edit(self, *, prompt: str, images: list[tuple[str, bytes, str]]) -> bytes:
        """images: (label, bytes, mime). Returns the edited image bytes."""
        ...


def build_request(prompt: str, images: list[tuple[str, bytes, str]]) -> dict[str, Any]:
    parts: list[dict[str, Any]] = []
    for label, data, mime in images:
        parts.append({"text": label})
        parts.append({"inline_data": {"mime_type": mime, "data": base64.b64encode(data).decode()}})
    parts.append({"text": prompt})
    return {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"responseModalities": ["IMAGE"]},
    }


def extract_image(payload: dict[str, Any]) -> bytes:
    """First image in a generateContent response; EditRefusedError if there is none."""
    for candidate in payload.get("candidates") or []:
        for part in (candidate.get("content") or {}).get("parts") or []:
            blob = part.get("inlineData") or part.get("inline_data")
            if blob and blob.get("data"):
                return base64.b64decode(blob["data"])
    reason = (payload.get("promptFeedback") or {}).get("blockReason")
    if not reason:
        candidates = payload.get("candidates") or [{}]
        reason = candidates[0].get("finishReason")
    raise EditRefusedError(str(reason or "no image in the answer"))


OPENAI_URL = "https://api.openai.com/v1/images/edits"


def openai_form(
    prompt: str, images: list[tuple[str, bytes, str]], model: str, quality: str
) -> tuple[dict[str, str], list[tuple[str, tuple[str, bytes, str]]]]:
    """Multipart fields for /v1/images/edits. Labels go into the prompt (files have no captions)."""
    order = "\n".join(f"Input image {n}: {label}" for n, (label, _, _) in enumerate(images, 1))
    data = {
        "model": model,
        "prompt": f"{order}\n\n{prompt}",
        "quality": quality,
        "size": "1024x1536",  # portrait: a person in full height
        "output_format": "jpeg",
        "n": "1",
    }
    files = [
        ("image[]", (f"input-{n}.{mime.split('/')[-1]}", raw, mime))
        for n, (_, raw, mime) in enumerate(images, 1)
    ]
    return data, files


def openai_error(status: int, payload: Any) -> RuntimeError:
    err = payload.get("error", {}) if isinstance(payload, dict) else {}
    code = str(err.get("code") or err.get("type") or "")
    message = str(err.get("message") or "")[:300]
    if code == "moderation_blocked" or "safety" in code:
        return EditRefusedError(code)
    if status == 429 and code != "insufficient_quota":
        return EditUnavailableError("status 429")
    if status >= 500:
        return EditUnavailableError(f"status {status}")
    return EditRequestError(f"status {status} {code}: {message}")


class OpenAIImageEditor:
    def __init__(self, api_key: str, model: str, quality: str, timeout: float = 120.0) -> None:
        self._key = api_key
        self._model = model
        self._quality = quality
        self._timeout = timeout

    async def edit(self, *, prompt: str, images: list[tuple[str, bytes, str]]) -> bytes:
        data, files = openai_form(prompt, images, self._model, self._quality)
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                r = await client.post(
                    OPENAI_URL,
                    data=data,
                    files=files,
                    headers={"Authorization": f"Bearer {self._key}"},
                )
        except httpx.HTTPError as exc:
            raise EditUnavailableError(type(exc).__name__) from exc
        try:
            payload = r.json()
        except ValueError:
            payload = None
        if r.status_code != 200:
            raise openai_error(r.status_code, payload)
        items = (payload or {}).get("data") or []
        if not items or not items[0].get("b64_json"):
            raise EditRefusedError("no image in the answer")
        return base64.b64decode(items[0]["b64_json"])


def make_image_editor(settings: Any) -> ImageEditor | None:
    """The try-on backend chosen by which key is set (OpenAI first)."""
    if settings.try_on_provider == "openai":
        return OpenAIImageEditor(
            settings.openai_api_key.get_secret_value(),
            settings.openai_image_model,
            settings.openai_image_quality,
            settings.gemini_timeout_seconds,
        )
    if settings.try_on_provider == "gemini":
        return GeminiImageEditor(
            settings.gemini_api_key.get_secret_value(),
            settings.gemini_image_model,
            settings.gemini_timeout_seconds,
        )
    return None


class GeminiImageEditor:
    def __init__(self, api_key: str, model: str, timeout: float = 120.0) -> None:
        self._key = api_key
        self._model = model
        self._timeout = timeout

    async def edit(self, *, prompt: str, images: list[tuple[str, bytes, str]]) -> bytes:
        url = GEMINI_URL.format(model=self._model)
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                r = await client.post(
                    url,
                    json=build_request(prompt, images),
                    headers={"x-goog-api-key": self._key},
                )
        except httpx.HTTPError as exc:
            raise EditUnavailableError(type(exc).__name__) from exc
        if r.status_code in (429, 500, 502, 503, 504):
            raise EditUnavailableError(f"status {r.status_code}")
        if r.status_code != 200:
            try:
                message = str(r.json().get("error", {}).get("message", ""))[:300]
            except ValueError:
                message = ""
            raise EditRequestError(f"status {r.status_code}: {message}")
        try:
            payload = r.json()
        except ValueError as exc:
            raise EditUnavailableError("invalid JSON") from exc
        return extract_image(payload)
