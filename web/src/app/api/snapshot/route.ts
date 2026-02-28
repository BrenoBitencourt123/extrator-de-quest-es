import fs from 'node:fs/promises';
import path from 'node:path';

import { NextRequest, NextResponse } from 'next/server';
import sharp from 'sharp';

import { normalizeBBox, normalizedToPixels, isValidBBox } from '@/lib/snapshots/bbox';
import { resolvePageImage } from '@/lib/snapshots/pageImageResolver';
import { getSupabaseServerClient } from '@/lib/supabase/serverClient';
import type { BBoxNormalized, SnapshotKind } from '@/lib/types/snapshots';

export const runtime = 'nodejs';

type SnapshotRequest = {
  pdfId: string;
  page: number;
  bboxNormalized: BBoxNormalized;
  kind: SnapshotKind;
  questionNumber: number;
  outputPath?: string;
  pageImageUrl?: string;
};

function normalizePath(input: string): string {
  return input.replace(/\\/g, '/').replace(/^\/+/, '');
}

async function readImageFromUrl(request: NextRequest, url: string): Promise<Buffer> {
  const isAbsolute = /^https?:\/\//i.test(url);
  const finalUrl = isAbsolute ? url : new URL(url, request.nextUrl.origin).toString();

  const response = await fetch(finalUrl);
  if (!response.ok) {
    throw new Error(`Cannot fetch page image from URL: ${response.status}`);
  }

  return Buffer.from(await response.arrayBuffer());
}

export async function POST(request: NextRequest) {
  let body: SnapshotRequest;

  try {
    body = (await request.json()) as SnapshotRequest;
  } catch {
    return NextResponse.json({ error: 'Invalid JSON body.' }, { status: 400 });
  }

  if (!body?.pdfId || !body?.questionNumber || !body?.page || !body?.bboxNormalized || !body?.kind) {
    return NextResponse.json({ error: 'Missing required fields.' }, { status: 400 });
  }

  const normalized = normalizeBBox(body.bboxNormalized);
  if (!isValidBBox(normalized)) {
    return NextResponse.json({ error: 'Invalid bboxNormalized.' }, { status: 400 });
  }

  try {
    let baseImageBuffer: Buffer;

    if (body.pageImageUrl) {
      baseImageBuffer = await readImageFromUrl(request, body.pageImageUrl);
    } else {
      const resolved = await resolvePageImage(body.pdfId, body.page);
      if (!resolved) {
        return NextResponse.json({ error: 'Page image not found for given pdfId/page.' }, { status: 404 });
      }
      baseImageBuffer = await fs.readFile(resolved.absolutePath);
    }

    const meta = await sharp(baseImageBuffer).metadata();
    if (!meta.width || !meta.height) {
      return NextResponse.json({ error: 'Could not read image dimensions.' }, { status: 500 });
    }

    const cropPixels = normalizedToPixels(normalized, meta.width, meta.height);
    const croppedPng = await sharp(baseImageBuffer)
      .extract({ left: cropPixels.x, top: cropPixels.y, width: cropPixels.width, height: cropPixels.height })
      .png({ compressionLevel: 9 })
      .toBuffer();

    const now = new Date();
    const autoPath = `${body.pdfId}/q${String(body.questionNumber).padStart(3, '0')}_p${body.page}_${now
      .toISOString()
      .replace(/[\W]/g, '')}.png`;
    const storagePath = normalizePath(body.outputPath?.trim() || autoPath);

    const supabase = getSupabaseServerClient();
    const { error: uploadError } = await supabase.storage
      .from('question-images')
      .upload(storagePath, croppedPng, {
        contentType: 'image/png',
        upsert: true,
      });

    if (uploadError) {
      return NextResponse.json(
        {
          error: uploadError.message,
          errorCode: 'UPLOAD_FAILED',
        },
        { status: 500 },
      );
    }

    const { data } = supabase.storage.from('question-images').getPublicUrl(storagePath);

    return NextResponse.json({
      url: data.publicUrl,
      storagePath,
      width: cropPixels.width,
      height: cropPixels.height,
      todo: 'TODO: migrar recorte para imagem de página renderizada em 300dpi no backend.',
    });
  } catch (error) {
    const message = error instanceof Error ? error.message : 'Unknown error';
    return NextResponse.json(
      {
        error: message,
        errorCode: 'SNAPSHOT_PROCESSING_FAILED',
      },
      { status: 500 },
    );
  }
}

