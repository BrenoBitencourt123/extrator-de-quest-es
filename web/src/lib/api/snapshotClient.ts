import type { BBoxNormalized, SnapshotKind } from '@/lib/types/snapshots';

export type SnapshotRequest = {
  pdfId: string;
  page: number;
  bboxNormalized: BBoxNormalized;
  kind: SnapshotKind;
  questionNumber: number;
  outputPath?: string;
  pageImageUrl?: string;
};

export type SnapshotResponse = {
  url: string;
  storagePath: string;
  width: number;
  height: number;
};

export async function createSnapshot(payload: SnapshotRequest): Promise<SnapshotResponse> {
  const response = await fetch('/api/snapshot', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload),
  });

  const body = await response.json();
  if (!response.ok) {
    throw new Error(body?.error ?? 'Erro ao gerar snapshot');
  }

  return body as SnapshotResponse;
}

