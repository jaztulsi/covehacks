-- Live scene graph, one document per patient (docs/ARCHITECTURE.md §9/§10).
-- Versioned `scenes` rows (mapping pipeline output) come later; this is the
-- continuously-updated working copy the Spatial Service reads and writes.
create table scene_graphs (
    patient_id uuid primary key references patients (id),
    graph_json jsonb not null,
    updated_at timestamptz not null default now()
);
