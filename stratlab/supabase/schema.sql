-- StratLab database schema. Run in Supabase: SQL Editor > New query > paste > Run.

create table if not exists public.profiles (
  id uuid primary key references auth.users(id) on delete cascade,
  email text,
  plan text not null default 'free' check (plan in ('free','basic','pro')),
  plan_status text,                         -- 'active', 'cancelled', 'halted', ...
  current_period_end timestamptz,
  cancel_at_period_end boolean not null default false,
  razorpay_subscription_id text,
  pending_subscription_id text,
  live_trial_started_at timestamptz,
  alerts_enabled boolean not null default false,
  telegram_chat_id text,
  alert_email text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists profiles_sub_idx on public.profiles (razorpay_subscription_id);

create table if not exists public.usage_events (
  id bigserial primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  kind text not null,                       -- 'backtest' | 'ai'
  created_at timestamptz not null default now()
);
create index if not exists usage_user_kind_time on public.usage_events (user_id, kind, created_at);

create table if not exists public.strategies (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  name text not null,
  body jsonb not null,
  instrument_token bigint,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists strategies_user on public.strategies (user_id, updated_at desc);

create table if not exists public.live_sessions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  name text not null,
  strategy jsonb not null,
  instrument jsonb not null,
  status text not null default 'running' check (status in ('running','stopped')),
  state jsonb,
  stop_reason text,
  started_at timestamptz not null default now(),
  stopped_at timestamptz
);
create index if not exists live_user on public.live_sessions (user_id, started_at desc);
create index if not exists live_status on public.live_sessions (status);

create table if not exists public.live_orders (
  id bigserial primary key,
  session_id uuid not null references public.live_sessions(id) on delete cascade,
  user_id uuid not null references auth.users(id) on delete cascade,
  side text not null check (side in ('buy','sell')),
  qty integer not null,
  price numeric not null,
  reason text,
  pnl numeric,
  candle_time text,
  ts timestamptz not null default now()
);
create index if not exists orders_session on public.live_orders (session_id, ts desc);

-- server-only key/value store (Kite access token). No policies = no client access.
create table if not exists public.app_settings (
  key text primary key,
  value text,
  updated_at timestamptz not null default now()
);

-- Option chains recorded every few minutes in market hours, for options backtesting later.
-- chain: one [strike, ce bid, ce ask, ce ltp, ce oi, pe bid, pe ask, pe ltp, pe oi, ce volume, pe volume] per strike
-- (recordings before Oct 2026 stop at pe oi). Server only.
create table if not exists public.option_snapshots (
  id bigserial primary key,
  taken_at timestamptz not null,
  exchange text not null,
  name text not null,
  expiry date not null,
  spot double precision,
  lot integer,
  chain jsonb not null
);
create index if not exists option_snapshots_lookup on public.option_snapshots (name, expiry, taken_at);

-- usage-function:start
-- The database's size, its biggest tables and the biggest groups of settings, for Admin's storage panel and the
-- daily check. Server only (the service role); nobody signed in can call it.
create or replace function public.stratlab_db_usage() returns jsonb
language sql stable security definer set search_path = public, pg_catalog as $$
  select jsonb_build_object(
    'total', pg_database_size(current_database()),
    'tables', (select coalesce(jsonb_agg(jsonb_build_object('name', t.name, 'bytes', t.bytes) order by t.bytes desc), '[]'::jsonb)
               from (select n.nspname || '.' || c.relname as name, pg_total_relation_size(c.oid) as bytes
                     from pg_class c join pg_namespace n on n.oid = c.relnamespace
                     where c.relkind = 'r' and n.nspname in ('public', 'auth', 'storage')
                     order by 2 desc limit 12) t),
    'settings', (select coalesce(jsonb_agg(jsonb_build_object('prefix', s.prefix, 'bytes', s.bytes, 'rows', s.n) order by s.bytes desc), '[]'::jsonb)
                 from (select split_part(key, ':', 1) as prefix, sum(pg_column_size(value))::bigint as bytes, count(*) as n
                       from public.app_settings group by 1 order by 2 desc limit 15) s)
  )
$$;
revoke all on function public.stratlab_db_usage() from public, anon, authenticated;
grant execute on function public.stratlab_db_usage() to service_role;
-- usage-function:end

-- Create a profile row for every new sign-up
create or replace function public.handle_new_user() returns trigger
language plpgsql security definer set search_path = public as $$
begin
  insert into public.profiles (id, email) values (new.id, new.email) on conflict (id) do nothing;
  return new;
end $$;
drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created after insert on auth.users
  for each row execute function public.handle_new_user();

-- The public blog (BLOG-1): daily market briefs and research posts, read by the backend and drawn as pages (backend/app/blog.py).
create table if not exists public.blog_posts (
  slug text primary key,
  kind text not null check (kind in ('brief','research')),
  market text,
  title text not null,
  summary text not null,
  body jsonb not null,                      -- structured blocks, cleaned before they are stored
  day text,                                 -- a brief's market day
  published_at timestamptz not null,
  updated_at timestamptz not null,
  indexable boolean not null default true,  -- false: a day with too little to say; served with noindex, kept out of the sitemap
  published boolean not null default true   -- false: hidden by an admin
);
create index if not exists blog_posts_new on public.blog_posts (published_at desc);

-- Market Watch lists (MW-1, backend/app/watch_store.py): one row a list, per user. `kind` 'default' is the extra row of the first
-- list (the Research watchlist keeps its stocks in app_settings; this row holds what that can't: indices, crypto, forex and the
-- list's order). Written by the server only; a user may read their own rows.
create table if not exists public.watchlists (
  id text primary key default gen_random_uuid()::text,
  user_id uuid not null references auth.users(id) on delete cascade,
  name text not null,
  kind text not null default 'list' check (kind in ('list','default')),
  position integer not null default 0,
  items jsonb not null default '[]'::jsonb,   -- [{id, market, symbol, name, kind}], cleaned and capped before they are stored
  order_ids jsonb,                            -- the default list's own order, ids of every item
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists watchlists_user on public.watchlists (user_id, position);

-- The exit survey's answers (feat207cal, backend/app/exit_survey.py): the reason, a few cleaned words, where it was asked, the plan,
-- and the account id only (none once an account is deleted). Server only: no client policy. (The live copy is in Railway's Postgres,
-- backend/app/pgdb.py, made by its schema at start.)
create table if not exists public.exit_survey (
  id text primary key default gen_random_uuid()::text,
  user_id text,
  where_asked text not null,
  reason text not null,
  detail text,
  plan text,
  internal boolean not null default false,
  created_at timestamptz not null default now()
);
create index if not exists exit_survey_time on public.exit_survey (created_at);

-- Row level security: the browser only ever talks to the FastAPI backend,
-- which uses the service-role key. Users may read their own rows; nothing else.
alter table public.profiles      enable row level security;
alter table public.usage_events  enable row level security;
alter table public.strategies    enable row level security;
alter table public.live_sessions enable row level security;
alter table public.live_orders   enable row level security;
alter table public.app_settings  enable row level security;
alter table public.option_snapshots enable row level security;
alter table public.blog_posts    enable row level security;
alter table public.watchlists    enable row level security;
alter table public.exit_survey   enable row level security;

drop policy if exists "own profile" on public.profiles;
create policy "own profile" on public.profiles for select using (auth.uid() = id);
drop policy if exists "own strategies" on public.strategies;
create policy "own strategies" on public.strategies for select using (auth.uid() = user_id);
drop policy if exists "own sessions" on public.live_sessions;
create policy "own sessions" on public.live_sessions for select using (auth.uid() = user_id);
drop policy if exists "own orders" on public.live_orders;
create policy "own orders" on public.live_orders for select using (auth.uid() = user_id);
drop policy if exists "own watchlists" on public.watchlists;
create policy "own watchlists" on public.watchlists for select using (auth.uid() = user_id);
