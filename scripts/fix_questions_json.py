import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple


NOISE_INLINE_PATTERNS = [
    r"\*0\d{5}[A-Z]{2}\d+\*",
    r"(?:CN|MT)\s*-\s*2.?\s*dia\s*\|\s*Caderno\s*7\s*-\s*AZUL\s*-\s*P[aá]gina\s*\d+",
    r"2.?\s*dia\s*\|\s*Caderno\s*7\s*-\s*AZUL\s*-\s*P[aá]gina\s*\d+",
]

NOISE_LINE_PATTERNS = [
    r"^(?:CN|MT)\s*-\s*2.?\s*dia\s*\|.*$",
    r"^\*0\d{5}[A-Z]{2}\d+\*$",
    r"^\*\d+\*$",
]


def clean_noise(text: str) -> str:
    if not text:
        return ""
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n")
    for pat in NOISE_INLINE_PATTERNS:
        cleaned = re.sub(pat, " ", cleaned, flags=re.IGNORECASE)

    lines: List[str] = []
    for line in cleaned.split("\n"):
        s = line.strip()
        if not s:
            lines.append("")
            continue
        if "Caderno 7 - AZUL - Página" in s:
            continue
        if any(re.match(p, s, flags=re.IGNORECASE) for p in NOISE_LINE_PATTERNS):
            continue
        lines.append(line)

    cleaned = "\n".join(lines)
    cleaned = re.sub(r"[ \t]+", " ", cleaned)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


def normalize_text(text: str) -> str:
    text = clean_noise(text)
    parts = [p.strip() for p in text.split("\n") if p.strip()]
    joined = " ".join(parts)
    joined = re.sub(r"\s+", " ", joined).strip()
    return joined


@dataclass
class Marker:
    label: str
    label_start: int
    content_start: int


def _find_markers_line_start(text: str) -> List[Marker]:
    markers: List[Marker] = []
    pattern = re.compile(r"(^|\n)\s*([A-E])\s+", flags=re.MULTILINE)
    for m in pattern.finditer(text):
        markers.append(Marker(label=m.group(2), label_start=m.start(2), content_start=m.end(0)))
    return markers


def _pick_best_sequence(markers: List[Marker], text_len: int) -> Optional[List[Marker]]:
    a_indexes = [i for i, m in enumerate(markers) if m.label == "A"]
    if not a_indexes:
        return None

    best_seq: Optional[List[Marker]] = None
    best_score = float("-inf")

    for ai in a_indexes:
        seq: List[Marker] = [markers[ai]]
        pos = ai
        ok = True
        for want in ["B", "C", "D", "E"]:
            found = None
            for j in range(pos + 1, len(markers)):
                if markers[j].label == want:
                    found = j
                    break
            if found is None:
                ok = False
                break
            seq.append(markers[found])
            pos = found
        if not ok:
            continue

        statement_len = seq[0].label_start
        after_e_len = text_len - seq[-1].content_start
        score = statement_len - 0.4 * after_e_len
        if score > best_score:
            best_score = score
            best_seq = seq

    return best_seq


def parse_from_raw_block(raw_block: str, qnum: int) -> Tuple[str, List[Dict[str, str]], List[str]]:
    notes: List[str] = []
    text = clean_noise(raw_block or "")
    text = re.sub(rf"^\s*Quest[aã]o\s*{qnum}\s*", "", text, count=1, flags=re.IGNORECASE)
    text = re.sub(r"^\s*Quest[aã]o\s*\d+\s*", "", text, count=1, flags=re.IGNORECASE)
    text = text.strip()

    markers = _find_markers_line_start(text)
    seq = _pick_best_sequence(markers, len(text))

    if seq is None:
        notes.append("parse_failed_no_full_A_to_E")
        statement = normalize_text(text) or "ENUNCIADO INDISPONÍVEL (ver página(s) do PDF)"
        alternatives = [
            {"label": lbl, "text": "OPÇÃO GRÁFICA (ver página(s) do PDF)"}
            for lbl in ["A", "B", "C", "D", "E"]
        ]
        return statement, alternatives, notes

    statement_raw = text[: seq[0].label_start]
    statement = normalize_text(statement_raw)

    alternatives: List[Dict[str, str]] = []
    for i, marker in enumerate(seq):
        end = seq[i + 1].label_start if i < 4 else len(text)
        alt_raw = text[marker.content_start:end]
        alt_txt = normalize_text(alt_raw)
        if not alt_txt:
            alt_txt = "OPÇÃO GRÁFICA (ver página(s) do PDF)"
            notes.append("needs_image_review")
        alternatives.append({"label": marker.label, "text": alt_txt})

    if not statement:
        statement = "ENUNCIADO INDISPONÍVEL (ver página(s) do PDF)"
        notes.append("statement_placeholder")

    return statement, alternatives, notes


def _has_statement_mixed_in_alt_a(alt_a: str) -> bool:
    t = alt_a.strip()
    if not t:
        return False
    patterns = [
        r"\bQual\b",
        r"\bEm\b",
        r"\bUma\b",
        r"\bUm\b",
        r"\bA\b",
    ]
    if len(t) < 120:
        return False
    if "?" in t:
        return True
    return any(re.search(p, t) for p in patterns)


def fix_question(question_obj: Dict) -> Tuple[Dict, Dict]:
    qnum = int(question_obj.get("question_number"))
    raw_block = question_obj.get("raw_block") or ""
    source_pages = question_obj.get("source_pages") or []

    statement, alternatives, notes = parse_from_raw_block(raw_block, qnum)

    had_empty_alternatives = len(question_obj.get("alternatives") or []) == 0
    had_mixed_statement_in_alt = False
    old_alts = question_obj.get("alternatives") or []
    if old_alts and isinstance(old_alts, list) and old_alts and isinstance(old_alts[0], dict):
        had_mixed_statement_in_alt = _has_statement_mixed_in_alt_a(old_alts[0].get("text", ""))

    pages_txt = ", ".join(str(p) for p in source_pages) if source_pages else "?"

    needs_image_review = False
    for alt in alternatives:
        if alt["text"].startswith("OPÇÃO GRÁFICA"):
            alt["text"] = f"OPÇÃO GRÁFICA (ver página(s) {pages_txt})"
            needs_image_review = True

    if statement.startswith("ENUNCIADO INDISPONÍVEL"):
        statement = f"ENUNCIADO INDISPONÍVEL (ver página(s) {pages_txt})"
        needs_image_review = True

    fixed = {
        "question_number": qnum,
        "statement": statement,
        "alternatives": alternatives,
        "source_pages": source_pages,
        "raw_block": raw_block,
        "confidence": question_obj.get("confidence", 0.0),
    }

    meta = {
        "question_number": qnum,
        "had_empty_alternatives": had_empty_alternatives,
        "had_mixed_statement_in_alt": had_mixed_statement_in_alt,
        "needs_image_review": needs_image_review or ("needs_image_review" in notes),
        "notes": notes,
    }
    return fixed, meta


def validate_question(fixed_question_obj: Dict) -> List[str]:
    errors: List[str] = []
    if not isinstance(fixed_question_obj.get("question_number"), int):
        errors.append("question_number_not_int")

    statement = fixed_question_obj.get("statement")
    if not isinstance(statement, str) or not statement.strip():
        errors.append("empty_statement")

    alts = fixed_question_obj.get("alternatives")
    if not isinstance(alts, list) or len(alts) != 5:
        errors.append("alternatives_not_5")
        return errors

    expected = ["A", "B", "C", "D", "E"]
    labels = [a.get("label") for a in alts if isinstance(a, dict)]
    if labels != expected:
        errors.append("labels_not_A_to_E")

    for alt in alts:
        if not isinstance(alt, dict):
            errors.append("alternative_not_object")
            continue
        txt = alt.get("text")
        if not isinstance(txt, str) or not txt.strip():
            errors.append(f"empty_alternative_{alt.get('label', '?')}")

    return sorted(set(errors))


def build_report(
    original_data: Dict,
    fixed_data: Dict,
    metas: List[Dict],
    validation_errors: Dict[int, List[str]],
    output_report: Path,
) -> None:
    total = len(fixed_data["questions"])
    empty_alts = sum(1 for m in metas if m["had_empty_alternatives"])
    mixed_stmt = sum(1 for m in metas if m["had_mixed_statement_in_alt"])
    image_review = sum(1 for m in metas if m["needs_image_review"])
    remaining = sorted(validation_errors.keys())

    fixed_by_q = {q["question_number"]: q for q in fixed_data["questions"]}
    orig_by_q = {q["question_number"]: q for q in original_data["questions"]}

    sample_qs = [92, 93, 99]
    lines: List[str] = []
    lines.append("# Relatório de Correção - questions.fixed.json")
    lines.append("")
    lines.append("## Estatísticas")
    lines.append(f"- Total de questões corrigidas: {total}")
    lines.append(f"- Questões com alternatives vazias (origem): {empty_alts}")
    lines.append(f"- Questões com enunciado misturado em alternativa (origem): {mixed_stmt}")
    lines.append(f"- Questões com dependência de imagem/placeholders: {image_review}")
    lines.append(
        "- Questões com problemas remanescentes: "
        + (", ".join(map(str, remaining)) if remaining else "nenhuma")
    )
    lines.append("")

    lines.append("## Exemplos Antes/Depois")
    lines.append("")
    for qn in sample_qs:
        o = orig_by_q.get(qn)
        f = fixed_by_q.get(qn)
        if not o or not f:
            continue
        lines.append(f"### Questão {qn}")
        lines.append("- Antes (statement):")
        lines.append(f"  - {str(o.get('statement', '')).strip()}")
        lines.append("- Antes (alternativa A):")
        old_a = ""
        if o.get("alternatives"):
            old_a = str(o["alternatives"][0].get("text", "")).strip()
        lines.append(f"  - {old_a}")
        lines.append("- Depois (statement):")
        lines.append(f"  - {f.get('statement', '').strip()}")
        lines.append("- Depois (alternativa A):")
        lines.append(f"  - {f.get('alternatives', [])[0].get('text', '').strip()}")
        lines.append("")

    output_report.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    input_path = Path("/mnt/data/questions.json")
    output_json = Path("/mnt/data/questions.fixed.json")
    output_report = Path("/mnt/data/questions.fixed.report.md")
    output_errors = Path("/mnt/data/questions.fixed.errors.json")

    if not input_path.exists():
        raise FileNotFoundError(f"Input não encontrado: {input_path}")

    data = json.loads(input_path.read_text(encoding="utf-8"))
    questions = data.get("questions")
    if not isinstance(questions, list):
        raise ValueError("Formato inválido: campo 'questions' ausente ou inválido")

    fixed_questions: List[Dict] = []
    metas: List[Dict] = []
    validation_errors: Dict[int, List[str]] = {}

    for q in questions:
        fixed_q, meta = fix_question(q)
        errs = validate_question(fixed_q)
        if errs:
            validation_errors[fixed_q["question_number"]] = errs
        fixed_questions.append(fixed_q)
        metas.append(meta)

    fixed_questions.sort(key=lambda x: x["question_number"])

    fixed_data = {
        "file_name": data.get("file_name"),
        "processed_at": data.get("processed_at"),
        "total_pages": data.get("total_pages"),
        "total_questions": len(fixed_questions),
        "questions": fixed_questions,
    }

    if len(fixed_questions) != 90:
        raise RuntimeError(f"Total de questões inválido: {len(fixed_questions)} (esperado 90)")

    qnums = [q["question_number"] for q in fixed_questions]
    expected = list(range(91, 181))
    if qnums != expected:
        raise RuntimeError("Sequência de question_number inválida (esperado 91..180)")

    if validation_errors:
        output_errors.write_text(json.dumps(validation_errors, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        output_errors.write_text("{}\n", encoding="utf-8")

    output_json.write_text(json.dumps(fixed_data, ensure_ascii=False, indent=2), encoding="utf-8")
    build_report(data, fixed_data, metas, validation_errors, output_report)

    if validation_errors:
        raise RuntimeError(f"Validação falhou para {len(validation_errors)} questão(ões). Veja {output_errors}")


if __name__ == "__main__":
    main()
