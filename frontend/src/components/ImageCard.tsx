import { Checkbox } from '@/components/ui/checkbox'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'

const ALTERNATIVES = ['A', 'B', 'C', 'D', 'E']

type ForeignLanguage = 'ingles' | 'espanhol'

interface ImageCardProps {
  qn: number
  idx: number
  imageData: string // base64
  isApproved: boolean
  isEdited: boolean
  isExtra?: boolean
  originalQn?: number // presente quando a imagem foi reatribuída de outra questão
  alternative?: string // '' = enunciado, 'A'-'E' = alternativa
  foreignLanguage?: ForeignLanguage | null
  onToggleApprove: (approved: boolean) => void
  onEdit: () => void
  onRemove?: () => void
  onSetAlternative?: (alt: string) => void
  onSetForeignLanguage?: (lang: ForeignLanguage | null) => void
}

const LANG_LABELS: Record<ForeignLanguage, string> = {
  ingles: 'EN',
  espanhol: 'ES',
}

export function ImageCard({
  qn,
  idx,
  imageData,
  isApproved,
  isEdited,
  isExtra = false,
  originalQn,
  alternative = '',
  foreignLanguage,
  onToggleApprove,
  onEdit,
  onRemove,
  onSetAlternative,
  onSetForeignLanguage,
}: ImageCardProps) {
  return (
    <div className="rounded-xl border border-[#334155] bg-[#1E293B] p-2.5">
      <div className="mb-1.5 flex items-center justify-between gap-1">
        <span className="text-xs font-semibold text-[#94A3B8]">
          Q{String(qn).padStart(3, '0')}{idx > 0 ? ` · ${idx + 1}` : ''}
        </span>
        <div className="flex shrink-0 flex-wrap gap-1">
          {originalQn !== undefined && (
            <Badge
              variant="outline"
              className="border-amber-500/40 bg-amber-500/10 px-1.5 py-0 text-[10px] text-amber-400"
            >
              Q{String(originalQn).padStart(3, '0')}→Q{String(qn).padStart(3, '0')}
            </Badge>
          )}
          {isExtra && (
            <Badge
              variant="outline"
              className="border-emerald-500/40 bg-emerald-500/10 px-1.5 py-0 text-[10px] text-emerald-400"
            >
              nova
            </Badge>
          )}
          {isEdited && !isExtra && (
            <Badge
              variant="outline"
              className="border-[#334155] bg-[#1E3A5F] px-1.5 py-0 text-[10px] text-[#818CF8]"
            >
              editada
            </Badge>
          )}
          {alternative && (
            <Badge
              variant="outline"
              className="border-violet-500/40 bg-violet-500/10 px-1.5 py-0 text-[10px] text-violet-400"
            >
              Alt {alternative}
            </Badge>
          )}
          {foreignLanguage && (
            <Badge
              variant="outline"
              className="border-sky-500/40 bg-sky-500/10 px-1.5 py-0 text-[10px] text-sky-400"
            >
              {LANG_LABELS[foreignLanguage]}
            </Badge>
          )}
        </div>
      </div>

      <img
        src={`data:image/png;base64,${imageData}`}
        alt={`Questão ${qn}`}
        className="w-full rounded-md object-contain"
      />

      {/* Seletor de idioma (para questões de língua estrangeira) */}
      {onSetForeignLanguage && (
        <div className="mt-2">
          <select
            value={foreignLanguage ?? ''}
            onChange={(e) => onSetForeignLanguage((e.target.value as ForeignLanguage) || null)}
            className="w-full rounded-md border border-[#334155] bg-[#0F172A] px-2 py-1 text-[11px] text-[#94A3B8]"
          >
            <option value="">Idioma: nenhum</option>
            <option value="ingles">Inglês</option>
            <option value="espanhol">Espanhol</option>
          </select>
        </div>
      )}

      {/* Seletor de posição da imagem */}
      {onSetAlternative && (
        <div className="mt-2">
          <select
            value={alternative}
            onChange={(e) => onSetAlternative(e.target.value)}
            className="w-full rounded-md border border-[#334155] bg-[#0F172A] px-2 py-1 text-[11px] text-[#94A3B8]"
          >
            <option value="">Enunciado</option>
            {ALTERNATIVES.map((l) => (
              <option key={l} value={l}>
                Alternativa {l}
              </option>
            ))}
          </select>
        </div>
      )}

      <div className="mt-2 flex items-center gap-2">
        <Button
          size="sm"
          variant="outline"
          onClick={onEdit}
          className="flex-1 border-[#334155] bg-transparent px-2 py-1 text-xs text-[#94A3B8] hover:border-[#6366F1] hover:text-[#F1F5F9]"
        >
          Editar
        </Button>
        {isExtra && onRemove && (
          <Button
            size="sm"
            variant="outline"
            onClick={onRemove}
            className="border-[#334155] bg-transparent px-2 py-1 text-xs text-red-400 hover:border-red-500 hover:text-red-300"
          >
            Remover
          </Button>
        )}
        <label className="flex cursor-pointer items-center gap-1.5 text-xs text-[#94A3B8]">
          <Checkbox
            checked={isApproved}
            onCheckedChange={(v) => onToggleApprove(Boolean(v))}
            className="border-[#334155] data-[state=checked]:bg-[#6366F1] data-[state=checked]:border-[#6366F1]"
          />
          Aprovar
        </label>
      </div>
    </div>
  )
}
