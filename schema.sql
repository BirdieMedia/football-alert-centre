create table if not exists public.football_alerts (
  alert_id text primary key,
  payload jsonb not null,
  status text not null check (status in ('claimed','sent','delivery_uncertain')),
  telegram_message_id bigint,
  created_at timestamptz not null default now()
);
alter table public.football_alerts enable row level security;
revoke all on public.football_alerts from anon, authenticated;
grant select, insert, update on public.football_alerts to service_role;
