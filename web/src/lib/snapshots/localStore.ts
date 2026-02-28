import type { SnapshotTask, SnapshotTaskUpdate } from '@/lib/types/snapshots';

export const SNAPSHOT_LOCAL_KEY = 'snapshot-review:tasks:v1';

function readRaw(): SnapshotTaskUpdate[] {
  if (typeof window === 'undefined') return [];
  const value = window.localStorage.getItem(SNAPSHOT_LOCAL_KEY);
  if (!value) return [];

  try {
    const parsed = JSON.parse(value);
    if (!Array.isArray(parsed)) return [];
    return parsed as SnapshotTaskUpdate[];
  } catch {
    return [];
  }
}

export function loadPersistedTaskUpdates(): SnapshotTaskUpdate[] {
  return readRaw();
}

export function persistTaskUpdates(tasks: SnapshotTask[]): void {
  if (typeof window === 'undefined') return;
  const updates: SnapshotTaskUpdate[] = tasks.map((task) => ({
    id: task.id,
    status: task.status,
    selectedSuggestionId: task.selectedSuggestionId,
    final: task.final,
    notes: task.notes,
  }));
  window.localStorage.setItem(SNAPSHOT_LOCAL_KEY, JSON.stringify(updates));
}

export function mergeWithPersisted(baseTasks: SnapshotTask[], persisted: SnapshotTaskUpdate[]): SnapshotTask[] {
  const map = new Map<string, SnapshotTaskUpdate>();
  for (const item of persisted) {
    if (item?.id) map.set(item.id, item);
  }

  return baseTasks.map((task) => {
    const update = map.get(task.id);
    if (!update) return task;

    return {
      ...task,
      status: update.status ?? task.status,
      selectedSuggestionId: update.selectedSuggestionId ?? task.selectedSuggestionId,
      final: update.final ?? task.final,
      notes: update.notes ?? task.notes,
    };
  });
}

