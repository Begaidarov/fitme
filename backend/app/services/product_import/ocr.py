"""Optional OCR of size-chart photos with PaddleOCR (Apache-2.0).

Not a dependency of the backend: `pip install paddlepaddle paddleocr` and
IMPORT_OCR_ENABLED=true turn it on. Models load lazily, once per language:
Chinese shops → "ch" (Chinese + English), Russian / Kazakh shops → "ru" (Cyrillic +
Latin), the rest → "en". Text boxes are returned as they are recognised; turning
them into a table is measurements.rows_from_boxes.
"""

import gc
import io
import logging
import threading
from typing import Any

log = logging.getLogger(__name__)

Box = tuple[str, float, float, float, float]
MIN_SCORE = 0.5
MAX_SIDE = 1280  # px: the photo as it is read (text crops come from it)
DET_SIDE = 960  # px: the text detector input at most; the main memory cost of inference
CPU_THREADS = 2
REC_MODELS = {
    "ch": "PP-OCRv5_mobile_rec",  # Chinese + English
    "ru": "eslav_PP-OCRv5_mobile_rec",  # Cyrillic + Latin
    "en": "en_PP-OCRv5_mobile_rec",
}
CN_HOSTS = ("1688.", "taobao.", "tmall.", "alibaba.", "aliexpress.", "yangkeduo.", "pinduoduo.",
            "jd.com", "shein.")
RU_HOSTS = ("wildberries", "kaspi", "ozon.", "lamoda.", ".ru", ".kz", ".by")


def language_for(host: str) -> str:
    host = host.lower()
    if any(h in host for h in CN_HOSTS):
        return "ch"
    if any(h in host for h in RU_HOSTS):
        return "ru"
    return "en"


def available() -> bool:
    try:
        import paddleocr  # noqa: F401
    except ImportError:
        return False
    return True


class PaddleTableOcr:
    """recognize(image bytes, shop host) → text boxes (text, x0, y0, x1, y1)."""

    def __init__(self) -> None:
        self._engines: dict[str, Any] = {}
        self._lock = threading.Lock()  # PaddleOCR predictors are not thread-safe

    def _engine(self, lang: str) -> Any:
        if lang not in self._engines:
            from paddleocr import PaddleOCR

            # One language in memory at a time: the import worker has ~1 GB.
            self._engines.clear()
            gc.collect()

            self._engines[lang] = PaddleOCR(
                # Light mobile models: size charts are clean printed tables, and RAM is shared
                # with the API and the worker. With model names given, `lang` is ignored by
                # PaddleOCR, so the recogniser is picked per language here.
                text_detection_model_name="PP-OCRv5_mobile_det",
                text_recognition_model_name=REC_MODELS[lang],
                # "max": shrink big photos only. The default "min" scales small photos *up*
                # (a 900x1200 chart became ~1280x1700) and ran a 1 GB worker out of memory.
                text_det_limit_type="max",
                text_det_limit_side_len=DET_SIDE,
                text_recognition_batch_size=1,
                cpu_threads=CPU_THREADS,
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
                use_textline_orientation=False,
                # paddlepaddle 3.3 on CPU fails in oneDNN ("ConvertPirAttribute2RuntimeAttribute
                # not support"); the plain CPU kernels work.
                enable_mkldnn=False,
            )
        return self._engines[lang]

    def recognize(self, image: bytes, host: str = "") -> list[Box]:
        import numpy as np
        from PIL import Image

        with Image.open(io.BytesIO(image)) as im:
            rgb = im.convert("RGB")
            if max(rgb.size) > MAX_SIDE:
                rgb.thumbnail((MAX_SIDE, MAX_SIDE))
            array = np.asarray(rgb)[:, :, ::-1].copy()  # PaddleOCR expects BGR
        with self._lock:
            results = self._engine(language_for(host)).predict(array)
        return boxes_from_result(results)


def boxes_from_result(results: Any) -> list[Box]:
    out: list[Box] = []
    for res in results or []:
        data = res.get("res", res) if isinstance(res, dict) else getattr(res, "json", {}).get(
            "res", {})
        texts = list(data.get("rec_texts") or [])
        boxes = data.get("rec_boxes")
        scores = list(data.get("rec_scores") or [1.0] * len(texts))
        if boxes is None:
            continue
        for text, box, score in zip(texts, list(boxes), scores, strict=False):
            if score < MIN_SCORE or len(box) < 4:
                continue
            x0, y0, x1, y1 = (float(v) for v in list(box)[:4])
            out.append((str(text), x0, y0, x1, y1))
    return out


def make_ocr_engine(enabled: bool) -> PaddleTableOcr | None:
    if not enabled:
        return None
    if not available():
        log.warning("IMPORT_OCR_ENABLED is set but paddleocr is not installed")
        return None
    return PaddleTableOcr()
