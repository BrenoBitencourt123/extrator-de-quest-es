'use client';

import type { CSSProperties } from 'react';

type UploadResultCardProps = {
  url?: string;
  storagePath?: string;
};

export function UploadResultCard({ url, storagePath }: UploadResultCardProps) {
  if (!url && !storagePath) return null;

  return (
    <div
      style={{
        border: '1px solid #e5e7eb',
        borderRadius: 10,
        background: '#fff',
        padding: 10,
        display: 'grid',
        gap: 8,
      }}
    >
      <strong style={{ fontSize: 13 }}>Último resultado</strong>
      {url ? (
        <img
          src={url}
          alt="Snapshot final"
          style={{ width: '100%', maxHeight: 180, objectFit: 'contain', borderRadius: 8, border: '1px solid #e5e7eb' }}
        />
      ) : null}
      {url ? (
        <div style={{ display: 'grid', gap: 4 }}>
          <small style={{ color: '#6b7280' }}>URL</small>
          <code style={codeStyle}>{url}</code>
          <button type="button" onClick={() => navigator.clipboard.writeText(url)} style={copyButtonStyle}>
            Copiar URL
          </button>
        </div>
      ) : null}

      {storagePath ? (
        <div style={{ display: 'grid', gap: 4 }}>
          <small style={{ color: '#6b7280' }}>Storage path</small>
          <code style={codeStyle}>{storagePath}</code>
        </div>
      ) : null}
    </div>
  );
}

const codeStyle: CSSProperties = {
  border: '1px solid #e5e7eb',
  borderRadius: 8,
  padding: '6px 8px',
  fontSize: 11,
  overflowWrap: 'anywhere',
  background: '#f9fafb',
};

const copyButtonStyle: CSSProperties = {
  border: '1px solid #d1d5db',
  borderRadius: 8,
  padding: '6px 8px',
  fontSize: 12,
  background: 'white',
  width: 'fit-content',
};
