'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import type { CSSProperties } from 'react';
import Cropper from 'react-easy-crop';
import type { Area, MediaSize } from 'react-easy-crop';

import { normalizeBBox } from '@/lib/snapshots/bbox';
import type { BBoxNormalized, SnapshotTask } from '@/lib/types/snapshots';

type SnapshotEditorProps = {
  task: SnapshotTask;
  pageImageUrl?: string;
  pageLoading: boolean;
  pageError?: string;
  activeSuggestionIndex: number;
  currentBBox: BBoxNormalized;
  submitting: boolean;
  errorMessage?: string;
  onBBoxChange: (bbox: BBoxNormalized) => void;
  onSuggestionPrev: () => void;
  onSuggestionNext: () => void;
  onReset: () => void;
  onMarkNeedsReview: () => void;
  onConfirm: () => void;
};

export function SnapshotEditor({
  task,
  pageImageUrl,
  pageLoading,
  pageError,
  activeSuggestionIndex,
  currentBBox,
  submitting,
  errorMessage,
  onBBoxChange,
  onSuggestionPrev,
  onSuggestionNext,
  onReset,
  onMarkNeedsReview,
  onConfirm,
}: SnapshotEditorProps) {
  const EPSILON = 0.0005;
  const [crop, setCrop] = useState({ x: 0, y: 0 });
  const [zoom, setZoom] = useState(1);
  const [mediaSize, setMediaSize] = useState<MediaSize | null>(null);
  const [remountSeed, setRemountSeed] = useState(0);
  const lastEmittedBBoxRef = useRef<BBoxNormalized | null>(null);

  const hasMeaningfulChange = (a: BBoxNormalized, b: BBoxNormalized) =>
    Math.abs(a.x - b.x) > EPSILON ||
    Math.abs(a.y - b.y) > EPSILON ||
    Math.abs(a.width - b.width) > EPSILON ||
    Math.abs(a.height - b.height) > EPSILON;

  const initialArea = useMemo(
    () => ({
      x: currentBBox.x * 100,
      y: currentBBox.y * 100,
      width: currentBBox.width * 100,
      height: currentBBox.height * 100,
    }),
    [currentBBox.height, currentBBox.width, currentBBox.x, currentBBox.y],
  );

  const aspect = useMemo(() => {
    if (currentBBox.height <= 0) return 1;
    return currentBBox.width / currentBBox.height;
  }, [currentBBox.height, currentBBox.width]);

  useEffect(() => {
    setRemountSeed((value) => value + 1);
    setZoom(1);
  }, [task.id, activeSuggestionIndex]);

  useEffect(() => {
    lastEmittedBBoxRef.current = currentBBox;
  }, [currentBBox.height, currentBBox.width, currentBBox.x, currentBBox.y]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Enter' && !submitting) {
        event.preventDefault();
        onConfirm();
        return;
      }

      if (!mediaSize) return;

      const multiplier = event.shiftKey ? 10 : 1;
      const stepX = multiplier / mediaSize.naturalWidth;
      const stepY = multiplier / mediaSize.naturalHeight;

      let next = { ...currentBBox };
      if (event.key === 'ArrowLeft') next = { ...next, x: next.x - stepX };
      if (event.key === 'ArrowRight') next = { ...next, x: next.x + stepX };
      if (event.key === 'ArrowUp') next = { ...next, y: next.y - stepY };
      if (event.key === 'ArrowDown') next = { ...next, y: next.y + stepY };

      const changed =
        next.x !== currentBBox.x ||
        next.y !== currentBBox.y ||
        next.width !== currentBBox.width ||
        next.height !== currentBBox.height;

      if (changed) {
        event.preventDefault();
        onBBoxChange(normalizeBBox(next));
        setRemountSeed((value) => value + 1);
      }
    }

    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [currentBBox, mediaSize, onBBoxChange, onConfirm, submitting]);

  return (
    <div style={{ display: 'grid', gap: 12 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <h2 style={{ margin: 0, fontSize: 17 }}>
          Q{task.questionNumber} - page {task.page} - {task.kind}
        </h2>
        <span style={{ fontSize: 12, color: '#6b7280' }}>
          Sugestão {activeSuggestionIndex + 1}/{task.suggestions.length}
        </span>
      </div>

      <div
        style={{
          border: '1px solid #d1d5db',
          borderRadius: 10,
          overflow: 'hidden',
          background: '#0b1020',
          minHeight: 420,
          position: 'relative',
        }}
      >
        {pageLoading ? (
          <div style={centeredTextStyle}>Carregando preview da página...</div>
        ) : pageError ? (
          <div style={centeredTextStyle}>Erro no preview: {pageError}</div>
        ) : pageImageUrl ? (
          <div style={{ position: 'relative', width: '100%', height: 480 }}>
            <Cropper
              key={`${task.id}:${activeSuggestionIndex}:${remountSeed}`}
              image={pageImageUrl}
              crop={crop}
              zoom={zoom}
              aspect={Number.isFinite(aspect) && aspect > 0 ? aspect : 1}
              minZoom={1}
              maxZoom={2}
              restrictPosition
              onCropChange={setCrop}
              onZoomChange={setZoom}
              initialCroppedAreaPercentages={initialArea}
              onCropComplete={(croppedArea: Area) => {
                const next = normalizeBBox({
                  x: croppedArea.x / 100,
                  y: croppedArea.y / 100,
                  width: croppedArea.width / 100,
                  height: croppedArea.height / 100,
                });
                const lastEmitted = lastEmittedBBoxRef.current;
                if (lastEmitted && !hasMeaningfulChange(next, lastEmitted)) return;
                if (!hasMeaningfulChange(next, currentBBox)) return;
                lastEmittedBBoxRef.current = next;
                onBBoxChange(next);
              }}
              onMediaLoaded={(size) => setMediaSize(size)}
            />
          </div>
        ) : (
          <div style={centeredTextStyle}>Sem imagem de preview.</div>
        )}
      </div>

      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
        <button type="button" onClick={onSuggestionPrev} style={neutralButtonStyle}>
          Sugestão anterior
        </button>
        <button type="button" onClick={onSuggestionNext} style={neutralButtonStyle}>
          Próxima sugestão
        </button>
        <button type="button" onClick={onReset} style={neutralButtonStyle}>
          Reset
        </button>
        <button type="button" onClick={onMarkNeedsReview} style={warnButtonStyle}>
          Marcar como precisa revisão
        </button>
        <button type="button" onClick={onConfirm} disabled={submitting || pageLoading} style={primaryButtonStyle}>
          {submitting ? 'Enviando...' : 'Confirmar & Upload'}
        </button>
      </div>

      <div style={{ fontSize: 12, color: '#4b5563' }}>
        BBox atual: x={currentBBox.x} y={currentBBox.y} w={currentBBox.width} h={currentBBox.height}
      </div>
      <div style={{ fontSize: 12, color: '#6b7280' }}>
        Atalhos: Enter confirma; setas movem 1px; Shift+setas movem 10px. TODO: adicionar hotkeys para resize do crop.
      </div>

      {errorMessage ? <div style={{ color: '#b91c1c', fontSize: 13 }}>Erro: {errorMessage}</div> : null}
    </div>
  );
}

const centeredTextStyle: CSSProperties = {
  position: 'absolute',
  inset: 0,
  display: 'grid',
  placeItems: 'center',
  color: '#cbd5e1',
  fontSize: 14,
};

const neutralButtonStyle: CSSProperties = {
  border: '1px solid #d1d5db',
  borderRadius: 8,
  background: 'white',
  color: '#111827',
  padding: '8px 10px',
  fontSize: 13,
  fontWeight: 600,
};

const warnButtonStyle: CSSProperties = {
  ...neutralButtonStyle,
  border: '1px solid #f59e0b',
  background: '#fffbeb',
  color: '#b45309',
};

const primaryButtonStyle: CSSProperties = {
  ...neutralButtonStyle,
  border: '1px solid #2563eb',
  background: '#2563eb',
  color: 'white',
};
