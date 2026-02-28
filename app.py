from __future__ import annotations

import io
import os
from typing import Any

from dotenv import load_dotenv
from PIL import Image
import streamlit as st
from streamlit_cropper import st_cropper

load_dotenv()

from src.exporters import pages_to_txt, payload_to_json
from src.image_extractor import build_question_image_zip, extract_question_images
from src.pdf_reader import read_pdf_pages
from src.question_parser import extract_questions
from src.schemas import QuestionsPayload

ALTERNATIVE_LETTERS = ["A", "B", "C", "D", "E"]


def _normalize_image_meta(meta: dict[str, Any] | None, source_qn: int) -> dict[str, Any]:
    if not meta:
        return {
            "target_qn": source_qn,
            "is_alternative": False,
            "alternative_letter": None,
        }

    target_qn = meta.get("target_qn", source_qn)
    try:
        target_qn = int(target_qn)
    except (TypeError, ValueError):
        target_qn = source_qn

    if target_qn <= 0:
        target_qn = source_qn

    is_alternative = bool(meta.get("is_alternative", False))
    alternative_letter = meta.get("alternative_letter")
    if alternative_letter not in ALTERNATIVE_LETTERS:
        alternative_letter = None
    if not is_alternative:
        alternative_letter = None

    return {
        "target_qn": target_qn,
        "is_alternative": is_alternative,
        "alternative_letter": alternative_letter,
    }


def _get_image_meta(source_qn: int, source_idx: int) -> dict[str, Any]:
    image_meta: dict[tuple[int, int], dict[str, Any]] = st.session_state.get("image_meta", {})
    return _normalize_image_meta(image_meta.get((source_qn, source_idx)), source_qn)


st.set_page_config(
    page_title="Atlas Studio",
    page_icon="🎯",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─── CSS global ───────────────────────────────────────────────────────────────
st.markdown("""
<style>
/* ── Scrollbar ── */
::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-track { background: #0F172A; }
::-webkit-scrollbar-thumb { background: #334155; border-radius: 3px; }
::-webkit-scrollbar-thumb:hover { background: #6366F1; }

/* ── Esconder toolbar padrão do Streamlit ── */
header[data-testid="stHeader"] { display: none !important; }
#MainMenu { visibility: hidden !important; }
footer { visibility: hidden !important; }

/* ── Padding do topo (sem toolbar por cima) ── */
.block-container { padding-top: 2rem !important; }

/* ── Métricas — card com borda ── */
[data-testid="stMetric"],
[data-testid="metric-container"] {
    background: #1E293B;
    border: 1px solid #334155;
    border-radius: 12px;
    padding: 16px 20px !important;
}
[data-testid="stMetricValue"] { font-size: 1.8rem !important; font-weight: 700; }
[data-testid="stMetricLabel"] { color: #64748B !important; font-size: 0.78rem !important; }

/* ── Dataframe ── */
[data-testid="stDataFrame"] { border: 1px solid #334155; border-radius: 10px; overflow: hidden; }

/* ── Divider ── */
hr { border-color: #1E293B !important; margin: 1.5rem 0 !important; }

/* ── Expander ── */
[data-testid="stExpander"] {
    border: 1px solid #1E293B !important;
    border-radius: 10px !important;
    background: #1E293B;
}

/* ── File uploader ── */
[data-testid="stFileUploader"] {
    border: 2px dashed #334155 !important;
    border-radius: 12px !important;
    background: #1E293B !important;
    transition: border-color 0.2s;
}
[data-testid="stFileUploader"]:hover { border-color: #6366F1 !important; }

/* ── Botões secundários ── */
button[kind="secondary"] {
    border: 1px solid #334155 !important;
    background: #1E293B !important;
    color: #94A3B8 !important;
    border-radius: 8px !important;
}
button[kind="secondary"]:hover {
    border-color: #6366F1 !important;
    color: #F1F5F9 !important;
}

/* ── Botão primário ── */
button[kind="primary"] {
    background: #6366F1 !important;
    border: none !important;
    border-radius: 8px !important;
    font-weight: 600 !important;
}
button[kind="primary"]:hover { background: #4F46E5 !important; }

/* ── Sidebar ── */
[data-testid="stSidebar"] {
    border-right: 1px solid #1E293B;
    background: #0B1120 !important;
}
[data-testid="stSidebar"] .block-container { padding-top: 1rem !important; }

/* ── Card de imagem ── */
.img-card {
    background: #1E293B;
    border: 1px solid #334155;
    border-radius: 12px;
    padding: 10px;
    margin-bottom: 12px;
}

/* ── Badge ── */
.badge {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 9999px;
    font-size: 11px;
    font-weight: 500;
    line-height: 1.6;
}
.badge-edited { background: #1E3A5F; color: #818CF8; border: 1px solid #334155; }
.badge-alt { background: #1E3A2A; color: #34D399; border: 1px solid #334155; }
.badge-target { background: #2A1E3A; color: #A78BFA; border: 1px solid #334155; }

/* ── Section label ── */
.section-label {
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.08em;
    color: #64748B;
    text-transform: uppercase;
    margin-bottom: 12px;
}

/* ── Upload card ── */
.upload-card {
    background: #0D1F38;
    border: 1px solid #6366F1;
    border-radius: 12px;
    padding: 20px 24px;
    margin: 16px 0;
}
.upload-card-title {
    font-weight: 600;
    color: #818CF8;
    font-size: 14px;
    margin-bottom: 4px;
}
</style>
""", unsafe_allow_html=True)

# ─── Header / Branding ────────────────────────────────────────────────────────
st.markdown("""
<div style="
  display: flex; align-items: center; gap: 14px;
  padding: 8px 0 20px 0;
  border-bottom: 1px solid #1E293B;
  margin-bottom: 28px;
">
  <div style="
    width: 42px; height: 42px;
    background: linear-gradient(135deg, #6366F1 0%, #8B5CF6 100%);
    border-radius: 11px;
    display: flex; align-items: center; justify-content: center;
    font-size: 20px; font-weight: 800; color: white;
    box-shadow: 0 4px 14px rgba(99,102,241,0.4);
    flex-shrink: 0;
  ">A</div>
  <div>
    <div style="font-size: 19px; font-weight: 700; color: #F1F5F9; line-height: 1.2;">
      Atlas Studio
    </div>
    <div style="font-size: 12px; color: #475569; margin-top: 1px;">
      Extração e revisão de questões do ENEM
    </div>
  </div>
</div>
""", unsafe_allow_html=True)

# ─── Sidebar ──────────────────────────────────────────────────────────────────
_anthropic_key = os.getenv("ANTHROPIC_API_KEY", "")
_supabase_url = os.getenv("SUPABASE_URL", "")
_service_key = os.getenv("SUPABASE_SERVICE_KEY", "")
_supabase_ok = bool(_supabase_url and _service_key)

with st.sidebar:
    st.markdown("""
    <div style="padding: 4px 0 16px 0;">
      <div style="font-size:13px; font-weight:600; color:#818CF8; letter-spacing:0.05em;">
        CONFIGURAÇÕES
      </div>
    </div>
    """, unsafe_allow_html=True)

    corrigir_json_com_ia = st.checkbox(
        "Corrigir questões com IA",
        value=bool(_anthropic_key),
        disabled=not bool(_anthropic_key),
        help=(
            "Usa Claude Haiku Vision para corrigir statement e alternativas. "
            "Requer ANTHROPIC_API_KEY no ambiente."
            if not _anthropic_key
            else "Usa Claude Haiku Vision para corrigir statement e alternativas de cada questão."
        ),
    )

    st.markdown("<div style='margin-top:24px;'></div>", unsafe_allow_html=True)
    st.markdown("""
    <div style="font-size:13px; font-weight:600; color:#818CF8; letter-spacing:0.05em; margin-bottom:12px;">
      SUPABASE
    </div>
    """, unsafe_allow_html=True)

    if _supabase_ok:
        st.markdown("""
        <div style="display:flex;align-items:center;gap:6px;margin-bottom:12px;">
          <div style="width:7px;height:7px;background:#10B981;border-radius:50%;"></div>
          <span style="color:#10B981;font-size:13px;">Credenciais configuradas</span>
        </div>
        """, unsafe_allow_html=True)
    else:
        st.markdown("""
        <div style="display:flex;align-items:center;gap:6px;margin-bottom:12px;">
          <div style="width:7px;height:7px;background:#F59E0B;border-radius:50%;"></div>
          <span style="color:#94A3B8;font-size:12px;">SUPABASE_URL / SERVICE_KEY ausentes</span>
        </div>
        """, unsafe_allow_html=True)

    exam_id_input = st.text_input(
        "exam_id",
        value="",
        placeholder="enem-2023-dia1",
        help="Identificador único da prova. Prefixo no Storage.",
    )

# ─── Inicializar session_state ────────────────────────────────────────────────
if "custom_images" not in st.session_state:
    st.session_state["custom_images"]: dict[tuple[int, int], bytes] = {}
if "image_meta" not in st.session_state:
    st.session_state["image_meta"]: dict[tuple[int, int], dict[str, Any]] = {}

# ─── Upload do PDF ────────────────────────────────────────────────────────────
uploaded_file = st.file_uploader(
    "Selecione o PDF da prova",
    type=["pdf"],
    help="Arraste ou clique para selecionar o arquivo PDF do ENEM.",
)

# Limpar resultado anterior se novo arquivo foi carregado
if uploaded_file is not None:
    prev_name = st.session_state.get("_uploaded_name")
    if prev_name != uploaded_file.name:
        st.session_state.pop("result", None)
        st.session_state.pop("aprovadas", None)
        st.session_state["custom_images"] = {}
        st.session_state["image_meta"] = {}
        st.session_state["_uploaded_name"] = uploaded_file.name

# ─── Botão de processamento ───────────────────────────────────────────────────
if uploaded_file and st.button("Processar PDF", type="primary", use_container_width=False):
    file_bytes = uploaded_file.getvalue()
    progress = st.progress(0, text="Iniciando...")

    try:
        progress.progress(20, text="Lendo PDF página por página...")
        pages = read_pdf_pages(file_bytes)

        progress.progress(50, text="Separando questões com heurísticas...")
        questions = extract_questions(pages)

        progress.progress(70, text="Extraindo imagens por questão...")
        allowed_questions = {
            q.question_number for q in questions if q.question_number is not None
        }
        images_by_question = extract_question_images(
            file_bytes=file_bytes,
            allowed_questions=allowed_questions,
        )

        if corrigir_json_com_ia and _anthropic_key:
            progress.progress(78, text="Corrigindo questões com Claude Vision...")
            from src.question_corrector import correct_questions_with_ai
            questions = correct_questions_with_ai(questions, file_bytes, _anthropic_key)

        progress.progress(85, text="Gerando artefatos de saída...")
        payload = QuestionsPayload.create(
            file_name=uploaded_file.name,
            total_pages=len(pages),
            questions=questions,
        )
        txt_output = pages_to_txt(pages)
        json_output = payload_to_json(payload)
        image_zip = build_question_image_zip(images_by_question)

        progress.progress(100, text="Processamento concluído.")
    except ValueError as exc:
        st.error(f"Erro de leitura: {exc}")
        st.stop()
    except Exception as exc:  # pragma: no cover
        st.error(f"Falha inesperada no processamento: {exc}")
        st.stop()

    st.session_state["pdf_bytes"] = file_bytes
    st.session_state["result"] = {
        "pages": pages,
        "questions": questions,
        "images_by_question": images_by_question,
        "payload": payload,
        "txt_output": txt_output,
        "json_output": json_output,
        "image_zip": image_zip,
        "file_name": uploaded_file.name,
        "qn_to_pages": {
            q.question_number: q.source_pages
            for q in questions
            if q.question_number is not None
        },
    }
    st.session_state["aprovadas"] = {
        (qn, idx): True
        for qn, imgs in images_by_question.items()
        for idx in range(len(imgs))
    }
    st.session_state["custom_images"] = {}
    st.session_state["image_meta"] = {}

# ─── Modal de edição de recorte ───────────────────────────────────────────────
@st.dialog("Editor de recorte", width="large")
def _crop_editor_modal(qn: int, idx: int) -> None:
    import fitz as _fitz

    result = st.session_state.get("result", {})
    images_by_question = result.get("images_by_question", {})
    raw_bytes_list = images_by_question.get(qn, [])

    n_imgs = len(raw_bytes_list)
    st.markdown(
        f'<div style="font-size:17px;font-weight:700;color:#F1F5F9;margin-bottom:12px;">'
        f'Questão {qn:03d}{f" — img {idx + 1}" if n_imgs > 1 else ""}</div>',
        unsafe_allow_html=True,
    )

    qn_to_pages = result.get("qn_to_pages", {})
    source_pages = qn_to_pages.get(qn, [1])

    page_num = source_pages[0]
    if len(source_pages) > 1:
        page_num = st.radio(
            "Página do PDF",
            options=source_pages,
            format_func=lambda p: f"Página {p}",
            horizontal=True,
        )

    _pdf_bytes = st.session_state.get("pdf_bytes", b"")
    _pdf_doc = _fitz.open(stream=_pdf_bytes, filetype="pdf")
    _page = _pdf_doc[page_num - 1]
    _pix = _page.get_pixmap(matrix=_fitz.Matrix(2, 2))
    _page_png = _pix.tobytes("png")
    _pdf_doc.close()

    pil_page = Image.open(io.BytesIO(_page_png))
    st.caption(f"Página {page_num} completa — arraste as alças para selecionar a região.")
    cropped_pil = st_cropper(
        pil_page,
        realtime_update=True,
        box_color="#6366F1",
        aspect_ratio=None,
        return_type="image",
    )

    current_meta = _get_image_meta(qn, idx)
    target_qn = st.number_input(
        "Questão destino",
        min_value=1,
        value=int(current_meta["target_qn"]),
        step=1,
        key=f"target_qn_{qn}_{idx}",
        help="Reclassifica a imagem para outra questão.",
    )
    is_alternative = st.checkbox(
        "Imagem de alternativa",
        value=bool(current_meta["is_alternative"]),
        key=f"is_alt_{qn}_{idx}",
    )
    alt_default = current_meta["alternative_letter"] or "A"
    alternative_letter = st.selectbox(
        "Alternativa (A-E)",
        options=ALTERNATIVE_LETTERS,
        index=ALTERNATIVE_LETTERS.index(alt_default),
        disabled=not is_alternative,
        key=f"alt_letter_{qn}_{idx}",
    )

    col_save, col_cancel, col_reset = st.columns([1, 1, 1])
    with col_save:
        if st.button("Salvar recorte", type="primary", use_container_width=True):
            buf = io.BytesIO()
            cropped_pil.save(buf, format="PNG")
            st.session_state["custom_images"][(qn, idx)] = buf.getvalue()
            st.session_state["image_meta"][(qn, idx)] = _normalize_image_meta(
                {
                    "target_qn": int(target_qn),
                    "is_alternative": is_alternative,
                    "alternative_letter": alternative_letter if is_alternative else None,
                },
                qn,
            )
            st.rerun()
    with col_cancel:
        if st.button("Cancelar", use_container_width=True):
            st.rerun()
    with col_reset:
        if st.button("Redefinir original", use_container_width=True):
            st.session_state["custom_images"].pop((qn, idx), None)
            st.session_state["image_meta"].pop((qn, idx), None)
            st.rerun()


# ─── Resultados ───────────────────────────────────────────────────────────────
result = st.session_state.get("result")

if result is None and uploaded_file is None:
    st.markdown("""
    <div style="
      text-align: center; padding: 60px 20px; color: #334155;
      border: 2px dashed #1E293B; border-radius: 16px; margin-top: 16px;
    ">
      <div style="font-size: 40px; margin-bottom: 12px;">📄</div>
      <div style="font-size: 16px; font-weight: 500; color: #475569;">
        Faça upload de um PDF para começar
      </div>
      <div style="font-size: 13px; color: #334155; margin-top: 6px;">
        Questões, alternativas e imagens serão extraídas automaticamente
      </div>
    </div>
    """, unsafe_allow_html=True)

if result is not None:
    pages = result["pages"]
    questions = result["questions"]
    images_by_question = result["images_by_question"]
    payload = result["payload"]
    txt_output = result["txt_output"]
    json_output = result["json_output"]
    image_zip = result["image_zip"]

    total_chars = sum(page.char_count for page in pages)
    pages_with_text = sum(1 for page in pages if page.char_count > 0)
    total_images = sum(len(items) for items in images_by_question.values())
    total_completas = sum(
        1 for q in questions if len(q.alternatives) == 5
    )

    # ── Métricas ──
    st.markdown("<div class='section-label'>Resumo da extração</div>", unsafe_allow_html=True)
    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Páginas", len(pages))
    col2.metric("Questões", len(questions))
    col3.metric("Completas", total_completas, help="Questões com 5 alternativas A-E")
    col4.metric("Imagens", total_images)
    col5.metric("Caracteres", f"{total_chars:,}".replace(",", "."))

    if pages_with_text == 0:
        st.warning("Texto nativo não encontrado. Este app não usa OCR.")

    # ── Tabela de questões ──
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("<div class='section-label'>Questões extraídas</div>", unsafe_allow_html=True)
    if questions:
        preview_rows = []
        for question in questions:
            qn = question.question_number
            n_alts = len(question.alternatives)
            status = "✓" if n_alts == 5 else ("⚠" if n_alts > 0 else "○")
            preview_rows.append(
                {
                    "status": status,
                    "questão": qn,
                    "páginas": ",".join(str(p) for p in question.source_pages),
                    "alternativas": n_alts,
                    "imagens": len(images_by_question.get(qn or -1, [])),
                    "confiança": question.confidence,
                }
            )
        st.dataframe(preview_rows, use_container_width=True, hide_index=True)
    else:
        st.warning("Nenhuma questão foi detectada.")

    # ── Galeria de revisão ──
    if images_by_question:
        st.markdown("<br>", unsafe_allow_html=True)
        st.markdown("""
        <div style="display:flex; align-items:baseline; gap:10px; margin-bottom:6px;">
          <div class='section-label' style='margin-bottom:0;'>Revisão de imagens</div>
          <div style="font-size:12px; color:#475569;">
            Marque ✓ para incluir no upload · clique Editar para reajustar o recorte
          </div>
        </div>
        """, unsafe_allow_html=True)

        aprovadas: dict[tuple[int, int], bool] = st.session_state.get("aprovadas", {})
        custom_images: dict[tuple[int, int], bytes] = st.session_state["custom_images"]
        image_meta: dict[tuple[int, int], dict[str, Any]] = st.session_state.get("image_meta", {})

        all_images: list[tuple[int, int, bytes]] = []
        for qn in sorted(images_by_question.keys()):
            for idx, (_ext, img_bytes) in enumerate(images_by_question[qn]):
                all_images.append((qn, idx, img_bytes))

        COLS = 4
        for row_start in range(0, len(all_images), COLS):
            cols = st.columns(COLS, gap="small")
            for col_i, (qn, idx, img_bytes) in enumerate(all_images[row_start:row_start + COLS]):
                with cols[col_i]:
                    display_bytes = custom_images.get((qn, idx), img_bytes)
                    is_edited = (qn, idx) in custom_images
                    meta = _normalize_image_meta(image_meta.get((qn, idx)), qn)

                    n_imgs = len(images_by_question[qn])
                    num_label = f"Q{qn:03d}" + (f" · {idx + 1}" if n_imgs > 1 else "")

                    badges: list[str] = []
                    if is_edited:
                        badges.append('<span class="badge badge-edited">editada</span>')
                    if meta["target_qn"] != qn:
                        badges.append(f'<span class="badge badge-target">Q{int(meta["target_qn"]):03d}</span>')
                    if meta["is_alternative"] and meta["alternative_letter"]:
                        badges.append(
                            f'<span class="badge badge-alt">alt {meta["alternative_letter"]}</span>'
                        )
                    badge = " ".join(badges)
                    card_class = "img-card"
                    st.markdown(f'<div class="{card_class}">', unsafe_allow_html=True)
                    st.markdown(
                        f'<div style="font-size:12px;font-weight:600;color:#94A3B8;margin-bottom:6px;">'
                        f'{num_label} {badge}</div>',
                        unsafe_allow_html=True,
                    )
                    st.image(display_bytes, use_container_width=True)
                    st.markdown("</div>", unsafe_allow_html=True)

                    btn_col, chk_col = st.columns([1, 1])
                    with chk_col:
                        checked = st.checkbox(
                            "Aprovar",
                            value=aprovadas.get((qn, idx), True),
                            key=f"img_{qn}_{idx}",
                        )
                        aprovadas[(qn, idx)] = checked
                    with btn_col:
                        if st.button("Editar", key=f"edit_btn_{qn}_{idx}", use_container_width=True):
                            _crop_editor_modal(qn, idx)

        st.session_state["aprovadas"] = aprovadas

        # ── Upload para Supabase ───────────────────────────────────────────────
        st.markdown("<br>", unsafe_allow_html=True)
        total_aprovadas = sum(1 for v in aprovadas.values() if v)
        total_editadas = len(custom_images)

        st.markdown(f"""
        <div class="upload-card">
          <div class="upload-card-title">Upload para Supabase</div>
          <div style="font-size:13px; color:#64748B; margin-bottom:12px;">
            <b style="color:#F1F5F9;">{total_aprovadas}</b> de
            <b style="color:#F1F5F9;">{len(all_images)}</b> imagens selecionadas
            {f'&nbsp;·&nbsp;<b style="color:#818CF8;">{total_editadas}</b> editadas manualmente' if total_editadas else ''}
          </div>
        """, unsafe_allow_html=True)

        if not _supabase_ok:
            st.warning("Configure SUPABASE_URL e SUPABASE_SERVICE_KEY no .env.")
        elif not exam_id_input.strip():
            st.warning("Preencha o **exam_id** na barra lateral.")

        st.markdown("</div>", unsafe_allow_html=True)

        upload_disabled = not _supabase_ok or not exam_id_input.strip()
        if st.button(
            "Fazer upload para Supabase",
            type="primary",
            disabled=upload_disabled,
        ):
            from src.supabase_uploader import SupabaseUploader

            uploader = SupabaseUploader(_supabase_url, _service_key)
            exam_id = exam_id_input.strip()
            upload_items: list[dict[str, Any]] = []
            for qn, idx, img_bytes in all_images:
                if not aprovadas.get((qn, idx), False):
                    continue
                meta = _get_image_meta(qn, idx)
                upload_items.append(
                    {
                        "source_qn": qn,
                        "source_idx": idx,
                        "target_qn": int(meta["target_qn"]),
                        "is_alternative": bool(meta["is_alternative"]),
                        "alternative_letter": meta["alternative_letter"],
                        "image_bytes": custom_images.get((qn, idx), img_bytes),
                    }
                )

            upload_groups: dict[int, list[dict[str, Any]]] = {}
            for item in upload_items:
                target_qn = int(item["target_qn"])
                upload_groups.setdefault(target_qn, []).append(item)

            queue: list[dict[str, Any]] = []
            for target_qn in sorted(upload_groups):
                grouped = sorted(
                    upload_groups[target_qn],
                    key=lambda item: (int(item["source_qn"]), int(item["source_idx"])),
                )
                for target_img_index, item in enumerate(grouped, start=1):
                    queue.append({**item, "target_img_index": target_img_index})

            if not queue:
                st.warning("Nenhuma imagem aprovada para upload.")
                st.stop()

            upload_progress = st.progress(0, text="Enviando imagens...")
            urls: list[dict[str, Any]] = []
            erros: list[str] = []

            for i, item in enumerate(queue):
                source_qn = int(item["source_qn"])
                source_idx = int(item["source_idx"])
                target_qn = int(item["target_qn"])
                target_img_index = int(item["target_img_index"])
                final_bytes = item["image_bytes"]
                alt_suffix = (
                    f" · alt {item['alternative_letter']}"
                    if item["is_alternative"] and item["alternative_letter"]
                    else ""
                )
                try:
                    url = uploader.upload_image(target_qn, target_img_index, final_bytes, exam_id=exam_id)
                    urls.append(
                        {
                            "source_qn": source_qn,
                            "source_idx": source_idx,
                            "target_qn": target_qn,
                            "target_img_index": target_img_index,
                            "is_alternative": item["is_alternative"],
                            "alternative_letter": item["alternative_letter"],
                            "url": url,
                        }
                    )
                except Exception as exc:
                    erros.append(
                        f"Q{source_qn:03d} | {source_idx + 1} -> "
                        f"Q{target_qn:03d} img {target_img_index}{alt_suffix}: {exc}"
                    )
                upload_progress.progress(
                    (i + 1) / len(queue),
                    text=f"Enviando {i + 1}/{len(queue)}...",
                )

            if urls:
                st.success(f"✓ {len(urls)} imagens enviadas para o Supabase.")
                with st.expander("Ver URLs"):
                    for item in urls:
                        source_qn = int(item["source_qn"])
                        source_idx = int(item["source_idx"])
                        target_qn = int(item["target_qn"])
                        target_img_index = int(item["target_img_index"])
                        url = str(item["url"])
                        alt_suffix = (
                            f" | alt {item['alternative_letter']}"
                            if item["is_alternative"] and item["alternative_letter"]
                            else ""
                        )
                        st.caption(
                            f"Q{source_qn:03d} | {source_idx + 1} -> "
                            f"Q{target_qn:03d} img {target_img_index}{alt_suffix}: {url}"
                        )
            if erros:
                st.error(f"{len(erros)} erros:")
                for msg in erros:
                    st.caption(msg)

    # ── Downloads ──────────────────────────────────────────────────────────────
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("<div class='section-label'>Downloads</div>", unsafe_allow_html=True)
    col_txt, col_json, col_zip, _ = st.columns([1, 1, 1, 1])
    col_txt.download_button(
        label="TXT",
        data=txt_output,
        file_name="extracted_text.txt",
        mime="text/plain",
        use_container_width=True,
    )
    col_json.download_button(
        label="JSON",
        data=json_output,
        file_name="questions.json",
        mime="application/json",
        use_container_width=True,
    )
    col_zip.download_button(
        label="Imagens (ZIP)",
        data=image_zip,
        file_name="question_images.zip",
        mime="application/zip",
        use_container_width=True,
    )

    # ── Texto por página ────────────────────────────────────────────────────────
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("<div class='section-label'>Texto extraído por página</div>", unsafe_allow_html=True)
    for page in pages:
        title = f"Página {page.page_number}  ·  {page.char_count} chars"
        with st.expander(title, expanded=False):
            if page.text:
                st.text(page.text)
            else:
                st.caption("Página sem texto detectado.")

