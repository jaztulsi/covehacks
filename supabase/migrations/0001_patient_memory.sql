-- Patient memory + rewind (docs/ARCHITECTURE.md §9)
create extension if not exists vector;

create table patients (
    id uuid primary key default gen_random_uuid(),
    display_name text not null,
    home_id text,
    tz text not null default 'UTC',
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- Long-term memory card: append-only; latest wins
create table patient_cards (
    id uuid primary key default gen_random_uuid(),
    patient_id uuid not null references patients (id),
    card_json jsonb not null,
    schema_version int not null,
    source text not null default 'api',
    created_at timestamptz not null default now()
);
create index ix_patient_cards_patient_created
    on patient_cards (patient_id, created_at desc);
revoke update, delete on patient_cards from public;

-- Episodic memory (Rewind)
create table moments (
    id uuid primary key default gen_random_uuid(),
    patient_id uuid not null references patients (id),
    ts timestamptz not null,
    kind text not null,
    caption text not null default '',
    transcript text not null default '',
    media_url text,
    location jsonb,
    embedding vector(768) not null
);
create index ix_moments_patient_ts on moments (patient_id, ts desc);
create index ix_moments_embedding
    on moments using ivfflat (embedding vector_cosine_ops) with (lists = 100);

-- RLS policies land with the caregivers/auth tables.
