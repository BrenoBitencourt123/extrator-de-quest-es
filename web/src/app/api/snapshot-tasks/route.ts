import fs from 'node:fs/promises';
import path from 'node:path';

import { NextRequest, NextResponse } from 'next/server';
import sharp from 'sharp';

import type { SnapshotKind, SnapshotTask } from '@/lib/types/snapshots';

export const runtime = 'nodejs';

type QuestionsPayload = {
  questions: Array<{
    question_number?: number;
    statement?: string;
    raw_block?: string;
    alternatives?: Array<{ label: string; text: string }>;
    source_pages?: number[];
  }>;
};

type ImageRecord = {
  questionNumber: number;
  imageIndex: number;
  fileName: string;
  relativePath: string;
  width: number;
  height: number;
};

const MIN_PREVIEW_AREA = 5000;
const MIN_PREVIEW_WIDTH = 80;
const MIN_PREVIEW_HEIGHT = 40;

function repoRoot(): string {
  const cwd = process.cwd();
  if (cwd.endsWith(`${path.sep}web`)) return path.resolve(cwd, '..');
  return cwd;
}

function outputFolderFromPdfId(pdfId: string): string {
  const match = pdfId.match(/^enem-(\d{4})-dia([12])$/i);
  if (match) {
    return `enem_${match[1]}_dia_${match[2]}`;
  }
  return pdfId.replace(/-/g, '_');
}

function normalizeForMatch(text: string): string {
  return text
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
}

function inferKind(question: QuestionsPayload['questions'][number]): SnapshotKind {
  const block = `${question.statement ?? ''}\n${question.raw_block ?? ''}`;
  const normalized = normalizeForMatch(block);
  if (normalized.includes('tabela') || normalized.includes('quadro')) return 'table';
  if ((question.alternatives?.length ?? 0) === 0) return 'options';
  return 'figure';
}

function sortByQuestionAndIndex(a: ImageRecord, b: ImageRecord): number {
  if (a.questionNumber !== b.questionNumber) return a.questionNumber - b.questionNumber;
  return a.imageIndex - b.imageIndex;
}

async function readImages(imagesDir: string, relBaseDir: string): Promise<ImageRecord[]> {
  const names = await fs.readdir(imagesDir);
  const records: ImageRecord[] = [];

  for (const fileName of names) {
    const match = fileName.match(/^questao\s+(\d+)(?:_(\d+))?\.(png|jpg|jpeg)$/i);
    if (!match) continue;

    const questionNumber = Number(match[1]);
    const imageIndex = Number(match[2] ?? 1);
    const absolutePath = path.join(imagesDir, fileName);
    const metadata = await sharp(absolutePath).metadata();
    const width = metadata.width ?? 0;
    const height = metadata.height ?? 0;
    const area = width * height;

    if (width < MIN_PREVIEW_WIDTH || height < MIN_PREVIEW_HEIGHT || area < MIN_PREVIEW_AREA) {
      continue;
    }

    records.push({
      questionNumber,
      imageIndex,
      fileName,
      relativePath: path.posix.join(relBaseDir.replace(/\\/g, '/'), fileName),
      width,
      height,
    });
  }

  records.sort(sortByQuestionAndIndex);
  return records;
}

export async function GET(request: NextRequest) {
  const pdfId = request.nextUrl.searchParams.get('pdfId')?.trim() || 'enem-2020-dia2';
  const folderName = outputFolderFromPdfId(pdfId);
  const root = repoRoot();
  const outputDir = path.join(root, 'outputs', folderName);
  const imagesDir = path.join(outputDir, 'images');
  const questionsPath = path.join(outputDir, 'questions.json');

  try {
    const [questionsRaw, imageRecords] = await Promise.all([
      fs.readFile(questionsPath, 'utf8'),
      readImages(imagesDir, path.posix.join('outputs', folderName, 'images')),
    ]);

    const payload = JSON.parse(questionsRaw) as QuestionsPayload;
    const questionsByNumber = new Map<number, QuestionsPayload['questions'][number]>();
    for (const question of payload.questions ?? []) {
      if (!question.question_number) continue;
      questionsByNumber.set(question.question_number, question);
    }

    const tasks: SnapshotTask[] = imageRecords.map((record) => {
      const question = questionsByNumber.get(record.questionNumber);
      const page = question?.source_pages?.[0] ?? 1;
      const kind = question ? inferKind(question) : 'figure';
      const suffix = record.imageIndex > 1 ? `_${record.imageIndex}` : '';
      const id = `task-${String(record.questionNumber).padStart(3, '0')}${suffix}`;

      return {
        id,
        pdfId,
        page,
        questionNumber: record.questionNumber,
        kind,
        status: 'pending',
        sourceImagePath: record.relativePath,
        suggestions: [{ id: 's1', bboxNormalized: { x: 0.01, y: 0.01, width: 0.98, height: 0.98 }, score: 1 }],
        selectedSuggestionId: 's1',
      };
    });

    return NextResponse.json({
      tasks,
      total: tasks.length,
      pdfId,
      source: {
        questionsPath: path.relative(root, questionsPath).replace(/\\/g, '/'),
        imagesDir: path.relative(root, imagesDir).replace(/\\/g, '/'),
      },
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Unknown error';
    return NextResponse.json(
      { error: `Could not load snapshot tasks for ${pdfId}: ${message}` },
      { status: 500 },
    );
  }
}
