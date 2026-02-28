"""
Test suite do enem_extractor.

Testa:
  1. Regressão anti-bug: alternativa A não deve conter início do enunciado.
  2. Questões 'ok' não têm orphan_image.
  3. Imagens de tirinha/gráfico devem estar no stem, não nas alternativas.
  4. Unidade: validate_question, _validate_markers, normalize_text, etc.

Para rodar com PDF real:
  pytest tests/test_enem_pipeline.py --pdf "caminho/para/enem2020_d2.pdf"

Sem PDF real, os testes de integração são skippados.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

# ── Fixtures de configuração ───────────────────────────────────────────────────

def pytest_addoption(parser):
    parser.addoption(
        "--pdf", action="store", default=None,
        help="Caminho do PDF real para testes de integração"
    )
    parser.addoption(
        "--out", action="store", default=None,
        help="Diretório de saída (default: tests/tmp_out)"
    )


@pytest.fixture(scope="session")
def pdf_path(request):
    return request.config.getoption("--pdf")


@pytest.fixture(scope="session")
def out_dir(request, tmp_path_factory):
    out = request.config.getoption("--out")
    if out:
        return Path(out)
    return tmp_path_factory.mktemp("enem_out")


@pytest.fixture(scope="session")
def pipeline_result(pdf_path, out_dir):
    """Roda o pipeline uma vez e retorna as questões. Skip se sem PDF."""
    if not pdf_path:
        pytest.skip("PDF não fornecido (use --pdf)")
    pdf = Path(pdf_path)
    if not pdf.exists():
        pytest.skip(f"PDF não encontrado: {pdf}")

    from enem_extractor.pipeline import run_pipeline

    questions = run_pipeline(
        pdf_path=pdf,
        out_dir=out_dir,
        year=2020,
        day=2,
        dpi=200,  # DPI menor para testes mais rápidos
        save_debug=True,
    )
    return questions


# ── Testes unitários (sem PDF) ─────────────────────────────────────────────────

class TestTextUtils:
    def test_normalize_text_basic(self):
        from enem_extractor.utils.text_utils import normalize_text
        assert normalize_text("  hello  \n\n\n  world  ") == "hello\n\nworld"

    def test_normalize_text_remove_cr(self):
        from enem_extractor.utils.text_utils import normalize_text
        assert "\r" not in normalize_text("a\r\nb")

    def test_clean_option_text_letter_paren(self):
        from enem_extractor.utils.text_utils import clean_option_text
        assert clean_option_text("A) texto aqui", "A") == "texto aqui"

    def test_clean_option_text_letter_dot(self):
        from enem_extractor.utils.text_utils import clean_option_text
        assert clean_option_text("B. texto aqui", "B") == "texto aqui"

    def test_clean_option_text_letter_space(self):
        from enem_extractor.utils.text_utils import clean_option_text
        assert clean_option_text("C texto", "C") == "texto"

    def test_is_likely_stem_beginning_positive(self):
        from enem_extractor.utils.text_utils import is_likely_stem_beginning
        assert is_likely_stem_beginning("Leia o texto a seguir e responda")

    def test_is_likely_stem_beginning_negative(self):
        from enem_extractor.utils.text_utils import is_likely_stem_beginning
        assert not is_likely_stem_beginning("apenas 5 reais por mês")


class TestBboxUtils:
    def test_merge_rects_nearby(self):
        from enem_extractor.models import Rect
        from enem_extractor.utils.bbox_utils import merge_nearby_rects
        r1 = Rect(0, 0, 100, 50)
        r2 = Rect(0, 55, 100, 50)  # 5px de gap
        merged = merge_nearby_rects([r1, r2], max_dist=10)
        assert len(merged) == 1
        assert merged[0].y == 0
        assert merged[0].y2 == 105

    def test_merge_rects_far(self):
        from enem_extractor.models import Rect
        from enem_extractor.utils.bbox_utils import merge_nearby_rects
        r1 = Rect(0, 0, 100, 50)
        r2 = Rect(0, 200, 100, 50)  # gap grande
        merged = merge_nearby_rects([r1, r2], max_dist=10)
        assert len(merged) == 2

    def test_assign_rect_to_stem(self):
        from enem_extractor.models import Rect
        from enem_extractor.utils.bbox_utils import assign_rect_to_regions
        stem = Rect(0, 0, 400, 200)
        img = Rect(50, 50, 100, 100)
        result = assign_rect_to_regions(img, stem, {})
        assert result == "stem"

    def test_assign_rect_to_option(self):
        from enem_extractor.models import Rect
        from enem_extractor.utils.bbox_utils import assign_rect_to_regions
        stem = Rect(0, 0, 400, 200)
        opt_a = Rect(0, 200, 400, 100)
        img = Rect(50, 220, 100, 50)
        result = assign_rect_to_regions(img, stem, {"A": opt_a})
        assert result == "A"

    def test_assign_orphan(self):
        from enem_extractor.models import Rect
        from enem_extractor.utils.bbox_utils import assign_rect_to_regions
        stem = Rect(0, 0, 100, 100)
        img = Rect(500, 500, 100, 100)  # fora de tudo
        result = assign_rect_to_regions(img, stem, {})
        assert result is None


class TestValidate:
    def _make_content(self, text: str, images: list = None) -> "BlockContent":
        from enem_extractor.models import BlockContent
        return BlockContent(text=text, images=images or [])

    def test_ok_questao(self):
        from enem_extractor.validate import validate_question
        stem = self._make_content("Este é o enunciado da questão.")
        options = {
            "A": self._make_content("Opção A"),
            "B": self._make_content("Opção B"),
            "C": self._make_content("Opção C"),
            "D": self._make_content("Opção D"),
            "E": self._make_content("Opção E"),
        }
        result = validate_question(stem, options, [], [])
        assert result["status"] == "ok"
        assert result["issues"] == []

    def test_stem_vazio(self):
        from enem_extractor.validate import validate_question
        stem = self._make_content("")
        options = {l: self._make_content(f"Opção {l}") for l in "ABCDE"}
        result = validate_question(stem, options, [], [])
        assert result["status"] == "broken"
        assert "stem_empty" in result["issues"]

    def test_alternativas_faltando(self):
        from enem_extractor.validate import validate_question
        stem = self._make_content("Enunciado")
        options = {
            "A": self._make_content("Opção A"),
            "B": self._make_content("Opção B"),
        }
        result = validate_question(stem, options, ["missing_options: ['C','D','E']"], [])
        assert result["status"] == "needs_review"

    def test_stem_leaked_into_A(self):
        from enem_extractor.validate import validate_question
        stem = self._make_content("")
        # Alternativa A contém texto longo que parece enunciado
        long_text = (
            "Leia o texto a seguir e responda: "
            "Na história da humanidade, muitos eventos marcaram a trajetória "
            "das civilizações ao longo dos séculos, transformando sociedades "
            "e culturas de maneira profunda e irreversível. "
        ) * 3
        options = {
            "A": self._make_content(long_text),
            "B": self._make_content("curta"),
            "C": self._make_content("curta"),
            "D": self._make_content("curta"),
            "E": self._make_content("curta"),
        }
        result = validate_question(stem, options, [], [])
        assert "stem_leaked_into_A" in result["issues"]

    def test_orphan_image_downgrade(self):
        from enem_extractor.validate import validate_question
        stem = self._make_content("Enunciado")
        options = {l: self._make_content(f"Opção {l}") for l in "ABCDE"}
        result = validate_question(
            stem, options, [], ["orphan_image: 1 imagem(ns) não atribuída(s)"]
        )
        assert result["status"] == "needs_review"


class TestOptionValidation:
    def test_anti_bug_single_A(self):
        """
        Regra anti-bug: só encontrar 'A' NÃO deve ser classificado como alternativa.
        """
        from enem_extractor.options import _validate_markers
        # Apenas A presente
        candidates = [{"letter": "A", "text_after": "algo", "x": 100, "y": 500}]
        valid, issues = _validate_markers(candidates)
        assert len(valid) == 0
        assert any("insufficient" in i for i in issues)

    def test_anti_bug_A_B_only(self):
        """A e B não são suficientes (mínimo ABC)."""
        from enem_extractor.options import _validate_markers
        candidates = [
            {"letter": "A", "text_after": "algo", "x": 100, "y": 500},
            {"letter": "B", "text_after": "algo", "x": 100, "y": 600},
        ]
        valid, issues = _validate_markers(candidates)
        assert len(valid) == 0

    def test_valid_A_B_C(self):
        """A, B, C suficientes (mínimo)."""
        from enem_extractor.options import _validate_markers
        candidates = [
            {"letter": "A", "text_after": "texto A", "x": 100, "y": 500, "strong": True},
            {"letter": "B", "text_after": "texto B", "x": 100, "y": 600, "strong": True},
            {"letter": "C", "text_after": "texto C", "x": 100, "y": 700, "strong": True},
        ]
        valid, issues = _validate_markers(candidates)
        assert len(valid) == 3
        assert not any("insufficient" in i for i in issues)

    def test_valid_A_B_C_D_E(self):
        """Todas as 5 alternativas."""
        from enem_extractor.options import _validate_markers
        candidates = [
            {"letter": l, "text_after": f"texto {l}", "x": 100, "y": 500 + i * 100, "strong": True}
            for i, l in enumerate("ABCDE")
        ]
        valid, issues = _validate_markers(candidates)
        assert len(valid) == 5
        assert not any("insufficient" in i for i in issues)

    def test_out_of_order_rejected(self):
        """Marcadores fora de ordem vertical devem ser rejeitados."""
        from enem_extractor.options import _validate_markers
        # B aparece ANTES de A no eixo y (impossível em layout normal)
        candidates = [
            {"letter": "A", "text_after": "A", "x": 100, "y": 700},  # A está abaixo de B
            {"letter": "B", "text_after": "B", "x": 100, "y": 500},
            {"letter": "C", "text_after": "C", "x": 100, "y": 800},
        ]
        valid, issues = _validate_markers(candidates)
        assert any("not_in_vertical_order" in i or "after" in i for i in issues)


class TestRect:
    def test_contains_point(self):
        from enem_extractor.models import Rect
        r = Rect(10, 10, 100, 100)
        assert r.contains_point(50, 50)
        assert not r.contains_point(5, 5)

    def test_iou_overlap(self):
        from enem_extractor.models import Rect
        r1 = Rect(0, 0, 100, 100)
        r2 = Rect(50, 50, 100, 100)
        iou = r1.iou(r2)
        assert 0 < iou < 1

    def test_iou_no_overlap(self):
        from enem_extractor.models import Rect
        r1 = Rect(0, 0, 50, 50)
        r2 = Rect(100, 100, 50, 50)
        assert r1.iou(r2) == 0.0

    def test_merge(self):
        from enem_extractor.models import Rect
        r1 = Rect(0, 0, 50, 50)
        r2 = Rect(30, 30, 50, 50)
        merged = r1.merge(r2)
        assert merged.x == 0
        assert merged.y == 0
        assert merged.x2 == 80
        assert merged.y2 == 80


# ── Testes de integração (requerem PDF real) ──────────────────────────────────

class TestIntegration:
    def test_pipeline_returns_questions(self, pipeline_result):
        """Pipeline deve retornar ao menos 1 questão."""
        assert len(pipeline_result) > 0

    def test_no_broken_stem(self, pipeline_result):
        """Questões 'ok' não devem ter stem vazio."""
        ok_questions = [q for q in pipeline_result if q.validation["status"] == "ok"]
        for q in ok_questions:
            assert not q.stem.is_empty, f"{q.question_id}: stem vazio mas status=ok"

    def test_no_orphan_image_in_ok(self, pipeline_result):
        """
        Questões com status 'ok' NÃO podem ter orphan_image.
        """
        ok_questions = [q for q in pipeline_result if q.validation["status"] == "ok"]
        for q in ok_questions:
            issues = q.validation.get("issues", [])
            has_orphan = any("orphan_image" in i for i in issues)
            assert not has_orphan, (
                f"{q.question_id}: tem orphan_image mas status=ok"
            )

    def test_anti_bug_A_not_contains_stem(self, pipeline_result):
        """
        REGRESSÃO: alternativa A não deve conter o início do enunciado.
        Verifica questões onde o stem começa com 'A ' (ex: 'A tabela...')
        """
        from enem_extractor.utils.text_utils import is_likely_stem_beginning

        regressions = []
        for q in pipeline_result:
            stem_text = q.stem.text.strip()
            opt_a = q.options.get("A")
            if not opt_a:
                continue

            opt_a_text = opt_a.text.strip()
            if not opt_a_text:
                continue

            # Se o stem está (quase) vazio e A tem conteúdo típico de enunciado
            if len(stem_text) < 20 and is_likely_stem_beginning(opt_a_text[:200]):
                regressions.append(q.question_id)

        assert not regressions, (
            f"Possível vazamento de enunciado em alternativa A: {regressions}"
        )

    def test_ok_questions_have_5_options(self, pipeline_result):
        """Questões 'ok' devem ter as 5 alternativas."""
        ok_questions = [q for q in pipeline_result if q.validation["status"] == "ok"]
        for q in ok_questions:
            letters = set(q.options.keys())
            assert letters == {"A", "B", "C", "D", "E"}, (
                f"{q.question_id}: alternativas={letters}"
            )

    def test_manifest_exists(self, pipeline_result, out_dir):
        """Manifest deve ser gerado."""
        manifest = out_dir / "manifest.json"
        assert manifest.exists()
        data = json.loads(manifest.read_text(encoding="utf-8"))
        assert data["total_questions"] == len(pipeline_result)

    def test_json_files_exist(self, pipeline_result, out_dir):
        """JSON de cada questão deve existir."""
        for q in pipeline_result[:5]:  # verifica os 5 primeiros
            json_path = out_dir / "questions" / f"{q.question_id}.json"
            assert json_path.exists(), f"JSON não encontrado: {json_path}"
            data = json.loads(json_path.read_text(encoding="utf-8"))
            assert data["question_id"] == q.question_id

    def test_images_in_stem_not_options_by_default(self, pipeline_result):
        """
        Para questões com tirinha/gráfico no stem:
        a imagem deve estar em stem.images, não em opções,
        a menos que esteja claramente dentro do bbox da alternativa.
        (Heurística: se stem tem imagens e opções também, checar posicionamento.)
        """
        for q in pipeline_result:
            stem_has_imgs = bool(q.stem.images)
            opts_have_imgs = any(
                bool(q.options[l].images)
                for l in q.options
            )
            if stem_has_imgs and opts_have_imgs:
                # Não é necessariamente errado, mas vamos logar para revisão
                # O teste verifica que se stem tem imagens,
                # as imagens de alternativas têm bbox dentro da alternativa
                for letter, opt in q.options.items():
                    for img in opt.images:
                        img_y = img.bbox.rect.y
                        opt_bbox = q.debug.get("bboxes", {}).get("options", {}).get(letter)
                        if opt_bbox:
                            opt_y_start = opt_bbox.get("y", 0)
                            opt_y_end = opt_y_start + opt_bbox.get("h", 0)
                            assert opt_y_start <= img_y <= opt_y_end, (
                                f"{q.question_id}: imagem em opção {letter} "
                                f"está fora do bbox da alternativa"
                            )
