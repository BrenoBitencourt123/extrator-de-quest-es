from __future__ import annotations

import io
import json
import os
from pathlib import Path
import re
import unicodedata
import zipfile
from collections import defaultdict

import fitz
from PIL import Image, ImageDraw


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


VECTOR_PATH_MIN_SIDE = _env_float("IMGEX_VECTOR_PATH_MIN_SIDE", 1.0)
CLUSTER_PADDING = _env_float("IMGEX_CLUSTER_PADDING", 4.0)
RENDER_MARGIN = _env_float("IMGEX_RENDER_MARGIN", 2.0)
MIN_CLUSTER_AREA = _env_float("IMGEX_MIN_CLUSTER_AREA", 1200.0)
MIN_CLUSTER_SIDE = _env_float("IMGEX_MIN_CLUSTER_SIDE", 20.0)
_AUTOCROP_THRESHOLD = _env_int("IMGEX_AUTOCROP_THRESHOLD", 240)
_RENDER_SCALE = _env_float("IMGEX_RENDER_SCALE", 2.0)

# Text labels near drawings must be included in cluster bbox.
_FIGURE_TEXT_MAX_CHARS = _env_int("IMGEX_FIGURE_TEXT_MAX_CHARS", 35)
_FIGURE_TEXT_MAX_DIST = _env_float("IMGEX_FIGURE_TEXT_MAX_DIST", 30.0)

# Horizontal separators between questions.
_SEPARATOR_MIN_WIDTH = _env_float("IMGEX_SEPARATOR_MIN_WIDTH", 200.0)
_SEPARATOR_MAX_HEIGHT = _env_float("IMGEX_SEPARATOR_MAX_HEIGHT", 3.0)

# Debug artifacts.
_DEBUG_MAX_PAGES = _env_int("IMGEX_DEBUG_MAX_PAGES", 20)


def _normalize_for_match(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    no_accents = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return no_accents.lower()


def _extract_number_token(token: str) -> int | None:
    clean = re.sub(r"\D+", "", token)
    if not clean:
        return None
    value = int(clean)
    if value <= 0:
        return None
    return value


def _page_question_markers(page: fitz.Page) -> list[tuple[int, float, float, float]]:
    words = page.get_text("words")
    words_sorted = sorted(words, key=lambda w: (w[1], w[0]))
    markers: list[tuple[int, float, float, float]] = []
    for idx, word in enumerate(words_sorted[:-1]):
        current = _normalize_for_match(word[4])
        if current != "questao":
            continue
        next_word = words_sorted[idx + 1]
        question_number = _extract_number_token(next_word[4])
        if question_number is None:
            continue
        header_y1 = max(float(word[3]), float(next_word[3]))
        markers.append((question_number, float(word[0]), float(word[1]), header_y1))
    return markers


def _is_same_column(x_a: float, x_b: float, tolerance: float = 80.0) -> bool:
    return abs(x_a - x_b) <= tolerance


def _rect_key(rect: fitz.Rect) -> tuple[int, int, int, int]:
    return (
        int(round(rect.x0)),
        int(round(rect.y0)),
        int(round(rect.x1)),
        int(round(rect.y1)),
    )


def _expand_rect(rect: fitz.Rect, padding: float) -> fitz.Rect:
    return fitz.Rect(
        rect.x0 - padding,
        rect.y0 - padding,
        rect.x1 + padding,
        rect.y1 + padding,
    )


def _cluster_rects(rects: list[fitz.Rect]) -> list[fitz.Rect]:
    if not rects:
        return []

    ordered = sorted(rects, key=lambda r: (r.y0, r.x0))
    parents = list(range(len(ordered)))

    def find(idx: int) -> int:
        while parents[idx] != idx:
            parents[idx] = parents[parents[idx]]
            idx = parents[idx]
        return idx

    def union(a: int, b: int) -> None:
        ra = find(a)
        rb = find(b)
        if ra != rb:
            parents[rb] = ra

    expanded = [_expand_rect(rect, CLUSTER_PADDING) for rect in ordered]
    for i, rect_i in enumerate(expanded):
        for j in range(i + 1, len(expanded)):
            if rect_i.intersects(expanded[j]):
                union(i, j)

    grouped: dict[int, list[fitz.Rect]] = defaultdict(list)
    for idx, rect in enumerate(ordered):
        grouped[find(idx)].append(rect)

    return [_union_rect(group) for group in grouped.values()]


def _union_rect(rects: list[fitz.Rect]) -> fitz.Rect:
    x0 = min(r.x0 for r in rects)
    y0 = min(r.y0 for r in rects)
    x1 = max(r.x1 for r in rects)
    y1 = max(r.y1 for r in rects)
    return fitz.Rect(x0, y0, x1, y1)


def _collect_raster_rects(page: fitz.Page) -> list[fitz.Rect]:
    rects: list[fitz.Rect] = []
    for image in page.get_images(full=True):
        xref = image[0]
        image_rects = page.get_image_rects(xref)
        if not image_rects:
            continue
        rects.extend(image_rects)
    return rects


def _collect_vector_rects(page: fitz.Page) -> list[fitz.Rect]:
    """Collect drawing boxes, skipping degenerate paths and layout separators."""
    rects: list[fitz.Rect] = []
    for drawing in page.get_drawings():
        rect = drawing.get("rect")
        if rect is None:
            continue
        if rect.width < VECTOR_PATH_MIN_SIDE or rect.height < VECTOR_PATH_MIN_SIDE:
            continue
        if rect.width >= _SEPARATOR_MIN_WIDTH and rect.height <= _SEPARATOR_MAX_HEIGHT:
            continue
        rects.append(rect)
    return rects


def _collect_figure_text_rects(
    page: fitz.Page,
    drawing_rects: list[fitz.Rect],
) -> list[fitz.Rect]:
    if not drawing_rects:
        return []

    def near_any_drawing(text_rect: fitz.Rect) -> bool:
        expanded = _expand_rect(text_rect, _FIGURE_TEXT_MAX_DIST)
        return any(expanded.intersects(dr) for dr in drawing_rects)

    rects: list[fitz.Rect] = []
    blocks = page.get_text("rawdict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]
    for block in blocks:
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            line_text = "".join(
                span.get("text", "") for span in line.get("spans", [])
            ).strip()
            if not line_text or len(line_text) >= _FIGURE_TEXT_MAX_CHARS:
                continue
            bbox = line.get("bbox")
            if not bbox:
                continue
            text_rect = fitz.Rect(bbox)
            if near_any_drawing(text_rect):
                rects.append(text_rect)
    return rects


def _question_region_for_rect(
    rect: fitz.Rect,
    markers: list[tuple[int, float, float, float]],
) -> int | None:
    if not markers:
        return None

    image_x = float(rect.x0)
    image_y = float(rect.y0)

    column_markers = [
        (num, x, y0, y1)
        for num, x, y0, y1 in markers
        if _is_same_column(x, image_x)
    ]
    if not column_markers:
        column_markers = list(markers)

    column_markers.sort(key=lambda item: item[2])

    for idx, (question_number, _marker_x, start_y, _header_y1) in enumerate(column_markers):
        next_start = (
            column_markers[idx + 1][2] if idx + 1 < len(column_markers) else float("inf")
        )
        if start_y <= image_y < next_start:
            return question_number
    return None


def _render_cropped(page: fitz.Page, clip_rect: fitz.Rect) -> bytes:
    matrix = fitz.Matrix(_RENDER_SCALE, _RENDER_SCALE)
    pix = page.get_pixmap(clip=clip_rect, colorspace=fitz.csRGB, matrix=matrix)
    w, h, n = pix.width, pix.height, pix.n
    s = pix.samples

    top = next(
        (y for y in range(h) if min(s[y * w * n : (y + 1) * w * n]) < _AUTOCROP_THRESHOLD),
        0,
    )
    bottom = next(
        (y for y in range(h - 1, -1, -1) if min(s[y * w * n : (y + 1) * w * n]) < _AUTOCROP_THRESHOLD),
        h - 1,
    )

    if top >= bottom:
        return pix.tobytes("png")

    left, right = w, 0
    for y in range(top, bottom + 1):
        row = s[y * w * n : (y + 1) * w * n]
        for x in range(w):
            px = x * n
            if (
                row[px] < _AUTOCROP_THRESHOLD
                or row[px + 1] < _AUTOCROP_THRESHOLD
                or row[px + 2] < _AUTOCROP_THRESHOLD
            ):
                if x < left:
                    left = x
                if x > right:
                    right = x

    if left > right:
        return pix.tobytes("png")

    inv = 1.0 / _RENDER_SCALE
    pad = RENDER_MARGIN
    tight = fitz.Rect(
        clip_rect.x0 + left * inv - pad,
        clip_rect.y0 + top * inv - pad,
        clip_rect.x0 + (right + 1) * inv + pad,
        clip_rect.y0 + (bottom + 1) * inv + pad,
    ) & page.rect
    return page.get_pixmap(clip=tight, colorspace=fitz.csRGB, matrix=matrix).tobytes("png")


def _rect_to_px(rect: fitz.Rect, scale: float) -> tuple[int, int, int, int]:
    return (
        int(round(rect.x0 * scale)),
        int(round(rect.y0 * scale)),
        int(round(rect.x1 * scale)),
        int(round(rect.y1 * scale)),
    )


def _write_debug_page_artifacts(
    page: fitz.Page,
    markers: list[tuple[int, float, float, float]],
    raster_rects: list[fitz.Rect],
    vector_rects: list[fitz.Rect],
    figure_text_rects: list[fitz.Rect],
    clusters_by_question: dict[int, list[fitz.Rect]],
    output_dir: Path,
) -> None:
    matrix = fitz.Matrix(_RENDER_SCALE, _RENDER_SCALE)
    pix = page.get_pixmap(colorspace=fitz.csRGB, matrix=matrix)
    raw_img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    raw_img.save(output_dir / f"page_{page.number + 1:03d}_raw.png")

    overlay = raw_img.copy()
    draw = ImageDraw.Draw(overlay)

    for rect in raster_rects:
        draw.rectangle(_rect_to_px(rect, _RENDER_SCALE), outline=(86, 156, 214), width=2)
    for rect in vector_rects:
        draw.rectangle(_rect_to_px(rect, _RENDER_SCALE), outline=(76, 175, 80), width=2)
    for rect in figure_text_rects:
        draw.rectangle(_rect_to_px(rect, _RENDER_SCALE), outline=(255, 193, 7), width=2)

    for qn, rects in clusters_by_question.items():
        for rect in rects:
            x0, y0, x1, y1 = _rect_to_px(rect, _RENDER_SCALE)
            draw.rectangle((x0, y0, x1, y1), outline=(244, 67, 54), width=3)
            draw.text((x0 + 4, max(0, y0 - 14)), f"Q{qn}", fill=(244, 67, 54))

    for qn, marker_x, start_y, _header_y1 in markers:
        mx = int(round(marker_x * _RENDER_SCALE))
        my = int(round(start_y * _RENDER_SCALE))
        draw.line((mx - 20, my, mx + 220, my), fill=(156, 39, 176), width=2)
        draw.text((mx - 18, max(0, my - 14)), f"Q{qn}", fill=(156, 39, 176))

    overlay.save(output_dir / f"page_{page.number + 1:03d}_overlay.png")

    summary = {
        "page": page.number + 1,
        "counts": {
            "markers": len(markers),
            "raster_rects": len(raster_rects),
            "vector_rects": len(vector_rects),
            "figure_text_rects": len(figure_text_rects),
            "clusters": sum(len(v) for v in clusters_by_question.values()),
        },
        "params": {
            "cluster_padding": CLUSTER_PADDING,
            "render_margin": RENDER_MARGIN,
            "min_cluster_area": MIN_CLUSTER_AREA,
            "min_cluster_side": MIN_CLUSTER_SIDE,
            "autocrop_threshold": _AUTOCROP_THRESHOLD,
            "render_scale": _RENDER_SCALE,
        },
    }
    (output_dir / f"page_{page.number + 1:03d}_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def extract_question_images(
    file_bytes: bytes,
    allowed_questions: set[int] | None = None,
    debug_dir: str | Path | None = None,
) -> dict[int, list[tuple[str, bytes]]]:
    doc = fitz.open(stream=file_bytes, filetype="pdf")
    images_by_question: dict[int, list[tuple[str, bytes]]] = defaultdict(list)
    seen: set[tuple[int, int, int, int, int]] = set()

    effective_debug_dir = debug_dir or os.getenv("IMGEX_DEBUG_DIR")
    debug_path = Path(effective_debug_dir) if effective_debug_dir else None
    debug_pages_written = 0

    with doc:
        for page in doc:
            markers = _page_question_markers(page)
            if not markers:
                continue

            marker_header_y1: dict[int, float] = {num: y1 for num, _x, _y0, y1 in markers}
            rects_by_question: dict[int, list[fitz.Rect]] = defaultdict(list)

            vector_rects = _collect_vector_rects(page)
            raster_rects = _collect_raster_rects(page)
            figure_text_rects = _collect_figure_text_rects(page, vector_rects)
            visual_rects = raster_rects + vector_rects + figure_text_rects

            for rect in visual_rects:
                question_number = _question_region_for_rect(rect=rect, markers=markers)
                if question_number is None:
                    continue
                if allowed_questions and question_number not in allowed_questions:
                    continue

                occurrence_key = (page.number, question_number, *_rect_key(rect))
                if occurrence_key in seen:
                    continue
                seen.add(occurrence_key)
                rects_by_question[question_number].append(rect)

            debug_clusters_for_page: dict[int, list[fitz.Rect]] = defaultdict(list)

            for question_number, question_rects in rects_by_question.items():
                for clip_rect in _cluster_rects(question_rects):
                    if clip_rect.width < MIN_CLUSTER_SIDE or clip_rect.height < MIN_CLUSTER_SIDE:
                        continue
                    if clip_rect.get_area() < MIN_CLUSTER_AREA:
                        continue

                    header_y1 = marker_header_y1.get(question_number, 0.0)
                    clip_rect = fitz.Rect(
                        clip_rect.x0,
                        max(clip_rect.y0, header_y1),
                        clip_rect.x1,
                        clip_rect.y1,
                    )
                    clip_rect = _expand_rect(clip_rect, RENDER_MARGIN) & page.rect

                    debug_clusters_for_page[question_number].append(clip_rect)
                    content = _render_cropped(page, clip_rect)
                    if not content:
                        continue
                    images_by_question[question_number].append(("png", content))

            if debug_path is not None and debug_pages_written < _DEBUG_MAX_PAGES:
                debug_path.mkdir(parents=True, exist_ok=True)
                _write_debug_page_artifacts(
                    page=page,
                    markers=markers,
                    raster_rects=raster_rects,
                    vector_rects=vector_rects,
                    figure_text_rects=figure_text_rects,
                    clusters_by_question=dict(debug_clusters_for_page),
                    output_dir=debug_path,
                )
                debug_pages_written += 1

    return dict(images_by_question)


def build_question_image_zip(images_by_question: dict[int, list[tuple[str, bytes]]]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for question_number in sorted(images_by_question):
            images = images_by_question[question_number]
            for idx, (ext, content) in enumerate(images, start=1):
                base = f"questao {question_number:02d}"
                suffix = "" if idx == 1 else f"_{idx}"
                file_name = f"{base}{suffix}.{ext}"
                zf.writestr(file_name, content)
    return buf.getvalue()


def save_question_images(
    images_by_question: dict[int, list[tuple[str, bytes]]],
    output_dir: str | Path,
) -> list[str]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    for old_file in output.glob("questao *.*"):
        old_file.unlink()
    saved_files: list[str] = []

    for question_number in sorted(images_by_question):
        images = images_by_question[question_number]
        for idx, (ext, content) in enumerate(images, start=1):
            base = f"questao {question_number:02d}"
            suffix = "" if idx == 1 else f"_{idx}"
            file_name = f"{base}{suffix}.{ext}"
            file_path = output / file_name
            file_path.write_bytes(content)
            saved_files.append(str(file_path))

    return saved_files
