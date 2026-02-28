import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { ImageCard } from './ImageCard'
import { CropModal } from './CropModal'
import { PdfAnnotatorModal } from './PdfAnnotatorModal'
import type { ExtraImage, ProcessResult } from '@/types'

type AlternativeLetter = 'A' | 'B' | 'C' | 'D' | 'E'
type ForeignLanguage = 'ingles' | 'espanhol'

interface ImageGalleryProps {
  result: ProcessResult
  approvedImages: Record<string, boolean>
  customImages: Record<string, string>
  reassignments: Record<string, number>
  alternativeMeta: Record<
    string,
    { isAlternative: boolean; alternativeLetter: AlternativeLetter | null }
  >
  foreignLanguageMeta: Record<number, ForeignLanguage>
  extraImages: ExtraImage[]
  questionNumbers: number[]
  onToggleApprove: (key: string, approved: boolean) => void
  onSaveCustomWithQn: (
    originalKey: string,
    base64: string,
    newQn: number,
    isAlternative: boolean,
    alternativeLetter: AlternativeLetter | null,
  ) => void
  onResetCustom: (key: string) => void
  onAddExtraImage: (
    qn: number,
    base64: string,
    isAlternative: boolean,
    alternativeLetter: AlternativeLetter | null,
  ) => void
  onAddExtraImages: (images: ExtraImage[]) => void
  onRemoveExtraImage: (key: string) => void
  onSetForeignLanguage: (qn: number, lang: ForeignLanguage | null) => void
}

type GalleryItem = {
  key: string
  effectiveQn: number
  originalQn?: number
  idx: number
  data: string
  isExtra: boolean
  originalKey: string
  sourcePages: number[]
}

type EditingState = {
  key: string
  originalQn: number
  effectiveQn: number
  idx: number
  isExtra: boolean
}

export function ImageGallery({
  result,
  approvedImages,
  customImages,
  reassignments,
  alternativeMeta,
  foreignLanguageMeta,
  extraImages,
  questionNumbers,
  onToggleApprove,
  onSaveCustomWithQn,
  onResetCustom,
  onAddExtraImage,
  onAddExtraImages,
  onRemoveExtraImage,
  onSetForeignLanguage,
}: ImageGalleryProps) {
  const [editing, setEditing] = useState<EditingState | null>(null)
  const [addingNew, setAddingNew] = useState(false)
  const [showAnnotator, setShowAnnotator] = useState(false)

  const merged: GalleryItem[] = []

  const sortedQns = Object.keys(result.images_by_question)
    .map(Number)
    .sort((a, b) => a - b)

  for (const qn of sortedQns) {
    const imgs = result.images_by_question[String(qn)]
    imgs.forEach((img, idx) => {
      const key = `${qn}_${idx}`
      const effectiveQn = reassignments[key] ?? qn
      merged.push({
        key,
        effectiveQn,
        originalQn: effectiveQn !== qn ? qn : undefined,
        idx,
        data: customImages[key] ?? img.data,
        isExtra: false,
        originalKey: key,
        sourcePages: result.qn_to_pages[String(qn)] ?? [1],
      })
    })
  }

  for (const extra of extraImages) {
    merged.push({
      key: extra.key,
      effectiveQn: extra.qn,
      idx: extra.idx,
      data: extra.data,
      isExtra: true,
      originalKey: extra.key,
      sourcePages: [],
    })
  }

  merged.sort((a, b) =>
    a.effectiveQn !== b.effectiveQn ? a.effectiveQn - b.effectiveQn : a.idx - b.idx,
  )

  return (
    <>
      <div className="mb-3 flex justify-end gap-2">
        <Button
          size="sm"
          variant="outline"
          onClick={() => setShowAnnotator(true)}
          className="border-[#334155] bg-transparent text-xs text-[#94A3B8] hover:border-[#6366F1] hover:text-[#F1F5F9]"
        >
          Anotar PDF
        </Button>
        <Button
          size="sm"
          variant="outline"
          onClick={() => setAddingNew(true)}
          className="border-[#334155] bg-transparent text-xs text-[#94A3B8] hover:border-[#6366F1] hover:text-[#F1F5F9]"
        >
          + Adicionar imagem
        </Button>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
        {merged.map((item) => (
          <ImageCard
            key={item.key}
            qn={item.effectiveQn}
            idx={item.idx}
            imageData={item.data}
            isApproved={approvedImages[item.key] ?? true}
            isEdited={item.key in customImages}
            isExtra={item.isExtra}
            originalQn={item.originalQn}
            alternative={
              item.isExtra
                ? (extraImages.find((e) => e.key === item.key)?.alternative_letter ?? '')
                : (alternativeMeta[item.originalKey]?.isAlternative
                    ? (alternativeMeta[item.originalKey]?.alternativeLetter ?? '')
                    : '')
            }
            foreignLanguage={foreignLanguageMeta[item.effectiveQn] ?? null}
            onToggleApprove={(v) => onToggleApprove(item.key, v)}
            onEdit={() =>
              setEditing({
                key: item.originalKey,
                originalQn: item.originalQn ?? item.effectiveQn,
                effectiveQn: item.effectiveQn,
                idx: item.idx,
                isExtra: item.isExtra,
              })
            }
            onRemove={item.isExtra ? () => onRemoveExtraImage(item.key) : undefined}
            onSetForeignLanguage={(lang) => onSetForeignLanguage(item.effectiveQn, lang)}
          />
        ))}
      </div>

      {editing && !editing.isExtra && (
        <CropModal
          open
          onClose={() => setEditing(null)}
          sessionId={result.session_id}
          defaultQn={editing.effectiveQn}
          defaultIsAlternative={Boolean(alternativeMeta[editing.key]?.isAlternative)}
          defaultAlternativeLetter={alternativeMeta[editing.key]?.alternativeLetter ?? null}
          imgIdx={editing.idx}
          sourcePages={result.qn_to_pages[String(editing.originalQn)] ?? [1]}
          totalPages={result.total_pages}
          onSave={(base64, newQn, isAlternative, alternativeLetter) => {
            onSaveCustomWithQn(editing.key, base64, newQn, isAlternative, alternativeLetter)
            setEditing(null)
          }}
          onReset={() => {
            onResetCustom(editing.key)
          }}
        />
      )}

      {editing && editing.isExtra && (
        <CropModal
          open
          onClose={() => setEditing(null)}
          sessionId={result.session_id}
          defaultQn={editing.effectiveQn}
          defaultIsAlternative={Boolean(extraImages.find((e) => e.key === editing.key)?.is_alternative)}
          defaultAlternativeLetter={extraImages.find((e) => e.key === editing.key)?.alternative_letter ?? null}
          imgIdx={editing.idx}
          sourcePages={[]}
          totalPages={result.total_pages}
          isNew
          onSave={(base64, newQn, isAlternative, alternativeLetter) => {
            onRemoveExtraImage(editing.key)
            onAddExtraImage(newQn, base64, isAlternative, alternativeLetter)
            setEditing(null)
          }}
          onReset={() => {}}
        />
      )}

      {addingNew && (
        <CropModal
          open
          onClose={() => setAddingNew(false)}
          sessionId={result.session_id}
          defaultQn={1}
          defaultIsAlternative={false}
          defaultAlternativeLetter={null}
          imgIdx={0}
          sourcePages={[]}
          totalPages={result.total_pages}
          isNew
          onSave={(base64, qn, isAlternative, alternativeLetter) => {
            onAddExtraImage(qn, base64, isAlternative, alternativeLetter)
            setAddingNew(false)
          }}
          onReset={() => {}}
        />
      )}

      {showAnnotator && (
        <PdfAnnotatorModal
          sessionId={result.session_id}
          totalPages={result.total_pages}
          questionNumbers={questionNumbers}
          onSave={(images) => {
            onAddExtraImages(images)
            setShowAnnotator(false)
          }}
          onClose={() => setShowAnnotator(false)}
        />
      )}
    </>
  )
}
