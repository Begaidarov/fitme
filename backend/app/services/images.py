"""Image normalisation: HEIC → JPEG, EXIF removal, resize to the long side limit."""

import hashlib
import io
from dataclasses import dataclass

from PIL import Image, ImageOps, UnidentifiedImageError

try:  # pillow-heif registers a HEIC/HEIF opener for Pillow
    from pillow_heif import register_heif_opener

    register_heif_opener()
except ImportError:  # pragma: no cover — HEIC simply won't be accepted
    pass

Image.MAX_IMAGE_PIXELS = 60_000_000  # protection against decompression bombs

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP", "HEIF", "HEIC", "MPO"}


class ImageError(ValueError):
    pass


@dataclass(frozen=True)
class ProcessedImage:
    data: bytes
    mime: str
    width: int
    height: int
    sha256: str


def process_image(raw: bytes, max_side: int = 1568) -> ProcessedImage:
    try:
        img = Image.open(io.BytesIO(raw))
        fmt = (img.format or "").upper()
        if fmt not in ALLOWED_FORMATS:
            raise ImageError("Поддерживаются только jpg, png, webp и heic")
        img.load()
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise ImageError("Файл не похож на изображение") from exc

    img = ImageOps.exif_transpose(img)  # keep orientation, then drop all metadata
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        background = Image.new("RGB", img.size, (255, 255, 255))
        background.paste(img, mask=img.getchannel("A"))
        img = background
    elif img.mode != "RGB":
        img = img.convert("RGB")

    img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)

    out = io.BytesIO()
    # No exif= argument → metadata is not written.
    img.save(out, format="JPEG", quality=88, optimize=True)
    data = out.getvalue()
    return ProcessedImage(
        data=data,
        mime="image/jpeg",
        width=img.width,
        height=img.height,
        sha256=hashlib.sha256(data).hexdigest(),
    )
