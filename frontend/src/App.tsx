import { useState } from 'react'
import { DropZone } from '@/components/DropZone'
import { MetricsGrid } from '@/components/MetricsGrid'
import { QuestionsTable } from '@/components/QuestionsTable'
import { ImageGallery } from '@/components/ImageGallery'
import { SupabaseUploadCard } from '@/components/SupabaseUploadCard'
import { Button } from '@/components/ui/button'
import { Progress } from '@/components/ui/progress'
import { Label } from '@/components/ui/label'
import { Input } from '@/components/ui/input'
import { baixarZip, detectImagePosition, downloadBlob, processarPdf } from '@/lib/api'
import type { ExtraImage, ProcessResult, UploadImageItem, UploadResult } from '@/types'

type AlternativeLetter = 'A' | 'B' | 'C' | 'D' | 'E'

export default function App() {
  const [pdfFile, setPdfFile] = useState<File | null>(null)
  const [answerKeyFile, setAnswerKeyFile] = useState<File | null>(null)
  const [result, setResult] = useState<ProcessResult | null>(null)
  const [approvedImages, setApprovedImages] = useState<Record<string, boolean>>({})
  const [customImages, setCustomImages] = useState<Record<string, string>>({})
  const [reassignments, setReassignments] = useState<Record<string, number>>({})
  const [alternativeMeta, setAlternativeMeta] = useState<
    Record<string, { isAlternative: boolean; alternativeLetter: AlternativeLetter | null }>
  >({})
  const [extraImages, setExtraImages] = useState<ExtraImage[]>([])
  const [foreignLanguageMeta, setForeignLanguageMeta] = useState<Record<number, 'ingles' | 'espanhol'>>({})
  const [uploadResult, setUploadResult] = useState<UploadResult | null>(null)

  const [processing, setProcessing] = useState(false)
  const [downloadingAtlas, setDownloadingAtlas] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [progressText, setProgressText] = useState('')
  const [year, setYear] = useState('')
  const [day, setDay] = useState('')

  function handleFile(file: File) {
    setPdfFile(file)
    setAnswerKeyFile(null)
    setResult(null)
    setApprovedImages({})
    setCustomImages({})
    setReassignments({})
    setAlternativeMeta({})
    setExtraImages([])
    setError(null)
  }

  function handleAnswerKeyFile(file: File | null) {
    setAnswerKeyFile(file)
  }

  async function handleProcess() {
    if (!pdfFile) return
    setProcessing(true)
    setError(null)
    setProgressText('Enviando PDF e processando...')

    try {
      const res = await processarPdf(pdfFile, {
        fixWithAi: true,
        year: year ? Number(year) : undefined,
        day: day ? Number(day) : undefined,
        answerKeyFile: answerKeyFile ?? undefined,
      })

      const initialApproved: Record<string, boolean> = {}
      for (const qnStr of Object.keys(res.images_by_question)) {
        res.images_by_question[qnStr].forEach((_, idx) => {
          initialApproved[`${qnStr}_${idx}`] = true
        })
      }

      setResult(res)
      setApprovedImages(initialApproved)
      setCustomImages({})
      setReassignments({})
      setAlternativeMeta({})
      setExtraImages([])
      setForeignLanguageMeta({})
      setUploadResult(null)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Erro inesperado')
    } finally {
      setProcessing(false)
      setProgressText('')
    }
  }

  function handleToggleApprove(key: string, approved: boolean) {
    setApprovedImages((prev) => ({ ...prev, [key]: approved }))
  }

  function handleSaveCustomWithQn(
    originalKey: string,
    base64: string,
    newQn: number,
    isAlternative: boolean,
    alternativeLetter: AlternativeLetter | null,
  ) {
    const originalQn = Number(originalKey.split('_')[0])
    setCustomImages((prev) => ({ ...prev, [originalKey]: base64 }))
    if (newQn !== originalQn) {
      setReassignments((prev) => ({ ...prev, [originalKey]: newQn }))
    } else {
      setReassignments((prev) => {
        const next = { ...prev }
        delete next[originalKey]
        return next
      })
    }

    setAlternativeMeta((prev) => ({
      ...prev,
      [originalKey]: {
        isAlternative,
        alternativeLetter: isAlternative ? alternativeLetter : null,
      },
    }))
  }

  function handleResetCustom(key: string) {
    setCustomImages((prev) => {
      const next = { ...prev }
      delete next[key]
      return next
    })
    setReassignments((prev) => {
      const next = { ...prev }
      delete next[key]
      return next
    })
    setAlternativeMeta((prev) => {
      const next = { ...prev }
      delete next[key]
      return next
    })
  }

  function handleAddExtraImage(
    qn: number,
    base64: string,
    isAlternative: boolean,
    alternativeLetter: AlternativeLetter | null,
  ) {
    if (!result) return
    const imgsOriginais = result.images_by_question[String(qn)]?.length ?? 0
    const extrasExistentes = extraImages.filter((e) => e.qn === qn).length
    const idx = imgsOriginais + extrasExistentes
    const key = `extra_${Date.now()}`
    setExtraImages((prev) => [
      ...prev,
      {
        key,
        qn,
        idx,
        data: base64,
        is_alternative: isAlternative,
        alternative_letter: isAlternative ? alternativeLetter : null,
      },
    ])
    setApprovedImages((prev) => ({ ...prev, [key]: true }))
  }

  function handleRemoveExtraImage(key: string) {
    setExtraImages((prev) => prev.filter((e) => e.key !== key))
    setApprovedImages((prev) => {
      const next = { ...prev }
      delete next[key]
      return next
    })
  }

  function handleAddExtraImages(images: ExtraImage[]) {
    if (!result) return
    const newApproved: Record<string, boolean> = {}
    const newExtras: ExtraImage[] = images.map((img) => {
      newApproved[img.key] = true
      return img
    })
    setExtraImages((prev) => [...prev, ...newExtras])
    setApprovedImages((prev) => ({ ...prev, ...newApproved }))
  }

  function downloadJson() {
    if (!result) return
    const blob = new Blob([JSON.stringify(result.payload, null, 2)], {
      type: 'application/json',
    })
    downloadBlob(blob, 'questions.json')
  }

  function downloadTxt() {
    if (!result) return
    const blob = new Blob([result.txt_output], { type: 'text/plain' })
    downloadBlob(blob, 'extracted_text.txt')
  }

  function handleSetForeignLanguage(qn: number, lang: 'ingles' | 'espanhol' | null) {
    setForeignLanguageMeta((prev) => {
      const next = { ...prev }
      if (lang) next[qn] = lang
      else delete next[qn]
      return next
    })
  }

  async function downloadAtlasJson() {
    if (!result) return
    setDownloadingAtlas(true)
    try {
      const atlas = JSON.parse(result.atlas_json)

      // Injetar idioma estrangeiro
      for (const q of atlas.questions) {
        const lang = foreignLanguageMeta[q.number]
        if (lang) q.foreign_language = lang
      }

      // Injetar URLs do Supabase e detectar posição das imagens no enunciado
      if (uploadResult) {
        for (const q of atlas.questions) {
          // Imagens do enunciado (não de alternativas)
          const statementImgs = uploadResult.urls.filter(
            (u) => u.qn === q.number && !u.is_alternative,
          )
          if (statementImgs.length > 0) {
            q.images = statementImgs.map((u, i) => ({ url: u.url, order: i + 1 }))
            // Pedir ao Claude para inserir {{IMAGE_N}} no statement
            try {
              const detected = await detectImagePosition(
                result.session_id,
                q.number,
                q.statement,
              )
              q.statement = detected.statement
            } catch {
              // Mantém o statement original em caso de erro
            }
          }

          // Imagens de alternativas
          const altImgs = uploadResult.urls.filter(
            (u) => u.qn === q.number && u.is_alternative && u.alternative_letter,
          )
          for (const altImg of altImgs) {
            const alt = q.alternatives?.find(
              (a: { letter: string }) => a.letter === altImg.alternative_letter,
            )
            if (alt) alt.image_url = altImg.url
          }
        }
      }

      const blob = new Blob([JSON.stringify(atlas, null, 2)], { type: 'application/json' })
      downloadBlob(blob, 'atlas_questions.json')
    } finally {
      setDownloadingAtlas(false)
    }
  }

  async function handleDownloadZip() {
    if (!result) return
    const images: UploadImageItem[] = []

    // Imagens originais com qn efetivo (considerando reatribuições)
    for (const [key, approved] of Object.entries(approvedImages)) {
      if (!approved) continue
      if (key.startsWith('extra_')) continue // tratadas abaixo

      const [qnStr, idxStr] = key.split('_')
      const originalQn = Number(qnStr)
      const idx = Number(idxStr)
      const effectiveQn = reassignments[key] ?? originalQn
      const meta = alternativeMeta[key]
      const imgItem = result.images_by_question[String(originalQn)]?.[idx]
      if (!imgItem) continue
      images.push({
        qn: effectiveQn,
        idx,
        data: customImages[key] ?? imgItem.data,
        source_qn: originalQn,
        source_idx: idx,
        is_alternative: meta?.isAlternative ?? false,
        alternative_letter: (meta?.isAlternative ? meta?.alternativeLetter : null) ?? null,
      })
    }

    // Extra images
    for (const extra of extraImages) {
      if (approvedImages[extra.key] === false) continue
      images.push({
        qn: extra.qn,
        idx: extra.idx,
        data: extra.data,
        source_qn: extra.qn,
        source_idx: extra.idx,
        is_alternative: extra.is_alternative ?? false,
        alternative_letter: (extra.is_alternative ? extra.alternative_letter : null) ?? null,
      })
    }

    const blob = await baixarZip(result.session_id, images)
    downloadBlob(blob, 'question_images.zip')
  }

  const metrics = result
    ? [
        { label: 'Páginas', value: result.total_pages },
        { label: 'Questões', value: result.questions.length },
        {
          label: 'Completas',
          value: result.questions.filter((q) => q.alternatives.length === 5).length,
          hint: 'Questões com 5 alternativas A-E',
        },
        {
          label: 'Imagens',
          value: Object.values(result.images_by_question).reduce(
            (acc, imgs) => acc + imgs.length,
            0,
          ),
        },
        { label: 'Caracteres', value: result.total_chars.toLocaleString('pt-BR') },
      ]
    : []

  const imageCount: Record<number, number> = {}
  if (result) {
    for (const [qnStr, imgs] of Object.entries(result.images_by_question)) {
      imageCount[Number(qnStr)] = imgs.length
    }
  }

  return (
    <div className="flex min-h-screen bg-[#0F172A]">
      {/* Sidebar */}
      <aside className="w-64 shrink-0 border-r border-[#1E293B] bg-[#0B1120] p-5">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-[#6366F1] to-[#8B5CF6] text-sm font-bold text-white shadow-lg shadow-indigo-500/25">
            A
          </div>
          <div>
            <p className="text-sm font-bold text-[#F1F5F9]">Atlas Studio</p>
            <p className="text-xs text-[#475569]">Questões do ENEM</p>
          </div>
        </div>

        <p className="mb-3 text-[11px] font-semibold uppercase tracking-widest text-[#818CF8]">
          Configurações
        </p>
        <p className="text-[11px] text-[#64748B]">Correção por IA: sempre ativa (Claude Haiku Vision)</p>

      </aside>

      {/* Main content */}
      <main className="flex-1 overflow-auto p-8">
        <div className="mx-auto max-w-6xl">
          {/* Header */}
          <div className="mb-8 border-b border-[#1E293B] pb-6">
            <h1 className="text-xl font-bold text-[#F1F5F9]">Extração de questões</h1>
            <p className="mt-0.5 text-sm text-[#475569]">
              Faça upload do PDF da prova para extrair questões, alternativas e imagens
            </p>
          </div>

          {/* Upload + metadados + processar */}
          <section className="mb-8">
            <DropZone onFile={handleFile} fileName={pdfFile?.name} />

            <div className="mt-3 max-w-md">
              <Label className="mb-1 text-xs text-[#64748B]">PDF de gabarito (opcional)</Label>
              <input
                type="file"
                accept=".pdf,application/pdf"
                onChange={(e) => handleAnswerKeyFile(e.target.files?.[0] ?? null)}
                className="block w-full rounded-md border border-[#334155] bg-[#1E293B] px-2 py-1.5 text-xs text-[#F1F5F9] file:mr-2 file:rounded file:border-0 file:bg-[#334155] file:px-2 file:py-1 file:text-xs file:text-[#F1F5F9]"
              />
              {answerKeyFile && (
                <p className="mt-1 text-[11px] text-[#94A3B8]">{answerKeyFile.name}</p>
              )}
            </div>

            <div className="mt-4 grid grid-cols-2 gap-3 max-w-xs">
              <div>
                <Label className="mb-1 text-xs text-[#64748B]">Ano</Label>
                <Input
                  type="number"
                  value={year}
                  onChange={(e) => setYear(e.target.value)}
                  placeholder="2024"
                  className="border-[#334155] bg-[#1E293B] text-xs text-[#F1F5F9] placeholder:text-[#475569]"
                />
              </div>
              <div>
                <Label className="mb-1 text-xs text-[#64748B]">Dia</Label>
                <select
                  value={day}
                  onChange={(e) => setDay(e.target.value)}
                  className="w-full rounded-md border border-[#334155] bg-[#1E293B] px-3 py-1.5 text-xs text-[#F1F5F9]"
                >
                  <option value="">Selecionar...</option>
                  <option value="1">Dia 1</option>
                  <option value="2">Dia 2</option>
                </select>
              </div>
            </div>

            {pdfFile && (
              <Button
                onClick={handleProcess}
                disabled={processing}
                className="mt-4 bg-[#6366F1] hover:bg-[#4F46E5] disabled:opacity-60"
              >
                {processing ? 'Processando...' : 'Processar PDF'}
              </Button>
            )}
          </section>

          {/* Progress */}
          {processing && (
            <div className="mb-6">
              <Progress className="h-1 bg-[#1E293B]" />
              <p className="mt-2 text-xs text-[#64748B]">{progressText}</p>
            </div>
          )}

          {/* Error */}
          {error && (
            <div className="mb-6 rounded-xl border border-red-500/30 bg-red-500/10 px-4 py-3 text-sm text-red-400">
              {error}
            </div>
          )}

          {/* Resultados */}
          {result && (
            <div className="space-y-8">
              <section>
                <p className="mb-3 text-[11px] font-semibold uppercase tracking-widest text-[#64748B]">
                  Resumo da extração
                </p>
                <MetricsGrid metrics={metrics} />
              </section>

              <section>
                <p className="mb-3 text-[11px] font-semibold uppercase tracking-widest text-[#64748B]">
                  Questões extraídas
                </p>
                <QuestionsTable questions={result.questions} imageCount={imageCount} />
              </section>

              <section>
                  <p className="mb-1 text-[11px] font-semibold uppercase tracking-widest text-[#64748B]">
                    Imagens
                  </p>
                  <p className="mb-3 text-xs text-[#475569]">
                    Use "Anotar PDF" para selecionar regiões manualmente · marque ✓ para incluir no upload
                  </p>
                  <ImageGallery
                    result={result}
                    approvedImages={approvedImages}
                    customImages={customImages}
                    reassignments={reassignments}
                    alternativeMeta={alternativeMeta}
                    extraImages={extraImages}
                    questionNumbers={result.questions
                      .map((q) => q.question_number)
                      .filter((n): n is number => n !== null)}
                    onToggleApprove={handleToggleApprove}
                    onSaveCustomWithQn={handleSaveCustomWithQn}
                    onResetCustom={handleResetCustom}
                    onAddExtraImage={handleAddExtraImage}
                    foreignLanguageMeta={foreignLanguageMeta}
                    onSetForeignLanguage={handleSetForeignLanguage}
                    onAddExtraImages={handleAddExtraImages}
                    onRemoveExtraImage={handleRemoveExtraImage}
                  />
                </section>

              <section>
                <p className="mb-3 text-[11px] font-semibold uppercase tracking-widest text-[#64748B]">
                  Downloads
                </p>
                <div className="flex flex-wrap gap-2">
                  <Button
                    variant="outline"
                    onClick={downloadJson}
                    className="border-[#334155] bg-transparent text-[#94A3B8] hover:border-[#6366F1] hover:text-[#F1F5F9]"
                  >
                    JSON
                  </Button>
                  <Button
                    variant="outline"
                    onClick={downloadTxt}
                    className="border-[#334155] bg-transparent text-[#94A3B8] hover:border-[#6366F1] hover:text-[#F1F5F9]"
                  >
                    TXT
                  </Button>
                  <Button
                    variant="outline"
                    onClick={downloadAtlasJson}
                    disabled={downloadingAtlas}
                    className="border-[#6366F1] bg-transparent text-[#818CF8] hover:bg-[#6366F1]/10 hover:text-[#F1F5F9] disabled:opacity-60"
                  >
                    {downloadingAtlas ? 'Gerando Atlas...' : 'Atlas JSON'}
                  </Button>
                  <Button
                    variant="outline"
                    onClick={handleDownloadZip}
                    className="border-[#334155] bg-transparent text-[#94A3B8] hover:border-[#6366F1] hover:text-[#F1F5F9]"
                  >
                    Imagens (ZIP)
                  </Button>
                </div>
              </section>

              <section>
                <SupabaseUploadCard
                  result={result}
                  approvedImages={approvedImages}
                  customImages={customImages}
                  reassignments={reassignments}
                  alternativeMeta={alternativeMeta}
                  extraImages={extraImages}
                  onUploadComplete={setUploadResult}
                />
              </section>
            </div>
          )}

          {!result && !processing && (
            <div className="mt-8 flex flex-col items-center justify-center rounded-xl border-2 border-dashed border-[#1E293B] py-16 text-center">
              <p className="text-3xl">📄</p>
              <p className="mt-3 text-sm font-medium text-[#475569]">
                Faça upload de um PDF para começar
              </p>
              <p className="mt-1 text-xs text-[#334155]">
                Questões, alternativas e imagens serão extraídas automaticamente
              </p>
            </div>
          )}
        </div>
      </main>
    </div>
  )
}
