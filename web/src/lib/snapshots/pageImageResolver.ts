import path from 'node:path';
import fs from 'node:fs/promises';
import fsSync from 'node:fs';

import sharp from 'sharp';

import { getLocalImageRelativePath } from '@/lib/mock/pageImageMap';

export type ResolvedPageImage = {
  absolutePath: string;
  relativePath: string;
  width?: number;
  height?: number;
};

function resolveRepoRoot(): string {
  const cwd = process.cwd();
  const directOutputs = path.join(cwd, 'outputs');
  if (fsSync.existsSync(directOutputs)) {
    return cwd;
  }

  return path.resolve(cwd, '..');
}

export async function resolvePageImage(pdfId: string, page: number): Promise<ResolvedPageImage | null> {
  const rel = getLocalImageRelativePath(pdfId, page);
  if (!rel) return null;

  const repoRoot = resolveRepoRoot();
  const absolutePath = path.join(repoRoot, rel);

  try {
    await fs.access(absolutePath);
  } catch {
    return null;
  }

  const metadata = await sharp(absolutePath).metadata();
  return {
    absolutePath,
    relativePath: rel.replace(/\\/g, '/'),
    width: metadata.width,
    height: metadata.height,
  };
}

export async function resolveImageByRelativePath(relativePath: string): Promise<ResolvedPageImage | null> {
  const normalized = relativePath.replace(/\\/g, '/').replace(/^\/+/, '');
  if (!normalized) return null;

  const repoRoot = resolveRepoRoot();
  const absolutePath = path.join(repoRoot, normalized);

  try {
    await fs.access(absolutePath);
  } catch {
    return null;
  }

  const metadata = await sharp(absolutePath).metadata();
  return {
    absolutePath,
    relativePath: normalized,
    width: metadata.width,
    height: metadata.height,
  };
}

export function buildPageImageUrl(pdfId: string, page: number, dpi = 150): string {
  const params = new URLSearchParams({
    pdfId,
    page: String(page),
    dpi: String(dpi),
    mode: 'image',
  });
  return `/api/pdf-page-render?${params.toString()}`;
}

