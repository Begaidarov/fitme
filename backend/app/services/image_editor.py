"""Image editing for the virtual try-on (Google Gemini image models over REST)."""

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
