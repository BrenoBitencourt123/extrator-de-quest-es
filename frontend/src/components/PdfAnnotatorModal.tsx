import { useState, useRef, useCallback, useEffect } from 'react'
import { Dialog, DialogContent } from '@/components/ui/dialog'
import { Button } from '@/components/ui/button'
import { urlPaginaPdf } from '@/lib/api'
import type { ExtraImage } from '@/types'

type AlternativeLetter = 'A' | 'B' | 'C' | 'D' | 'E'
type Role = 'stem' | AlternativeLetter

interface SelectionRect {
  id: string
  page: number
  xRel: number
  yRel: number
  wRel: number
  hRel: number
  questionNumber: number
  role: Role
}

interface PdfAnnotatorModalProps {
  sessionId: string
  totalPages: number
  questionNumbers: number[]
  onSave: (images: ExtraImage[]) => void
  onClose: () => void
}

const ROLE_COLORS: Record<Role, string> = {
  stem: '#6366F1',
  A: '#10B981',
  B: '#F59E0B',
  C: '#EF4444',
  D: '#8B5CF6',
  E: '#06B6D4',
}

function normalizeRect(xRel: number, yRel: number, wRel: number, hRel: number) {
  return {
    xRel: wRel < 0 ? xRel + wRel : xRel,
    yRel: hRel < 0 ? yRel + hRel : yRel,
    wRel: Math.abs(wRel),
    hRel: Math.abs(hRel),
  }
}

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.crossOrigin = 'anonymous'
    img.onload = () => resolve(img)
    img.onerror = reject
    img.src = src
  })
}

const ZOOM_STEP = 15
const ZOOM_MIN = 50
const ZOOM_MAX = 250

export function PdfAnnotatorModal({
  sessionId,
  totalPages,
  questionNumbers,
  onSave,
  onClose,
}: PdfAnnotatorModalProps) {
  const [currentPage, setCurrentPage] = useState(1)
  const [selections, setSelections] = useState<SelectionRect[]>([])
  const [zoom, setZoom] = useState(85) // altura da imagem em vh

  const [dragging, setDragging] = useState(false)
  const [startPos, setStartPos] = useState<{ x: number; y: number } | null>(null)
  const [liveRect, setLiveRect] = useState<{ xRel: number; yRel: number; wRel: number; hRel: number } | null>(null)

  const [pendingRect, setPendingRect] = useState<{ xRel: number; yRel: number; wRel: number; hRel: number } | null>(null)
  const [pendingQn, setPendingQn] = useState(String(questionNumbers[0] ?? 1))
  const [pendingRole, setPendingRole] = useState<Role>('stem')

  const [saving, setSaving] = useState(false)

  const containerRef = useRef<HTMLDivElement>(null)
  const pdfAreaRef = useRef<HTMLDivElement>(null)
  const pageImagesCache = useRef<Map<number, HTMLImageElement>>(new Map())

  useEffect(() => {
    // Listener no document garante que funciona mesmo com portais do Radix UI
    // passive: false é obrigatório para poder chamar preventDefault()
    const handler = (e: WheelEvent) => {
      if (!e.ctrlKey) return
      const el = pdfAreaRef.current
      if (!el || !el.contains(e.target as Node)) return
      e.preventDefault()
      const direction = e.deltaY > 0 ? -1 : 1
      setZoom((prev) => Math.max(ZOOM_MIN, Math.min(ZOOM_MAX, prev + direction * ZOOM_STEP)))
    }
    document.addEventListener('wheel', handler, { passive: false })
    return () => document.removeEventListener('wheel', handler)
  }, [])

  const getRelPos = useCallback((e: React.MouseEvent) => {
    const el = containerRef.current
    if (!el) return { x: 0, y: 0 }
    const rect = el.getBoundingClientRect()
    return {
      x: Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width)),
      y: Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height)),
    }
  }, [])

  function goToPage(page: number) {
    setPendingRect(null)
    setLiveRect(null)
    setDragging(false)
    setStartPos(null)
    setCurrentPage(page)
  }

  function handleMouseDown(e: React.MouseEvent) {
    if (pendingRect) return
    e.preventDefault()
    const pos = getRelPos(e)
    setStartPos(pos)
    setDragging(true)
    setLiveRect({ xRel: pos.x, yRel: pos.y, wRel: 0, hRel: 0 })
  }

  function handleMouseMove(e: React.MouseEvent) {
    if (!dragging || !startPos) return
    const pos = getRelPos(e)
    setLiveRect({
      xRel: startPos.x,
      yRel: startPos.y,
      wRel: pos.x - startPos.x,
      hRel: pos.y - startPos.y,
    })
  }

  function handleMouseUp(e: React.MouseEvent) {
    if (!dragging || !startPos || !liveRect) return
    setDragging(false)
    const norm = normalizeRect(liveRect.xRel, liveRect.yRel, liveRect.wRel, liveRect.hRel)
    setLiveRect(null)
    setStartPos(null)
    if (norm.wRel < 0.02 || norm.hRel < 0.02) return
    setPendingRect(norm)
  }

  function handleConfirm() {
    if (!pendingRect) return
    const qn = parseInt(pendingQn, 10)
    if (isNaN(qn) || qn <= 0) return
    const id = Date.now().toString()
    setSelections((prev) => [
      ...prev,
      { id, page: currentPage, ...pendingRect, questionNumber: qn, role: pendingRole },
    ])
    setPendingRect(null)
  }

  function removeSelection(id: string) {
    setSelections((prev) => prev.filter((s) => s.id !== id))
  }

  async function handleSave() {
    if (selections.length === 0) return
    setSaving(true)

    const byPage: Record<number, SelectionRect[]> = {}
    for (const sel of selections) {
      byPage[sel.page] ??= []
      byPage[sel.page].push(sel)
    }

    const results: ExtraImage[] = []

    for (const [pageStr, pageSels] of Object.entries(byPage)) {
      const pageNum = parseInt(pageStr, 10)
      let img = pageImagesCache.current.get(pageNum)
      if (!img) {
        try {
          img = await loadImage(urlPaginaPdf(sessionId, pageNum))
          pageImagesCache.current.set(pageNum, img)
        } catch {
          continue
        }
      }

      for (const sel of pageSels) {
        const pw = Math.round(sel.wRel * img.naturalWidth)
        const ph = Math.round(sel.hRel * img.naturalHeight)
        if (pw <= 0 || ph <= 0) continue

        const canvas = document.createElement('canvas')
        canvas.width = pw
        canvas.height = ph
        const ctx = canvas.getContext('2d')
        if (!ctx) continue

        ctx.drawImage(
          img,
          Math.round(sel.xRel * img.naturalWidth),
          Math.round(sel.yRel * img.naturalHeight),
          pw,
          ph,
          0,
          0,
          pw,
          ph,
        )

        let base64: string
        try {
          base64 = canvas.toDataURL('image/png').split(',')[1]
        } catch {
          continue
        }

        results.push({
          key: `extra_${sel.id}`,
          qn: sel.questionNumber,
          idx: parseInt(sel.id, 10),
          data: base64,
          is_alternative: sel.role !== 'stem',
          alternative_letter: sel.role !== 'stem' ? (sel.role as AlternativeLetter) : null,
        })
      }
    }

    setSaving(false)
    onSave(results)
  }

  const pageSelections = selections.filter((s) => s.page === currentPage)

  return (
    <Dialog open onOpenChange={onClose}>
      <DialogContent
        showCloseButton={false}
        className="flex flex-col p-0 gap-0 bg-[#0F172A] border-[#1E293B] rounded-none"
        style={{ maxWidth: '99vw', width: '99vw', height: '99vh' }}
      >
        {/* Barra superior */}
        <div className="flex items-center justify-between px-4 py-2 border-b border-[#1E293B] shrink-0 gap-4">
          {/* Navegação de páginas */}
          <div className="flex items-center gap-2">
            <button
              onClick={() => goToPage(Math.max(1, currentPage - 1))}
              disabled={currentPage <= 1}
              className="w-7 h-7 flex items-center justify-center rounded text-[#94A3B8] hover:text-white hover:bg-[#1E293B] disabled:opacity-30 disabled:cursor-not-allowed"
            >
              ←
            </button>
            <span className="text-sm text-[#94A3B8] whitespace-nowrap">
              Página{' '}
              <span className="text-white font-medium">{currentPage}</span> / {totalPages}
            </span>
            <button
              onClick={() => goToPage(Math.min(totalPages, currentPage + 1))}
              disabled={currentPage >= totalPages}
              className="w-7 h-7 flex items-center justify-center rounded text-[#94A3B8] hover:text-white hover:bg-[#1E293B] disabled:opacity-30 disabled:cursor-not-allowed"
            >
              →
            </button>
            <span className="text-[10px] text-[#334155] ml-2">Ctrl+Scroll · {zoom}vh</span>
          </div>

          <div className="flex items-center gap-2">
            <Button
              size="sm"
              onClick={handleSave}
              disabled={selections.length === 0 || saving}
              className="bg-[#6366F1] hover:bg-[#4F46E5] text-white text-xs h-7"
            >
              {saving ? 'Salvando...' : `Salvar ${selections.length} seleção(ões)`}
            </Button>
            <Button
              size="sm"
              variant="outline"
              onClick={onClose}
              className="border-[#334155] bg-transparent text-[#94A3B8] hover:text-white text-xs h-7"
            >
              Cancelar
            </Button>
          </div>
        </div>

        {/* Corpo */}
        <div className="flex flex-1 overflow-hidden">
          {/* Área do PDF */}
          <div ref={pdfAreaRef} className="flex-1 overflow-auto bg-[#020617] flex items-start justify-center p-4">
            <div
              ref={containerRef}
              className="relative select-none"
              style={{ cursor: pendingRect ? 'default' : dragging ? 'crosshair' : 'crosshair' }}
              onMouseDown={handleMouseDown}
              onMouseMove={handleMouseMove}
              onMouseUp={handleMouseUp}
              onMouseLeave={() => {
                if (dragging) {
                  setDragging(false)
                  setLiveRect(null)
                  setStartPos(null)
                }
              }}
            >
              <img
                key={currentPage}
                crossOrigin="anonymous"
                src={urlPaginaPdf(sessionId, currentPage)}
                alt={`Página ${currentPage}`}
                draggable={false}
                onLoad={(e) => pageImagesCache.current.set(currentPage, e.currentTarget)}
                style={{ height: `${zoom}vh`, width: 'auto' }}
                className="pointer-events-none block"
              />

              {/* Retângulo durante drag */}
              {dragging && liveRect && Math.abs(liveRect.wRel) > 0.005 && (
                <div
                  className="absolute border-2 border-[#6366F1] bg-[#6366F1]/10 pointer-events-none"
                  style={{
                    left: `${Math.min(liveRect.xRel, liveRect.xRel + liveRect.wRel) * 100}%`,
                    top: `${Math.min(liveRect.yRel, liveRect.yRel + liveRect.hRel) * 100}%`,
                    width: `${Math.abs(liveRect.wRel) * 100}%`,
                    height: `${Math.abs(liveRect.hRel) * 100}%`,
                  }}
                />
              )}

              {/* Retângulo pendente (aguardando confirmação) */}
              {pendingRect && (
                <div
                  className="absolute border-2 border-yellow-400 bg-yellow-400/10 pointer-events-none"
                  style={{
                    left: `${pendingRect.xRel * 100}%`,
                    top: `${pendingRect.yRel * 100}%`,
                    width: `${pendingRect.wRel * 100}%`,
                    height: `${pendingRect.hRel * 100}%`,
                  }}
                />
              )}

              {/* Seleções confirmadas desta página */}
              {pageSelections.map((sel) => (
                <div
                  key={sel.id}
                  className="absolute"
                  style={{
                    left: `${sel.xRel * 100}%`,
                    top: `${sel.yRel * 100}%`,
                    width: `${sel.wRel * 100}%`,
                    height: `${sel.hRel * 100}%`,
                    border: `2px solid ${ROLE_COLORS[sel.role]}`,
                  }}
                >
                  <button
                    onClick={() => removeSelection(sel.id)}
                    className="absolute -top-5 left-0 text-[10px] px-1.5 py-0.5 text-white rounded whitespace-nowrap leading-none"
                    style={{ backgroundColor: ROLE_COLORS[sel.role] }}
                  >
                    Q{sel.questionNumber} {sel.role === 'stem' ? 'Enunciado' : sel.role} ×
                  </button>
                </div>
              ))}
            </div>
          </div>

          {/* Painel direito */}
          <div className="w-60 shrink-0 border-l border-[#1E293B] flex flex-col bg-[#0F172A]">
            {/* Form de confirmação */}
            {pendingRect && (
              <div className="p-4 border-b border-[#1E293B]">
                <p className="text-xs font-medium text-[#F1F5F9] mb-3">Identificar seleção</p>

                <div className="mb-3">
                  <label className="text-[11px] text-[#64748B] block mb-1">Questão</label>
                  <input
                    type="number"
                    value={pendingQn}
                    onChange={(e) => setPendingQn(e.target.value)}
                    min={1}
                    autoFocus
                    className="w-full bg-[#1E293B] border border-[#334155] rounded px-2 py-1.5 text-sm text-white focus:outline-none focus:border-[#6366F1]"
                  />
                </div>

                <div className="mb-4">
                  <label className="text-[11px] text-[#64748B] block mb-1">Papel</label>
                  <select
                    value={pendingRole}
                    onChange={(e) => setPendingRole(e.target.value as Role)}
                    className="w-full bg-[#1E293B] border border-[#334155] rounded px-2 py-1.5 text-sm text-white focus:outline-none focus:border-[#6366F1]"
                  >
                    <option value="stem">Enunciado</option>
                    <option value="A">Alternativa A</option>
                    <option value="B">Alternativa B</option>
                    <option value="C">Alternativa C</option>
                    <option value="D">Alternativa D</option>
                    <option value="E">Alternativa E</option>
                  </select>
                </div>

                <div className="flex gap-2">
                  <Button
                    size="sm"
                    onClick={handleConfirm}
                    className="flex-1 bg-[#6366F1] hover:bg-[#4F46E5] text-white text-xs h-7"
                  >
                    Confirmar
                  </Button>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => setPendingRect(null)}
                    className="border-[#334155] bg-transparent text-[#94A3B8] text-xs h-7"
                  >
                    Cancelar
                  </Button>
                </div>
              </div>
            )}

            {/* Lista de seleções */}
            <div className="flex-1 overflow-y-auto p-3">
              {selections.length === 0 ? (
                <p className="text-[11px] text-[#475569] text-center mt-10 leading-relaxed">
                  Arraste sobre a imagem<br />para selecionar uma região
                </p>
              ) : (
                <>
                  <p className="text-[11px] text-[#64748B] mb-2">
                    {selections.length} seleção(ões) no total
                  </p>
                  <div className="space-y-1">
                    {[...selections]
                      .sort((a, b) => a.questionNumber - b.questionNumber || a.page - b.page)
                      .map((sel) => (
                        <div
                          key={sel.id}
                          className="flex items-center justify-between rounded px-2 py-1.5 text-[11px]"
                          style={{
                            backgroundColor: ROLE_COLORS[sel.role] + '20',
                            borderLeft: `3px solid ${ROLE_COLORS[sel.role]}`,
                          }}
                        >
                          <span className="text-[#F1F5F9]">
                            Q{sel.questionNumber}{' '}
                            <span className="text-[#94A3B8]">
                              {sel.role === 'stem' ? 'Enunciado' : `Alt. ${sel.role}`}
                            </span>
                            <span className="text-[#475569] ml-1">p.{sel.page}</span>
                          </span>
                          <button
                            onClick={() => removeSelection(sel.id)}
                            className="text-[#475569] hover:text-red-400 ml-2 leading-none"
                          >
                            ×
                          </button>
                        </div>
                      ))}
                  </div>
                </>
              )}
            </div>

            {!pendingRect && (
              <div className="p-3 border-t border-[#1E293B]">
                <p className="text-[10px] text-[#334155]">
                  Clique e arraste para criar uma seleção. Confirme com questão e papel.
                </p>
              </div>
            )}
          </div>
        </div>
      </DialogContent>
    </Dialog>
  )
}
