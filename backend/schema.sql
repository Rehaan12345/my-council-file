create extension if not exists "pgcrypto";

create table if not exists district_config (
  singleton_key text primary key,
  watched_district text not null,
  watched_member text not null,
  alert_emails text[] not null default '{}',
  polling_enabled boolean not null default true,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists council_files (
  id uuid primary key default gen_random_uuid(),
  file_number text not null unique,
  title text not null,
  received_at date,
  last_changed_at date,
  status text,
  movers text[] not null default '{}',
  seconders text[] not null default '{}',
  districts text[] not null default '{}',
  initiated_by text,
  cfms_url text not null,
  source_row_id text,
  is_in_watched_district boolean not null default false,
  is_moved_by_watched_member boolean not null default false,
  is_alert_candidate boolean not null default false,
  first_seen_at timestamptz not null default now(),
  alert_sent_at timestamptz
);

alter table council_files add column if not exists initiated_by text;

create table if not exists poll_runs (
  id uuid primary key default gen_random_uuid(),
  status text not null,
  files_seen integer not null default 0,
  files_inserted integer not null default 0,
  alerts_sent integer not null default 0,
  error_message text,
  started_at timestamptz not null default now(),
  finished_at timestamptz
);

create table if not exists raw_payloads (
  id uuid primary key default gen_random_uuid(),
  poll_run_id uuid not null references poll_runs(id) on delete cascade,
  payload_type text not null,
  source_url text not null,
  payload text not null,
  created_at timestamptz not null default now()
);

create table if not exists alerts (
  id uuid primary key default gen_random_uuid(),
  council_file_id uuid not null references council_files(id) on delete cascade,
  recipient_emails text[] not null default '{}',
  channel text not null,
  provider_message_id text,
  delivery_status text not null,
  sent_at timestamptz,
  created_at timestamptz not null default now()
);

create table if not exists council_file_activities (
  id uuid primary key default gen_random_uuid(),
  council_file_id uuid not null references council_files(id) on delete cascade,
  activity_date date,
  description text not null,
  activity_order integer not null,
  documents jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now(),
  unique (council_file_id, activity_order)
);

create index if not exists council_files_received_idx on council_files (received_at desc, file_number desc);
create index if not exists council_files_flags_idx on council_files (is_in_watched_district, is_moved_by_watched_member, alert_sent_at);
create index if not exists poll_runs_started_idx on poll_runs (started_at desc);
create index if not exists council_file_activities_file_date_idx on council_file_activities (council_file_id, activity_date desc);
create index if not exists council_file_activities_date_idx on council_file_activities (activity_date desc);
