from __future__ import annotations

import argparse
import importlib
import itertools
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


_REF_RE = re.compile(r"questao\s*(\d+)(?:_(\d+))?\.(png|jpg|jpeg|webp)$", re.IGNORECASE)


@dataclass
class TrialResult:
    score: float
    params: dict[str, float | int]
    compared_pairs: int


def _parse_csv_numbers(raw: str, as_int: bool = False) -> list[int | float]:
    values: list[int | float] = []
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        if as_int:
            values.append(int(item))
        else:
            values.append(float(item))
    return values


def _load_reference_images(reference_dir: Path) -> dict[int, list[Image.Image]]:
    refs: dict[int, list[tuple[int, Image.Image]]] = {}
    for file_path in sorted(reference_dir.glob("*")):
        if not file_path.is_file():
            continue
        m = _REF_RE.match(file_path.name)
        if not m:
            continue
        qn = int(m.group(1))
        idx = int(m.group(2) or "1")
        image = Image.open(file_path).convert("L")
        refs.setdefault(qn, []).append((idx, image))

    out: dict[int, list[Image.Image]] = {}
    for qn, tuples in refs.items():
        tuples.sort(key=lambda x: x[0])
        out[qn] = [img for _, img in tuples]
    return out


def _normalize_image(img: Image.Image, size: int = 128) -> Image.Image:
    return img.resize((size, size), Image.Resampling.BICUBIC)


def _image_similarity(a: Image.Image, b: Image.Image) -> float:
    """Returns [0,1], where 1 is identical-ish after normalization."""
    a_n = _normalize_image(a)
    b_n = _normalize_image(b)
    a_px = list(a_n.getdata())
    b_px = list(b_n.getdata())
    mad = sum(abs(int(x) - int(y)) for x, y in zip(a_px, b_px)) / len(a_px)
    # 0 difference => 1.0 ; 255 difference => 0.0
    return max(0.0, 1.0 - (mad / 255.0))


def _score_question(refs: list[Image.Image], gens: list[Image.Image]) -> tuple[float, int]:
    if not refs or not gens:
        return 0.0, 0

    used: set[int] = set()
    sims: list[float] = []
    for ref in refs:
        best_idx = -1
        best_sim = -1.0
        for idx, gen in enumerate(gens):
            if idx in used:
                continue
            sim = _image_similarity(ref, gen)
            if sim > best_sim:
                best_sim = sim
                best_idx = idx
        if best_idx >= 0:
            used.add(best_idx)
            sims.append(best_sim)

    if not sims:
        return 0.0, 0
    return (sum(sims) / len(sims), len(sims))


def _set_env_for_trial(params: dict[str, float | int]) -> None:
    for key, value in params.items():
        os.environ[key] = str(value)


def _iter_param_grid(args: argparse.Namespace) -> Iterable[dict[str, float | int]]:
    paddings = _parse_csv_numbers(args.cluster_padding)
    min_areas = _parse_csv_numbers(args.min_cluster_area)
    min_sides = _parse_csv_numbers(args.min_cluster_side)
    scales = _parse_csv_numbers(args.render_scale)
    thresholds = _parse_csv_numbers(args.autocrop_threshold, as_int=True)
    label_dists = _parse_csv_numbers(args.figure_text_max_dist)

    for pad, area, side, scale, thr, dist in itertools.product(
        paddings, min_areas, min_sides, scales, thresholds, label_dists
    ):
        yield {
            "IMGEX_CLUSTER_PADDING": pad,
            "IMGEX_MIN_CLUSTER_AREA": area,
            "IMGEX_MIN_CLUSTER_SIDE": side,
            "IMGEX_RENDER_SCALE": scale,
            "IMGEX_AUTOCROP_THRESHOLD": int(thr),
            "IMGEX_FIGURE_TEXT_MAX_DIST": dist,
        }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Calibra recortes usando imagens de referencia (questao XX[_n].png)."
    )
    parser.add_argument("pdf_path", help="PDF base para extracao")
    parser.add_argument("reference_dir", help="Pasta com imagens gabarito")
    parser.add_argument("--top", type=int, default=5, help="Quantidade de melhores combinacoes")
    parser.add_argument("--cluster-padding", default="3,4,5,6")
    parser.add_argument("--min-cluster-area", default="1000,1400,2000,2800")
    parser.add_argument("--min-cluster-side", default="12,16,20")
    parser.add_argument("--render-scale", default="2.0,2.5")
    parser.add_argument("--autocrop-threshold", default="230,235,240")
    parser.add_argument("--figure-text-max-dist", default="24,30,36")
    args = parser.parse_args()

    pdf_path = Path(args.pdf_path)
    reference_dir = Path(args.reference_dir)

    if not pdf_path.exists():
        raise SystemExit(f"PDF nao encontrado: {pdf_path}")
    if not reference_dir.exists():
        raise SystemExit(f"Pasta de referencia nao encontrada: {reference_dir}")

    refs = _load_reference_images(reference_dir)
    if not refs:
        raise SystemExit(
            "Nenhuma imagem de referencia encontrada. Use nomes como: questao 93.png, questao 93_2.png"
        )

    allowed_questions = set(refs.keys())
    pdf_bytes = pdf_path.read_bytes()

    total_trials = 0
    results: list[TrialResult] = []

    for params in _iter_param_grid(args):
        total_trials += 1
        _set_env_for_trial(params)

        # Lazy imports after env assignment
        import src.image_extractor as image_extractor
        import io

        image_extractor = importlib.reload(image_extractor)
        extracted = image_extractor.extract_question_images(
            file_bytes=pdf_bytes,
            allowed_questions=allowed_questions,
        )

        generated: dict[int, list[Image.Image]] = {
            qn: [Image.open(io.BytesIO(content)).convert("L") for _ext, content in imgs]
            for qn, imgs in extracted.items()
        }

        question_scores: list[float] = []
        total_pairs = 0
        for qn, ref_imgs in refs.items():
            gen_imgs = generated.get(qn, [])
            q_score, pairs = _score_question(ref_imgs, gen_imgs)
            if pairs:
                question_scores.append(q_score)
                total_pairs += pairs

        score = sum(question_scores) / len(question_scores) if question_scores else 0.0
        results.append(TrialResult(score=score, params=params, compared_pairs=total_pairs))

    results.sort(key=lambda r: (r.score, r.compared_pairs), reverse=True)

    print(f"Trials executados: {total_trials}")
    print(f"Questoes com referencia: {len(refs)}")
    print("\nTop combinacoes:\n")

    for rank, trial in enumerate(results[: args.top], start=1):
        print(f"{rank}. score={trial.score:.4f} pairs={trial.compared_pairs}")
        for key, value in trial.params.items():
            print(f"   {key}={value}")
        print()

    if results:
        best = results[0]
        print("Melhor bloco para colar no .env:\n")
        for key, value in best.params.items():
            print(f"{key}={value}")


if __name__ == "__main__":
    main()
