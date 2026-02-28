'use client';

import type { CSSProperties } from 'react';

import type { SnapshotTask } from '@/lib/types/snapshots';

function statusColor(status: SnapshotTask['status']): string {
  if (status === 'done') return '#15803d';
  if (status === 'error') return '#b91c1c';
  if (status === 'needs_review') return '#b45309';
  return '#1d4ed8';
}

type SnapshotQueueProps = {
  tasks: SnapshotTask[];
  selectedTaskId?: string;
  onSelectTask: (id: string) => void;
  onPrev: () => void;
  onNext: () => void;
};

export function SnapshotQueue({
  tasks,
  selectedTaskId,
  onSelectTask,
  onPrev,
  onNext,
}: SnapshotQueueProps) {
  return (
    <div style={{ display: 'grid', gap: 10 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <strong style={{ fontSize: 14 }}>Fila ({tasks.length})</strong>
        <div style={{ display: 'flex', gap: 6 }}>
          <button type="button" onClick={onPrev} style={navButtonStyle}>
            Prev
          </button>
          <button type="button" onClick={onNext} style={navButtonStyle}>
            Next
          </button>
        </div>
      </div>

      <div style={{ display: 'grid', gap: 8, maxHeight: 620, overflowY: 'auto', paddingRight: 4 }}>
        {tasks.map((task) => {
          const selected = task.id === selectedTaskId;
          return (
            <button
              type="button"
              key={task.id}
              onClick={() => onSelectTask(task.id)}
              style={{
                textAlign: 'left',
                borderRadius: 10,
                border: `1px solid ${selected ? '#2563eb' : '#e5e7eb'}`,
                background: selected ? '#eff6ff' : '#fff',
                padding: 10,
                display: 'grid',
                gap: 6,
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                <strong>Q{task.questionNumber}</strong>
                <span
                  style={{
                    color: statusColor(task.status),
                    fontSize: 11,
                    fontWeight: 700,
                    textTransform: 'uppercase',
                  }}
                >
                  {task.status}
                </span>
              </div>
              <div style={{ fontSize: 12, color: '#4b5563' }}>
                página {task.page} · {task.kind}
              </div>
              <div style={{ fontSize: 12, color: '#6b7280' }}>
                sugestões: {task.suggestions.length}
              </div>
            </button>
          );
        })}

        {tasks.length === 0 && <div style={{ color: '#6b7280', fontSize: 13 }}>Nenhuma tarefa encontrada.</div>}
      </div>
    </div>
  );
}

const navButtonStyle: CSSProperties = {
  border: '1px solid #d1d5db',
  background: 'white',
  borderRadius: 8,
  padding: '4px 10px',
  fontSize: 12,
};
