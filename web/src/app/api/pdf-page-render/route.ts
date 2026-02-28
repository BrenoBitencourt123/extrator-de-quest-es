import fs from 'node:fs/promises';
import path from 'node:path';

import { NextRequest, NextResponse } from 'next/server';

import { buildPageImageUrl, resolveImageByRelativePath, resolvePageImage } from '@/lib/snapshots/pageImageResolver';

export const runtime = 'nodejs';

type RenderResponse = {
  pageImageUrl: string;
  source: 'local-mock' | 'remote';
  width?: number;
  height?: number;
  todo?: string;
};

export async function GET(request: NextRequest) {
  const params = request.nextUrl.searchParams;
  const pdfId = params.get('pdfId')?.trim() ?? '';
  const page = Number(params.get('page') ?? NaN);
  const dpi = Number(params.get('dpi') ?? 150);
  const mode = params.get('mode');
  const imagePath = params.get('imagePath')?.trim() ?? '';

  if (!pdfId || !Number.isFinite(page) || page <= 0) {
    return NextResponse.json(
      { error: 'Invalid query. Expected pdfId and page.' },
      { status: 400 },
    );
  }

  const resolved = imagePath ? await resolveImageByRelativePath(imagePath) : await resolvePageImage(pdfId, page);
  if (!resolved) {
    return NextResponse.json(
      {
        error: imagePath
          ? `No image available for imagePath=${imagePath}`
          : `No mock page image available for pdfId=${pdfId} page=${page}`,
        todo: 'TODO: integrar render real de página PDF em 300dpi.',
      },
      { status: 404 },
    );
  }

  if (mode === 'image') {
    const image = await fs.readFile(resolved.absolutePath);
    const ext = path.extname(resolved.absolutePath).toLowerCase();
    const contentType = ext === '.jpg' || ext === '.jpeg' ? 'image/jpeg' : 'image/png';

    return new NextResponse(image, {
      status: 200,
      headers: {
        'Content-Type': contentType,
        'Cache-Control': 'public, max-age=300',
      },
    });
  }

  const payload: RenderResponse = {
    pageImageUrl: buildPageImageUrl(pdfId, page, dpi),
    source: 'local-mock',
    width: resolved.width,
    height: resolved.height,
    todo: 'TODO: trocar local-mock por renderização real do PDF em alta resolução (300dpi).',
  };

  return NextResponse.json(payload);
}

