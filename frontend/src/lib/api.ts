import type { ProcessResult, UploadImageItem, UploadResult } from '@/types'

const API_BASE = 'http://localhost:8000'

export async function processarPdf(
  file: File,
  opts: {
    fixWithAi?: boolean
    anthropicKey?: string
    year?: number
    area?: string
    day?: number
    answerKeyFile?: File
  } = {},
): Promise<ProcessResult> {
  const form = new FormData()
  form.append('pdf', file)
  if (opts.answerKeyFile) {
    form.append('gabarito_pdf', opts.answerKeyFile)
  }
  form.append('fix_with_ai', String(opts.fixWithAi ?? false))
  form.append('anthropic_key', opts.anthropicKey ?? '')
  form.append('year', String(opts.year ?? 0))
  form.append('area', opts.area ?? '')
  form.append('day', String(opts.day ?? 0))

  const res = await fetch(`${API_BASE}/api/process`, {
    method: 'POST',
    body: form,
  })

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(String(err.detail ?? 'Erro ao processar PDF'))
  }

  return res.json() as Promise<ProcessResult>
}

export function urlPaginaPdf(sessionId: string, pageNum: number): string {
  return `${API_BASE}/api/sessions/${sessionId}/pages/${pageNum}`
}

export async function uploadSupabase(params: {
  sessionId: string
  examId: string
  images: UploadImageItem[]
  supabaseUrl: string
  serviceKey: string
}): Promise<UploadResult> {
  const res = await fetch(`${API_BASE}/api/upload-supabase`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      session_id: params.sessionId,
      exam_id: params.examId,
      images: params.images,
      supabase_url: params.supabaseUrl,
      service_key: params.serviceKey,
    }),
  })

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(String(err.detail ?? 'Erro no upload'))
  }

  return res.json() as Promise<UploadResult>
}

export async function baixarZip(
  sessionId: string,
  images: UploadImageItem[],
): Promise<Blob> {
  const res = await fetch(`${API_BASE}/api/download-zip`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ session_id: sessionId, images }),
  })

  if (!res.ok) throw new Error('Erro ao gerar ZIP')
  return res.blob()
}

export async function detectImagePosition(
  sessionId: string,
  questionNumber: number,
  statement: string,
): Promise<{ statement: string }> {
  const res = await fetch(`${API_BASE}/api/sessions/${sessionId}/detect-image-position`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question_number: questionNumber, statement }),
  })
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }))
    throw new Error(String(err.detail ?? 'Erro ao detectar posição'))
  }
  return res.json() as Promise<{ statement: string }>
}

export function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}
