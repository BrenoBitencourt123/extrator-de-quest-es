# enem_extractor

Pipeline robusto de extração de questões do ENEM a partir de PDFs oficiais.

## Estrutura de saída

```
out/
├── questions/
│   ├── enem2020_d2_q091.json
│   ├── enem2020_d2_q092.json
│   └── ...
├── assets/
│   ├── enem2020_d2_q091/
│   │   ├── question_block.png     ← preview completo do bloco
│   │   ├── stem_01.webp           ← imagem do enunciado
│   │   ├── A_01.webp              ← imagem da alternativa A
│   │   └── ...
│   └── ...
├── debug/
│   ├── enem2020_d2_q091_debug.png ← overlay com regiões destacadas
│   └── ...
└── manifest.json                  ← estatísticas gerais
```

## Instalação

```bash
pip install -r requirements_enem.txt
```

Para OCR (PDFs escaneados):
```bash
pip install pytesseract
# Ubuntu/Debian:
sudo apt install tesseract-ocr tesseract-ocr-por
```

## Uso (CLI)

```bash
python -m enem_extractor run \
  --pdf "./Enem 2020 dia 2.pdf" \
  --out "./out" \
  --year 2020 \
  --day 2 \
  --dpi 350
```

### Opções

| Flag | Descrição | Padrão |
|------|-----------|--------|
| `--pdf` | Caminho do PDF de entrada | (obrigatório) |
| `--out` | Diretório de saída | (obrigatório) |
| `--year` | Ano do ENEM | (obrigatório) |
| `--day` | Dia da prova (1 ou 2) | (obrigatório) |
| `--dpi` | DPI de renderização | 350 |
| `--no-debug` | Não salvar overlays | false |
| `--ocr` | Usar pytesseract como fallback | false |
| `--force-col-split` | Forçar x de divisão de colunas (px) | auto |
| `--verbose` | Log detalhado | false |

## Uso programático

```python
from enem_extractor.pipeline import run_pipeline

questions = run_pipeline(
    pdf_path="Enem 2020 dia 2.pdf",
    out_dir="./out",
    year=2020,
    day=2,
    dpi=350,
    save_debug=True,
)

for q in questions:
    print(q.question_id, q.validation["status"])
    print("Stem:", q.stem.text[:100])
    for letter, opt in q.options.items():
        print(f"  {letter}: {opt.text[:60]}")
```

## Formato do JSON de saída

```json
{
  "question_id": "enem2020_d2_q091",
  "stem": {
    "text": "Com base no texto...",
    "images": [
      {
        "path": "assets/enem2020_d2_q091/stem_01.webp",
        "bbox": { "page": 3, "col": 0, "x": 120, "y": 450, "w": 580, "h": 320 },
        "width": 580,
        "height": 320
      }
    ]
  },
  "options": {
    "A": { "text": "A primeira opção...", "images": [] },
    "B": { "text": "A segunda opção...", "images": [] },
    "C": { "text": "A terceira opção...", "images": [] },
    "D": { "text": "A quarta opção...", "images": [] },
    "E": { "text": "A quinta opção...", "images": [] }
  },
  "metadata": {
    "year": 2020,
    "exam_day": 2,
    "question_number": 91,
    "page_span": [3],
    "column_span": [0]
  },
  "debug": {
    "bboxes": {
      "stem": { "page": 3, "col": 0, "x": 80, "y": 320, "w": 640, "h": 800 },
      "options": {
        "A": { "page": 3, "col": 0, "x": 80, "y": 1120, "w": 640, "h": 120 },
        ...
      },
      "images": []
    },
    "source_pages": [3]
  },
  "validation": {
    "status": "ok",
    "issues": []
  }
}
```

## Manifest (manifest.json)

```json
{
  "pdf": "Enem 2020 dia 2.pdf",
  "year": 2020,
  "exam_day": 2,
  "total_questions": 45,
  "status": {
    "ok": 40,
    "needs_review": 4,
    "broken": 1
  },
  "top_issues": [
    ["missing_options", 2],
    ["orphan_image", 2],
    ["incomplete_options", 1]
  ],
  "questions": [...]
}
```

## Testes

```bash
# Testes unitários (sem PDF)
pytest tests/test_enem_pipeline.py -v

# Testes de integração (com PDF real)
pytest tests/test_enem_pipeline.py \
  --pdf "./Enem 2020 dia 2.pdf" \
  -v
```

## Arquitetura do pipeline

```
A. render.py     → PDF → imagens numpy (RGB) + text_dict + embedded_images
B. columns.py    → detecta divisão de colunas por posição de texto
C. anchors.py    → encontra "Questão N" → lista de Anchors ordenados
D. segment.py    → âncoras → QuestionBlocks (com segmentos multi-col/página)
E. options.py    → localiza A/B/C/D/E com regra anti-bug de consistência
F. images.py     → detecta imagens (PDF + OpenCV), atribui a stem/alternativas
G. ocr.py        → texto via PyMuPDF (fallback: pytesseract)
H. validate.py   → valida questão (stem, 5 opções, sem vazamento, sem órfãos)
I. export.py     → JSON + assets WebP + debug PNG + manifest.json
```

## Regra anti-bug principal

**Nunca classificar "A" como alternativa sem consistência:**

O sistema exige pelo menos **A, B, C** em posições verticais crescentes e
com alinhamento x consistente antes de aceitar os marcadores como alternativas.

Um texto que começa com "A tabela abaixo..." **não** é a alternativa A.

## Limitações conhecidas

- PDFs escaneados requerem `--ocr` e instalação do Tesseract.
- Questões que cruzam mais de 2 colunas/páginas podem ter `needs_review`.
- Tabelas sem bordas visuais são detectadas como texto, não como imagem.
- Fórmulas matemáticas podem ser fragmentadas no texto extraído.
