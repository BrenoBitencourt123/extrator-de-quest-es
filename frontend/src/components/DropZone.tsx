import { Upload } from 'lucide-react'
import { useRef } from 'react'

interface DropZoneProps {
  onFile: (file: File) => void
  fileName?: string
}

export function DropZone({ onFile, fileName }: DropZoneProps) {
  const inputRef = useRef<HTMLInputElement>(null)

  function handleDrop(e: React.DragEvent) {
    e.preventDefault()
    const file = e.dataTransfer.files[0]
    if (file?.type === 'application/pdf') onFile(file)
  }

  function handleChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (file) onFile(file)
  }

  return (
    <div
      onDrop={handleDrop}
      onDragOver={(e) => e.preventDefault()}
      onClick={() => inputRef.current?.click()}
      className="cursor-pointer rounded-xl border-2 border-dashed border-[#334155] bg-[#1E293B] p-8 text-center transition-colors hover:border-[#6366F1]"
    >
      <input
        ref={inputRef}
        type="file"
        accept=".pdf"
        className="hidden"
        onChange={handleChange}
      />
      <Upload className="mx-auto mb-3 h-8 w-8 text-[#64748B]" />
      {fileName ? (
        <div>
          <p className="text-sm font-medium text-[#F1F5F9]">{fileName}</p>
          <p className="mt-1 text-xs text-[#64748B]">Clique para trocar o arquivo</p>
        </div>
      ) : (
        <div>
          <p className="text-sm font-medium text-[#F1F5F9]">
            Arraste o PDF aqui ou clique para selecionar
          </p>
          <p className="mt-1 text-xs text-[#64748B]">Apenas arquivos .pdf</p>
        </div>
      )}
    </div>
  )
}
