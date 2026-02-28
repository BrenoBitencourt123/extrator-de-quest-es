import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { uploadSupabase } from '@/lib/api'
import type { ExtraImage, ProcessResult, UploadImageItem } from '@/types'

type AlternativeLetter = 'A' | 'B' | 'C' | 'D' | 'E'

interface SupabaseUploadCardProps {
  result: ProcessResult
  approvedImages: Record<string, boolean>
  customImages: Record<string, string>
  reassignments: Record<string, number>
  alternativeMeta: Record<
    string,
    { isAlternative: boolean; alternativeLetter: AlternativeLetter | null }
  >
  extraImages: ExtraImage[]
  onUploadComplete?: (result: UploadResult) => void
}

export function SupabaseUploadCard({
  result,
  approvedImages,
  customImages,
  reassignments,
  alternativeMeta,
  extraImages,
  onUploadComplete,
}: SupabaseUploadCardProps) {
  const [supabaseUrl, setSupabaseUrl] = useState(
    import.meta.env.VITE_SUPABASE_URL ?? '',
  )
  const [serviceKey, setServiceKey] = useState(
    import.meta.env.VITE_SUPABASE_SERVICE_KEY ?? '',
  )
  const [examId, setExamId] = useState('')
  const [loading, setLoading] = useState(false)
  const [resultado, setResultado] = useState<string | null>(null)
  const [erro, setErro] = useState<string | null>(null)

  const totalAprovadas = Object.values(approvedImages).filter(Boolean).length
  const totalEditadas = Object.keys(customImages).length

  async function handleUpload() {
    if (!supabaseUrl || !serviceKey || !examId.trim()) return

    setLoading(true)
    setResultado(null)
    setErro(null)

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

    try {
      const res = await uploadSupabase({
        sessionId: result.session_id,
        examId: examId.trim(),
        images,
        supabaseUrl,
        serviceKey,
      })
      setResultado(`✓ ${res.urls.length} imagens enviadas com sucesso.`)
      onUploadComplete?.(res)
    } catch (e) {
      setErro(e instanceof Error ? e.message : 'Erro desconhecido')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="rounded-xl border border-[#6366F1] bg-[#0D1F38] p-5">
      <p className="mb-1 text-sm font-semibold text-[#818CF8]">Upload para Supabase</p>
      <p className="mb-4 text-xs text-[#64748B]">
        <span className="font-medium text-[#F1F5F9]">{totalAprovadas}</span> imagens aprovadas
        {totalEditadas > 0 && (
          <>
            {' '}·{' '}
            <span className="font-medium text-[#818CF8]">{totalEditadas}</span> editadas
          </>
        )}
      </p>

      <div className="grid gap-3 sm:grid-cols-2">
        <div>
          <Label className="mb-1 text-xs text-[#64748B]">Supabase URL</Label>
          <Input
            value={supabaseUrl}
            onChange={(e) => setSupabaseUrl(e.target.value)}
            placeholder="https://xxx.supabase.co"
            className="border-[#334155] bg-[#1E293B] text-[#F1F5F9] placeholder:text-[#475569]"
          />
        </div>
        <div>
          <Label className="mb-1 text-xs text-[#64748B]">Service Key</Label>
          <Input
            type="password"
            value={serviceKey}
            onChange={(e) => setServiceKey(e.target.value)}
            placeholder="eyJhbGc..."
            className="border-[#334155] bg-[#1E293B] text-[#F1F5F9] placeholder:text-[#475569]"
          />
        </div>
        <div>
          <Label className="mb-1 text-xs text-[#64748B]">exam_id</Label>
          <Input
            value={examId}
            onChange={(e) => setExamId(e.target.value)}
            placeholder="enem-2023-dia1"
            className="border-[#334155] bg-[#1E293B] text-[#F1F5F9] placeholder:text-[#475569]"
          />
        </div>
      </div>

      <Button
        onClick={handleUpload}
        disabled={loading || !supabaseUrl || !serviceKey || !examId.trim()}
        className="mt-4 w-full bg-[#6366F1] hover:bg-[#4F46E5] disabled:opacity-50"
      >
        {loading ? 'Enviando...' : 'Fazer upload para Supabase'}
      </Button>

      {resultado && (
        <p className="mt-2 text-xs font-medium text-emerald-400">{resultado}</p>
      )}
      {erro && <p className="mt-2 text-xs text-red-400">{erro}</p>}
    </div>
  )
}
