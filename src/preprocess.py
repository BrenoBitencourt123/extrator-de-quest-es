from __future__ import annotations

import io

import fitz
from PIL import Image, ImageEnhance, ImageFilter, ImageOps


def preprocess_image_bytes(image_bytes: bytes) -> bytes:
    image = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    # Basic denoise + contrast tuning keeps OCR stable on screenshots.
    image = image.filter(ImageFilter.MedianFilter(size=3))
    image = ImageOps.autocontrast(image)
    image = ImageEnhance.Contrast(image).enhance(1.35)

    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def render_pdf_pages(
    file_bytes: bytes,
    *,
    dpi: int = 180,
) -> list[bytes]:
    scale = max(dpi, 72) / 72.0
    matrix = fitz.Matrix(scale, scale)
    pages: list[bytes] = []

    with fitz.open(stream=file_bytes, filetype="pdf") as doc:
        for page in doc:
            pix = page.get_pixmap(matrix=matrix, colorspace=fitz.csRGB)
            pages.append(pix.tobytes("png"))

    return pages
