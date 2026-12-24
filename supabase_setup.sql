-- Run once in Supabase: SQL Editor -> New query -> paste -> Run.

-- 1. Private bucket for the uploaded PDFs (no public links).
insert into storage.buckets (id, name, public) values ('claim-pdfs', 'claim-pdfs', false)
on conflict (id) do nothing;

-- 2. One row per review.
create table if not exists public.claim_reviews (
  id         uuid primary key default gen_random_uuid(),
  created_at timestamptz not null default now(),
  claim_id   text not null,
  source     text not null,          -- pdf-embedded | pdf-ai | sample | json
  file_name  text,
  file_path  text,                   -- path inside the claim-pdfs bucket
  verdict    text not null,
  report     jsonb not null,
  claim      jsonb not null
);

-- 3. Lock it down. With RLS on and no policies, only the server's service key can read or write.
alter table public.claim_reviews enable row level security;
