import type { BBoxNormalized } from '@/lib/types/snapshots';

export type PixelBox = {
  x: number;
  y: number;
  width: number;
  height: number;
};

const precision = 6;

export function clamp01(value: number): number {
  if (Number.isNaN(value)) return 0;
  return Math.min(1, Math.max(0, value));
}

export function normalizeBBox(input: BBoxNormalized): BBoxNormalized {
  const x = clamp01(input.x);
  const y = clamp01(input.y);
  const width = clamp01(input.width);
  const height = clamp01(input.height);

  const adjustedWidth = clamp01(Math.min(width, 1 - x));
  const adjustedHeight = clamp01(Math.min(height, 1 - y));

  return {
    x: Number(x.toFixed(precision)),
    y: Number(y.toFixed(precision)),
    width: Number(adjustedWidth.toFixed(precision)),
    height: Number(adjustedHeight.toFixed(precision)),
  };
}

export function isValidBBox(input: BBoxNormalized): boolean {
  if (input.width <= 0 || input.height <= 0) return false;
  if (input.x < 0 || input.y < 0) return false;
  if (input.x + input.width > 1) return false;
  if (input.y + input.height > 1) return false;
  return true;
}

export function normalizedToPixels(box: BBoxNormalized, width: number, height: number): PixelBox {
  const safe = normalizeBBox(box);
  return {
    x: Math.round(safe.x * width),
    y: Math.round(safe.y * height),
    width: Math.max(1, Math.round(safe.width * width)),
    height: Math.max(1, Math.round(safe.height * height)),
  };
}

export function pixelsToNormalized(box: PixelBox, width: number, height: number): BBoxNormalized {
  const normalized: BBoxNormalized = {
    x: width > 0 ? box.x / width : 0,
    y: height > 0 ? box.y / height : 0,
    width: width > 0 ? box.width / width : 0,
    height: height > 0 ? box.height / height : 0,
  };
  return normalizeBBox(normalized);
}

