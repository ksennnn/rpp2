-- Раздел IV, п. 2: счётчик посещений
CREATE TABLE IF NOT EXISTS counters (
    name  TEXT PRIMARY KEY,
    value BIGINT NOT NULL DEFAULT 0
);
INSERT INTO counters (name, value) VALUES ('visits', 0) ON CONFLICT (name) DO NOTHING;

-- Раздел V, п. 1: журнал запусков периодической задачи
CREATE TABLE IF NOT EXISTS job_runs (
    slot        TIMESTAMPTZ PRIMARY KEY,   -- начало 10-секундного интервала (уникально)
    instance_id TEXT        NOT NULL,
    started_at  TIMESTAMPTZ NOT NULL
);
