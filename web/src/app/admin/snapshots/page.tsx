'use client';

import { useEffect, useMemo, useRef, useState } from 'react';
import type { CSSProperties } from 'react';

import { SnapshotEditor } from '@/components/snapshots/SnapshotEditor';
import { SnapshotQueue } from '@/components/snapshots/SnapshotQueue';
import { TaskFilters, type StatusFilter } from '@/components/snapshots/TaskFilters';
import { UploadResultCard } from '@/components/snapshots/UploadResultCard';
import { createSnapshot } from '@/lib/api/snapshotClient';
import { normalizeBBox } from '@/lib/snapshots/bbox';
import { loadPersistedTaskUpdates, mergeWithPersisted, persistTaskUpdates } from '@/lib/snapshots/localStore';
import type { BBoxNormalized, SnapshotTask } from '@/lib/types/snapshots';

type RenderResponse = {
  pageImageUrl: string;
  source: 'local-mock' | 'remote';
  width?: number;
  height?: number;
  todo?: string;
};

export default function SnapshotReviewPage() {
  const EPSILON = 0.000001;
  const [tasks, setTasks] = useState<SnapshotTask[]>([]);
  const [selectedTaskId, setSelectedTaskId] = useState<string>('');
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all');
  const [search, setSearch] = useState('');
  const [bboxDraft, setBBoxDraft] = useState<BBoxNormalized>({ x: 0.01, y: 0.01, width: 0.98, height: 0.98 });
  const [tasksLoading, setTasksLoading] = useState(false);
  const [tasksError, setTasksError] = useState<string | undefined>();

  const [pageLoading, setPageLoading] = useState(false);
  const [pageError, setPageError] = useState<string | undefined>();
  const [submitError, setSubmitError] = useState<string | undefined>();
  const [submitting, setSubmitting] = useState(false);

  const pageCacheRef = useRef<Map<string, RenderResponse>>(new Map());
  const [pageRender, setPageRender] = useState<RenderResponse | undefined>();

  const selectedTask = useMemo(
    () => tasks.find((task) => task.id === selectedTaskId) ?? tasks[0],
    [selectedTaskId, tasks],
  );

  useEffect(() => {
    let cancelled = false;
    setTasksLoading(true);
    setTasksError(undefined);

    fetch('/api/snapshot-tasks?pdfId=enem-2020-dia2')
      .then(async (response) => {
        const body = await response.json();
        if (!response.ok) throw new Error(body?.error ?? 'Erro ao carregar tarefas.');
        return body as { tasks: SnapshotTask[] };
      })
      .then((payload) => {
        if (cancelled) return;
        const persisted = loadPersistedTaskUpdates();
        const merged = mergeWithPersisted(payload.tasks ?? [], persisted);
        setTasks(merged);
        setSelectedTaskId(merged[0]?.id ?? '');
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setTasksError(error instanceof Error ? error.message : 'Erro desconhecido ao carregar tarefas.');
      })
      .finally(() => {
        if (!cancelled) setTasksLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!tasks.length) return;
    persistTaskUpdates(tasks);
  }, [tasks]);

  const filteredTasks = useMemo(() => {
    return tasks.filter((task) => {
      if (statusFilter !== 'all' && task.status !== statusFilter) return false;
      if (!search.trim()) return true;
      return String(task.questionNumber).includes(search.trim());
    });
  }, [tasks, statusFilter, search]);

  useEffect(() => {
    if (!filteredTasks.length) return;
    const exists = filteredTasks.some((task) => task.id === selectedTaskId);
    if (!exists) {
      setSelectedTaskId(filteredTasks[0].id);
    }
  }, [filteredTasks, selectedTaskId]);

  const activeSuggestionIndex = useMemo(() => {
    if (!selectedTask) return 0;
    const index = selectedTask.suggestions.findIndex((item) => item.id === selectedTask.selectedSuggestionId);
    return index >= 0 ? index : 0;
  }, [selectedTask]);

  function getCurrentSuggestion(task: SnapshotTask): SnapshotTask['suggestions'][number] {
    return task.suggestions[activeSuggestionIndex] ?? task.suggestions[0];
  }

  useEffect(() => {
    if (!selectedTask) return;
    const baseBBox = selectedTask.final?.bboxNormalized ?? getCurrentSuggestion(selectedTask)?.bboxNormalized;
    setBBoxDraft(normalizeBBox(baseBBox));
    setSubmitError(undefined);
  }, [selectedTask?.id, selectedTask?.selectedSuggestionId]);

  useEffect(() => {
    if (!selectedTask) return;

    const key = `${selectedTask.pdfId}:${selectedTask.page}:${selectedTask.sourceImagePath ?? ''}:150`;
    if (pageCacheRef.current.has(key)) {
      setPageRender(pageCacheRef.current.get(key));
      setPageError(undefined);
      setPageLoading(false);
      return;
    }

    let cancelled = false;
    setPageLoading(true);
    setPageError(undefined);

    const params = new URLSearchParams({
      pdfId: selectedTask.pdfId,
      page: String(selectedTask.page),
      dpi: '150',
    });
    if (selectedTask.sourceImagePath) {
      params.set('imagePath', selectedTask.sourceImagePath);
    }

    fetch(`/api/pdf-page-render?${params.toString()}`)
      .then(async (response) => {
        const body = await response.json();
        if (!response.ok) {
          throw new Error(body?.error ?? 'Erro ao carregar preview da página');
        }
        return body as RenderResponse;
      })
      .then((payload) => {
        if (cancelled) return;
        pageCacheRef.current.set(key, payload);
        setPageRender(payload);
      })
      .catch((error: unknown) => {
        if (cancelled) return;
        setPageRender(undefined);
        setPageError(error instanceof Error ? error.message : 'Erro desconhecido ao renderizar página');
      })
      .finally(() => {
        if (!cancelled) setPageLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [selectedTask?.id, selectedTask?.page, selectedTask?.pdfId]);

  function updateTaskById(taskId: string, updater: (task: SnapshotTask) => SnapshotTask) {
    setTasks((prev) => prev.map((task) => (task.id === taskId ? updater(task) : task)));
  }

  function onPrev() {
    if (!filteredTasks.length || !selectedTask) return;
    const currentIndex = filteredTasks.findIndex((task) => task.id === selectedTask.id);
    const target = filteredTasks[Math.max(0, currentIndex - 1)] ?? filteredTasks[0];
    setSelectedTaskId(target.id);
  }

  function onNext() {
    if (!filteredTasks.length || !selectedTask) return;
    const currentIndex = filteredTasks.findIndex((task) => task.id === selectedTask.id);
    const target = filteredTasks[Math.min(filteredTasks.length - 1, currentIndex + 1)] ?? filteredTasks[0];
    setSelectedTaskId(target.id);
  }

  function onSuggestionStep(direction: -1 | 1) {
    if (!selectedTask) return;
    const total = selectedTask.suggestions.length;
    if (!total) return;

    const nextIndex = (activeSuggestionIndex + direction + total) % total;
    const nextSuggestion = selectedTask.suggestions[nextIndex];

    updateTaskById(selectedTask.id, (task) => ({
      ...task,
      selectedSuggestionId: nextSuggestion.id,
      final: {
        ...(task.final ?? {}),
        bboxNormalized: nextSuggestion.bboxNormalized,
      },
    }));
  }

  function onReset() {
    if (!selectedTask) return;
    const suggestion = getCurrentSuggestion(selectedTask);
    setBBoxDraft(normalizeBBox(suggestion.bboxNormalized));
  }

  function onMarkNeedsReview() {
    if (!selectedTask) return;
    updateTaskById(selectedTask.id, (task) => ({
      ...task,
      status: 'needs_review',
      final: {
        ...(task.final ?? {}),
        bboxNormalized: bboxDraft,
      },
      notes: 'Marcado manualmente como precisa de revisão.',
    }));
  }

  async function onConfirm() {
    if (!selectedTask || !pageRender?.pageImageUrl) return;

    try {
      setSubmitting(true);
      setSubmitError(undefined);

      const result = await createSnapshot({
        pdfId: selectedTask.pdfId,
        page: selectedTask.page,
        bboxNormalized: bboxDraft,
        questionNumber: selectedTask.questionNumber,
        kind: selectedTask.kind,
        pageImageUrl: pageRender.pageImageUrl,
      });

      updateTaskById(selectedTask.id, (task) => ({
        ...task,
        status: 'done',
        final: {
          bboxNormalized: bboxDraft,
          url: result.url,
          storagePath: result.storagePath,
        },
        notes: undefined,
      }));
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Erro no upload';
      setSubmitError(message);
      updateTaskById(selectedTask.id, (task) => ({
        ...task,
        status: 'error',
        notes: message,
      }));
    } finally {
      setSubmitting(false);
    }
  }

  if (tasksLoading) {
    return <main style={{ padding: 24 }}>Carregando tarefas...</main>;
  }

  if (tasksError) {
    return <main style={{ padding: 24, color: '#b91c1c' }}>Erro ao carregar tarefas: {tasksError}</main>;
  }

  if (!selectedTask) {
    return <main style={{ padding: 24 }}>Nenhuma tarefa disponível para revisão.</main>;
  }

  function onBBoxChange(next: BBoxNormalized) {
    setBBoxDraft((prev) => {
      const changed =
        Math.abs(prev.x - next.x) > EPSILON ||
        Math.abs(prev.y - next.y) > EPSILON ||
        Math.abs(prev.width - next.width) > EPSILON ||
        Math.abs(prev.height - next.height) > EPSILON;
      return changed ? next : prev;
    });
  }

  return (
    <main style={{ padding: 16 }}>
      <h1 style={{ marginTop: 0, marginBottom: 12 }}>Revisão de Snapshots</h1>
      <p style={{ marginTop: 0, color: '#4b5563', fontSize: 13 }}>
        TODO: proteger esta rota com autenticação Supabase Auth antes de produção.
      </p>

      <div style={{ display: 'grid', gridTemplateColumns: '350px 1fr', gap: 14 }}>
        <section style={panelStyle}>
          <TaskFilters
            search={search}
            onSearchChange={setSearch}
            statusFilter={statusFilter}
            onStatusFilterChange={setStatusFilter}
          />
          <div style={{ marginTop: 12 }}>
            <SnapshotQueue
              tasks={filteredTasks}
              selectedTaskId={selectedTask.id}
              onSelectTask={setSelectedTaskId}
              onPrev={onPrev}
              onNext={onNext}
            />
          </div>
        </section>

        <section style={panelStyle}>
          <SnapshotEditor
            task={selectedTask}
            pageImageUrl={pageRender?.pageImageUrl}
            pageLoading={pageLoading}
            pageError={pageError}
            activeSuggestionIndex={activeSuggestionIndex}
            currentBBox={bboxDraft}
            submitting={submitting}
            errorMessage={submitError}
            onBBoxChange={onBBoxChange}
            onSuggestionPrev={() => onSuggestionStep(-1)}
            onSuggestionNext={() => onSuggestionStep(1)}
            onReset={onReset}
            onMarkNeedsReview={onMarkNeedsReview}
            onConfirm={onConfirm}
          />

          <div style={{ marginTop: 12 }}>
            <UploadResultCard url={selectedTask.final?.url} storagePath={selectedTask.final?.storagePath} />
          </div>
        </section>
      </div>
    </main>
  );
}

const panelStyle: CSSProperties = {
  border: '1px solid #e5e7eb',
  borderRadius: 12,
  background: 'white',
  padding: 12,
  minHeight: 720,
};
