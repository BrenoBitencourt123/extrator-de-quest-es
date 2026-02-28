export type SnapshotKind = 'figure' | 'options' | 'table' | 'other';
export type SnapshotStatus = 'pending' | 'done' | 'needs_review' | 'error';

export type BBoxNormalized = {
  x: number;
  y: number;
  width: number;
  height: number;
};

export type SnapshotSuggestion = {
  id: string;
  bboxNormalized: BBoxNormalized;
  score?: number;
};

export type SnapshotFinal = {
  bboxNormalized: BBoxNormalized;
  url?: string;
  storagePath?: string;
};

export type SnapshotTask = {
  id: string;
  pdfId: string;
  page: number;
  questionNumber: number;
  kind: SnapshotKind;
  status: SnapshotStatus;
  sourceImagePath?: string;
  suggestions: SnapshotSuggestion[];
  selectedSuggestionId?: string;
  final?: SnapshotFinal;
  notes?: string;
};

export type SnapshotTaskUpdate = Pick<
  SnapshotTask,
  'id' | 'status' | 'selectedSuggestionId' | 'final' | 'notes'
>;

export const SNAPSHOT_STATUSES: SnapshotStatus[] = [
  'pending',
  'done',
  'needs_review',
  'error',
];

