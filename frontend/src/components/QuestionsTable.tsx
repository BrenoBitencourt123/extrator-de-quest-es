import { useState } from 'react'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import type { ExtractedQuestion } from '@/types'

interface QuestionsTableProps {
  questions: ExtractedQuestion[]
  imageCount: Record<number, number>
}

export function QuestionsTable({ questions, imageCount }: QuestionsTableProps) {
  const [expanded, setExpanded] = useState(false)
  const collapsedRows = 12
  const visibleQuestions = expanded ? questions : questions.slice(0, collapsedRows)
  const hiddenCount = Math.max(questions.length - visibleQuestions.length, 0)

  return (
    <div className="overflow-hidden rounded-xl border border-[#334155]">
      <div className="flex items-center justify-between border-b border-[#334155] bg-[#0B1220] px-3 py-2">
        <p className="text-xs text-[#94A3B8]">
          {visibleQuestions.length} de {questions.length} questoes exibidas
        </p>
        {questions.length > collapsedRows && (
          <button
            type="button"
            onClick={() => setExpanded((prev) => !prev)}
            className="rounded-md border border-[#334155] px-2 py-1 text-xs text-[#CBD5E1] hover:bg-[#1E293B]"
          >
            {expanded ? 'Minimizar tabela' : 'Ver tabela completa'}
          </button>
        )}
      </div>

      <div className={expanded ? 'max-h-[520px] overflow-auto' : 'overflow-auto'}>
        <Table>
          <TableHeader>
            <TableRow className="border-[#334155] bg-[#1E293B] hover:bg-[#1E293B]">
              <TableHead className="text-[#64748B]">Status</TableHead>
              <TableHead className="text-[#64748B]">Questao</TableHead>
              <TableHead className="text-[#64748B]">Paginas</TableHead>
              <TableHead className="text-[#64748B]">Alternativas</TableHead>
              <TableHead className="text-[#64748B]">Imagens</TableHead>
              <TableHead className="text-[#64748B]">Confianca</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {visibleQuestions.map((q, idx) => {
              const nAlts = q.alternatives.length
              const status = nAlts === 5 ? 'OK' : nAlts > 0 ? '!' : 'o'
              const statusColor =
                nAlts === 5 ? 'text-emerald-400' : nAlts > 0 ? 'text-amber-400' : 'text-[#64748B]'
              return (
                <TableRow
                  key={`${q.question_number}_${idx}`}
                  className="border-[#1E293B] bg-transparent hover:bg-[#1E293B]/50"
                >
                  <TableCell className={`font-mono font-bold ${statusColor}`}>{status}</TableCell>
                  <TableCell className="font-medium text-[#F1F5F9]">{q.question_number}</TableCell>
                  <TableCell className="text-[#94A3B8]">{q.source_pages.join(', ')}</TableCell>
                  <TableCell className="text-[#94A3B8]">{nAlts}</TableCell>
                  <TableCell className="text-[#94A3B8]">
                    {imageCount[q.question_number ?? -1] ?? 0}
                  </TableCell>
                  <TableCell className="text-[#94A3B8]">{q.confidence}</TableCell>
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
      </div>

      {!expanded && hiddenCount > 0 && (
        <div className="border-t border-[#334155] bg-[#0B1220] px-3 py-2 text-xs text-[#64748B]">
          + {hiddenCount} linhas ocultas
        </div>
      )}
    </div>
  )
}
