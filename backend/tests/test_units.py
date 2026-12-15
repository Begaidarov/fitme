import io

import pytest
from PIL import Image

from app.core.security import create_token, decode_token, hash_password, verify_password
from app.schemas.fit_result import FitResult, render_result_text
from app.services.images import ImageError, process_image
from app.services.prompts import (
    PromptTemplateError,
    load_seed,
    render_user_template,
    validate_template,
)
from tests.conftest import VALID_RESULT, png_bytes


def test_process_image_converts_and_resizes() -> None:
    img = process_image(png_bytes((4000, 2000)), max_side=1568)
    assert img.mime == "image/jpeg"
    assert max(img.width, img.height) == 1568
    assert Image.open(io.BytesIO(img.data)).format == "JPEG"


def test_process_image_strips_exif() -> None:
    buf = io.BytesIO()
    exif = Image.Exif()
    exif[0x010F] = "SecretCamera"  # Make
    Image.new("RGB", (50, 50)).save(buf, format="JPEG", exif=exif)
    out = process_image(buf.getvalue())
    assert not Image.open(io.BytesIO(out.data)).getexif()


def test_process_image_rejects_garbage() -> None:
    with pytest.raises(ImageError):
        process_image(b"not an image at all")


def test_seed_prompt_renders() -> None:
    system_prompt, user_template = load_seed()
    assert "submit_fit_result" in system_prompt
    assert "Рост и вес учитывай всегда" in system_prompt
    assert "«У товара нет: …»" in system_prompt
    assert "insufficient_data ставь, только когда сравнивать не с чем" in system_prompt
    text = render_user_template(
        user_template,
        {"source_url": None, "size_text": "M 92", "characteristics": None, "details": None,
         "screens_count": 1, "garment_type": "низ (брюки, джинсы, юбка, шорты и т. п.)"},
        {"height_cm": 168, "weight_kg": 60, "chest": 88, "waist": None, "hips": 96,
         "shoulders": 41, "sleeve_length": 60, "gender": "женский", "body_type": "груша",
         "inseam": 78, "thigh": None, "neck": None, "reference_item": "Levi's 501, W28 L32",
         "foot_length": 24.5, "foot_width": None,
         "usual_size": None,
         "fit_preference": "по фигуре",
         "description": None, "photos_count": 0},
    )
    assert "Рост: 168 см" in text
    assert "талия —" in text
    assert "ширина плеч 41" in text
    assert "длина рукава 60" in text
    assert "Тип вещи: низ (брюки" in text
    assert "Тип фигуры (со слов покупателя): груша" in text
    assert "Пол: женский" in text
    assert "длина ног по внутреннему шву 78, обхват бедра (одной ноги) —" in text
    assert "Вещь, которая хорошо сидит: Levi's 501, W28 L32" in text
    assert "7. Если покупатель описал вещь" in system_prompt
    assert "Учитывай тип вещи" in system_prompt
    assert "Стопа: длина 24.5 см, ширина — см" in text
    assert "8. Обувь подбирай по длине стопы" in system_prompt
    assert "9. Заполни size_looks" in system_prompt
    assert "для обуви — стопа и полнота" in system_prompt


def test_template_syntax_error() -> None:
    with pytest.raises(PromptTemplateError):
        validate_template("{{ product.size_text ")


def test_sandbox_blocks_attribute_escape() -> None:
    with pytest.raises(Exception):  # noqa: B017 — SecurityError from the sandbox
        render_user_template("{{ product.__class__.__mro__ }}", {"a": 1}, {})


def test_fit_result_validation_and_text() -> None:
    result = FitResult.model_validate(VALID_RESULT)
    text = render_result_text(result)
    assert "Размер: M" in text and "впритык" in text
    with pytest.raises(ValueError):
        FitResult.model_validate({**VALID_RESULT, "verdict": "maybe"})


def test_password_and_token() -> None:
    h = hash_password("pw")
    assert verify_password("pw", h) and not verify_password("nope", h)
    token = create_token("a@b.c", "s", 1)
    assert decode_token(token, "s") == "a@b.c"
    assert decode_token(token, "other") is None


@pytest.mark.parametrize(
    "raw",
    [
        "postgres://u:p@h:5432/db",
        "postgresql://u:p@h:5432/db",
        "postgresql+asyncpg://u:p@h:5432/db",
    ],
)
def test_database_url_is_normalized_to_asyncpg(raw: str) -> None:
    from app.core.config import Settings

    assert Settings(database_url=raw).database_url == "postgresql+asyncpg://u:p@h:5432/db"
