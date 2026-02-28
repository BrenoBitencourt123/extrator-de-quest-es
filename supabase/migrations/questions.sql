-- ─────────────────────────────────────────────────────────────────────────────
-- Bucket público para imagens de questões do ENEM
-- ─────────────────────────────────────────────────────────────────────────────
insert into storage.buckets (id, name, public)
values ('question-images', 'question-images', true)
on conflict (id) do nothing;

-- ─────────────────────────────────────────────────────────────────────────────
-- Tabela de questões
-- ─────────────────────────────────────────────────────────────────────────────
create table if not exists public.questions (
    id               uuid        primary key default gen_random_uuid(),
    exam_id          text        not null,
    question_number  int         not null,
    statement        text,
    alternatives     jsonb       not null default '[]',
    images           jsonb       not null default '[]',
    confidence       float,
    created_at       timestamptz not null default now(),

    constraint questions_exam_question_unique unique (exam_id, question_number)
);

-- ─────────────────────────────────────────────────────────────────────────────
-- Row Level Security
-- ─────────────────────────────────────────────────────────────────────────────
alter table public.questions enable row level security;

-- Qualquer usuário autenticado pode ler
create policy "leitura para autenticados"
    on public.questions
    for select
    to authenticated
    using (true);

-- Apenas service_role pode inserir/atualizar/deletar
create policy "escrita para service_role"
    on public.questions
    for all
    to service_role
    using (true)
    with check (true);
