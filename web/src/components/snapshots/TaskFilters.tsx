'use client';

import type { SnapshotStatus } from '@/lib/types/snapshots';

export type StatusFilter = SnapshotStatus | 'all';

type TaskFiltersProps = {
  search: string;
  onSearchChange: (value: string) => void;
  statusFilter: StatusFilter;
  onStatusFilterChange: (value: StatusFilter) => void;
};

const FILTERS: StatusFilter[] = ['all', 'pending', 'needs_review', 'error', 'done'];

export function TaskFilters({
  search,
  onSearchChange,
  statusFilter,
  onStatusFilterChange,
}: TaskFiltersProps) {
  return (
    <div style={{ display: 'grid', gap: 8 }}>
      <input
        value={search}
        placeholder="Buscar por questão (ex: 113)"
        onChange={(event) => onSearchChange(event.target.value)}
        style={{
          border: '1px solid #d1d5db',
          borderRadius: 8,
          padding: '8px 10px',
          background: 'white',
        }}
      />

      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
        {FILTERS.map((filter) => {
          const active = statusFilter === filter;
          return (
            <button
              key={filter}
              type="button"
              onClick={() => onStatusFilterChange(filter)}
              style={{
                borderRadius: 999,
                border: `1px solid ${active ? '#2563eb' : '#d1d5db'}`,
                background: active ? '#eff6ff' : '#fff',
                color: active ? '#1d4ed8' : '#111827',
                padding: '4px 10px',
                fontSize: 12,
                fontWeight: 600,
                textTransform: 'lowercase',
              }}
            >
              {filter}
            </button>
          );
        })}
      </div>
    </div>
  );
}

