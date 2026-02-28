# enem-extractor

MVP em Streamlit para:
- upload de PDF do ENEM;
- leitura completa de texto nativo por pagina;
- separacao heuristica de questoes;
- extracao de imagens por questao;
- download de `TXT`, `JSON` e `ZIP` de imagens.

## Requisitos
- Python 3.11+

## Instalacao
```bash
pip install -r requirements.txt
```

## Executar app
```bash
streamlit run app.py
```

## Analisar um PDF e salvar artefatos
```bash
python scripts/analyze_pdf.py "C:\\caminho\\arquivo.pdf" --output-dir outputs\\nome_da_analise
```

## Rodar testes
```bash
pytest -q
```

## Ajustar precisao dos recortes (imagens)
Voce pode calibrar o extrator sem alterar codigo, via variaveis de ambiente:

```bash
# Sensibilidade de agrupamento
IMGEX_CLUSTER_PADDING=5
IMGEX_MIN_CLUSTER_AREA=1200
IMGEX_MIN_CLUSTER_SIDE=14

# Render/autocrop
IMGEX_RENDER_SCALE=2.5
IMGEX_AUTOCROP_THRESHOLD=235
IMGEX_RENDER_MARGIN=2

# Inclusao de labels curtos (ex: "Bateria", "0,5 A")
IMGEX_FIGURE_TEXT_MAX_CHARS=40
IMGEX_FIGURE_TEXT_MAX_DIST=36
```

## Gerar imagens de referencia (debug visual)
Para entender por que um recorte entrou/saiu, gere overlays de debug:

```bash
IMGEX_DEBUG_DIR=outputs/debug-crops
IMGEX_DEBUG_MAX_PAGES=15
```

Ao processar o PDF, o diretorio tera:
- `page_XXX_raw.png`: pagina renderizada;
- `page_XXX_overlay.png`: retangulos detectados (raster/vetor/texto + clusters finais);
- `page_XXX_summary.json`: contagens e parametros usados.

Fluxo recomendado:
1. Rode com `IMGEX_DEBUG_DIR`.
2. Abra `overlay` e compare com os recortes finais.
3. Ajuste 1-2 parametros por vez (ex: `MIN_CLUSTER_AREA`, `FIGURE_TEXT_MAX_DIST`).
4. Rode novamente e compare.

## Calibrar com imagens corretas (gabarito)
Se voce ja tem recortes corretos, use-os como referencia para achar os melhores parametros:

1. Coloque os arquivos em uma pasta com nomes:
`questao 93.png`, `questao 93_2.png`, `questao 104.png`, etc.

2. Rode:
```bash
python scripts/calibrate_crops.py "C:\\caminho\\prova.pdf" "C:\\caminho\\refs"
```

O script testa combinacoes de parametros e imprime:
- top combinacoes por score de similaridade;
- bloco pronto para colar no `.env`.

## Snapshot Review UI (Next.js)
MVP full-stack para revisar bboxes manualmente e gerar snapshots finais.

### 1) Setup
```bash
cd web
npm install
cp .env.example .env.local
```

Preencha no `web/.env.local`:
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`

### 2) Executar
```bash
cd web
npm run dev
```

Abra:
- `http://localhost:3000/admin/snapshots`

### 3) Fluxo da tela
- Fila de tarefas com busca por `questionNumber` e filtro por status.
- Editor com preview da página e ajuste de recorte (`react-easy-crop`).
- Ações: navegar sugestões, reset, marcar `needs_review`, confirmar upload.
- Persistência local no navegador: chave `snapshot-review:tasks:v1`.

### 4) Endpoints do MVP
- `GET /api/pdf-page-render?pdfId=...&page=...&dpi=150`
- `POST /api/snapshot`

### Limitações atuais (TODO)
- Render de página ainda usa fonte local/mock (`outputs/.../images`) em vez de render real do PDF em 300dpi.
- Rota `/admin/snapshots` sem autenticação no MVP (apenas ambiente interno).
- Persistência em `localStorage`; migrar para tabelas Supabase (`snapshot_tasks` e `snapshot_results`).

## Pipeline multi-etapas (API v2)
O backend `server.py` agora suporta:
- entrada `pdf` e `screenshot` (`source_type=pdf|screenshot|auto`);
- validação automática por questão (`validation_errors`, `confidence_score`);
- reprocessamento de baixa confiança (`POST /api/reprocess-low-confidence`);
- fila de revisão obrigatória (`GET /api/review-queue`, `POST /api/review/decision`);
- exportação controlada (somente questões `approved/fixed`):
  - `GET /api/jobs/{job_id}/export/json`
  - `GET /api/jobs/{job_id}/export/atlas`
