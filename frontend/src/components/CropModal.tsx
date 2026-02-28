import ReactCrop, { type Crop, type PixelCrop } from 'react-image-crop'
import 'react-image-crop/dist/ReactCrop.css'
import { useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { urlPaginaPdf } from '@/lib/api'

type AlternativeLetter = 'A' | 'B' | 'C' | 'D' | 'E'
const ALTERNATIVES: AlternativeLetter[] = ['A', 'B', 'C', 'D', 'E']

interface CropModalProps {
  open: boolean
  onClose: () => void
  sessionId: string
  defaultQn: number
  defaultIsAlternative?: boolean
  defaultAlternativeLetter?: AlternativeLetter | null
  imgIdx: number
  sourcePages: number[]
  totalPages: number
  isNew?: boolean
  onSave: (
    base64: string,
    effectiveQn: number,
    isAlternative: boolean,
    alternativeLetter: AlternativeLetter | null,
  ) => void
  onReset: () => void
}

function getCroppedImg(img: HTMLImageElement, pixelCrop: PixelCrop): string {
  const scaleX = img.naturalWidth / img.width
  const scaleY = img.naturalHeight / img.height

  const x = Math.round(pixelCrop.x * scaleX)
  const y = Math.round(pixelCrop.y * scaleY)
  const w = Math.round(pixelCrop.width * scaleX)
  const h = Math.round(pixelCrop.height * scaleY)

  const canvas = document.createElement('canvas')
  canvas.width = w
  canvas.height = h
  const ctx = canvas.getContext('2d')!

  ctx.drawImage(img, x, y, w, h, 0, 0, w, h)

  return canvas.toDataURL('image/png').replace(/^data:image\/png;base64,/, '')
}

export function CropModal({
  open,
  onClose,
  sessionId,
  defaultQn,
  defaultIsAlternative = false,
  defaultAlternativeLetter = null,
  imgIdx,
  sourcePages,
  totalPages,
  isNew = false,
  onSave,
  onReset,
}: CropModalProps) {
  const [pageNum, setPageNum] = useState(sourcePages[0] ?? 1)
  const [pageInput, setPageInput] = useState(String(sourcePages[0] ?? 1))
  const [qnInput, setQnInput] = useState(String(defaultQn))
  const [isAlternative, setIsAlternative] = useState(defaultIsAlternative)
  const [alternativeLetter, setAlternativeLetter] = useState<AlternativeLetter | null>(
    defaultAlternativeLetter,
  )
  const [crop, setCrop] = useState<Crop>()
  const [completedCrop, setCompletedCrop] = useState<PixelCrop>()
  const imgRef = useRef<HTMLImageElement>(null)

  const pageUrl = urlPaginaPdf(sessionId, pageNum)

  function handleSave() {
    if (!completedCrop || !imgRef.current) return
    const base64 = getCroppedImg(imgRef.current, completedCrop)
    onSave(
      base64,
      Number(qnInput) || defaultQn,
      isAlternative,
      isAlternative ? (alternativeLetter ?? 'A') : null,
    )
  }

  function handlePageChange(p: number) {
    setPageNum(p)
    setPageInput(String(p))
    setCrop(undefined)
    setCompletedCrop(undefined)
  }

  function handlePageInputGo() {
    const p = parseInt(pageInput, 10)
    if (!isNaN(p) && p >= 1 && p <= totalPages) {
      handlePageChange(p)
    }
  }

  const title = isNew
    ? 'Adicionar imagem'
    : `Editor de recorte - Questao ${String(defaultQn).padStart(3, '0')}${imgIdx > 0 ? ` - img ${imgIdx + 1}` : ''}`

  return (
    <Dialog open={open} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-3xl border-[#334155] bg-[#0F172A] text-[#F1F5F9]">
        <DialogHeader>
          <DialogTitle className="text-[#F1F5F9]">{title}</DialogTitle>
        </DialogHeader>

        <div className="flex items-center gap-2">
          <Label className="shrink-0 text-xs text-[#64748B]">Questao n</Label>
          <Input
            type="number"
            value={qnInput}
            onChange={(e) => setQnInput(e.target.value)}
            min={1}
            className="w-24 border-[#334155] bg-[#1E293B] text-xs text-[#F1F5F9]"
          />
        </div>

        <div className="grid gap-2 rounded-md border border-[#334155] bg-[#1E293B] p-3">
          <label className="flex cursor-pointer items-center gap-2 text-xs text-[#94A3B8]">
            <Checkbox
              checked={isAlternative}
              onCheckedChange={(v) => {
                const checked = Boolean(v)
                setIsAlternative(checked)
                if (checked && !alternativeLetter) setAlternativeLetter('A')
                if (!checked) setAlternativeLetter(null)
              }}
              className="border-[#334155] data-[state=checked]:bg-[#6366F1] data-[state=checked]:border-[#6366F1]"
            />
            Imagem de alternativa
          </label>

          <div className="flex items-center gap-2">
            <Label className="shrink-0 text-xs text-[#64748B]">Alternativa</Label>
            <select
              value={alternativeLetter ?? 'A'}
              disabled={!isAlternative}
              onChange={(e) => setAlternativeLetter(e.target.value as AlternativeLetter)}
              className="w-28 rounded-md border border-[#334155] bg-[#0F172A] px-2 py-1 text-xs text-[#F1F5F9] disabled:opacity-50"
            >
              {ALTERNATIVES.map((l) => (
                <option key={l} value={l}>
                  {l}
                </option>
              ))}
            </select>
          </div>
        </div>

        {isNew ? (
          <div className="flex items-center gap-2">
            <Label className="shrink-0 text-xs text-[#64748B]">Pagina</Label>
            <Input
              type="number"
              value={pageInput}
              onChange={(e) => setPageInput(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handlePageInputGo()}
              min={1}
              max={totalPages}
              className="w-24 border-[#334155] bg-[#1E293B] text-xs text-[#F1F5F9]"
            />
            <Button
              size="sm"
              onClick={handlePageInputGo}
              className="bg-[#334155] text-xs text-[#94A3B8] hover:bg-[#475569]"
            >
              Ir
            </Button>
            <span className="text-xs text-[#475569]">de {totalPages}</span>
          </div>
        ) : (
          sourcePages.length > 1 && (
            <div className="flex gap-2">
              {sourcePages.map((p) => (
                <button
                  key={p}
                  onClick={() => handlePageChange(p)}
                  className={`rounded-md px-3 py-1 text-sm transition-colors ${
                    pageNum === p
                      ? 'bg-[#6366F1] text-white'
                      : 'bg-[#1E293B] text-[#94A3B8] hover:bg-[#334155]'
                  }`}
                >
                  Pagina {p}
                </button>
              ))}
            </div>
          )
        )}

        <p className="text-xs text-[#64748B]">
          Arraste para criar um recorte e ajuste pelas alcas.
        </p>

        <div className="max-h-[460px] overflow-auto rounded-lg bg-[#1E293B]">
          <ReactCrop
            crop={crop}
            onChange={(c) => setCrop(c)}
            onComplete={(c) => setCompletedCrop(c)}
            style={{ display: 'block' }}
          >
            <img
              ref={imgRef}
              src={pageUrl}
              alt={`Pagina ${pageNum}`}
              style={{ maxWidth: '100%', display: 'block' }}
              crossOrigin="anonymous"
            />
          </ReactCrop>
        </div>

        <div className="flex gap-3">
          <Button
            onClick={handleSave}
            disabled={!completedCrop}
            className="flex-1 bg-[#6366F1] hover:bg-[#4F46E5] disabled:opacity-50"
          >
            Salvar recorte
          </Button>
          <Button
            variant="outline"
            onClick={onClose}
            className="flex-1 border-[#334155] bg-transparent text-[#94A3B8] hover:bg-[#1E293B]"
          >
            Cancelar
          </Button>
          {!isNew && (
            <Button
              variant="outline"
              onClick={() => {
                onReset()
                onClose()
              }}
              className="border-[#334155] bg-transparent text-[#94A3B8] hover:bg-[#1E293B]"
            >
              Redefinir
            </Button>
          )}
        </div>
      </DialogContent>
    </Dialog>
  )
}
