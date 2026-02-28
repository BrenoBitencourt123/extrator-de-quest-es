export interface Alternative {
  label: string
  text: string
}

export interface QuestionImage {
  url: string
  position: string
  width: number | null
  height: number | null
  local_path: string | null
}

export interface ExtractedQuestion {
  question_number: number | null
  statement: string
  alternatives: Alternative[]
  source_pages: number[]
  raw_block: string
  confidence: number
  images: QuestionImage[]
}

export interface QuestionsPayload {
  file_name: string
  processed_at: string
  total_pages: number
  total_questions: number
  questions: ExtractedQuestion[]
}

export interface ImageItem {
  data: string // base64 PNG
}

export interface ProcessResult {
  session_id: string
  questions: ExtractedQuestion[]
  images_by_question: Record<string, ImageItem[]>
  payload: QuestionsPayload
  txt_output: string
  atlas_json: string
  qn_to_pages: Record<string, number[]>
  total_pages: number
  total_chars: number
}

export interface UploadImageItem {
  qn: number
  idx: number
  data: string // base64 PNG
  source_qn?: number
  source_idx?: number
  is_alternative?: boolean
  alternative_letter?: 'A' | 'B' | 'C' | 'D' | 'E' | null
}

export interface UploadResult {
  urls: Array<{
    qn: number
    idx: number
    url: string
    source_qn?: number
    source_idx?: number
    is_alternative?: boolean
    alternative_letter?: 'A' | 'B' | 'C' | 'D' | 'E' | null
  }>
}

export interface ExtraImage {
  key: string   // "extra_<timestamp>"
  qn: number
  idx: number
  data: string  // base64 PNG
  is_alternative?: boolean
  alternative_letter?: 'A' | 'B' | 'C' | 'D' | 'E' | null
}
