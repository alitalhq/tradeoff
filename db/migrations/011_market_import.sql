-- Market data import: an audit log of import runs and the keys that make re-imports idempotent.

-- A corporate action is identified by what it is, for which asset and when it takes effect, so
-- importing the same range twice cannot apply a split or dividend twice.
CREATE UNIQUE INDEX corporate_action_natural_key ON corporate_action (asset_id, action_type, effective_at);

-- One row per import command. Counts make partial or rejected data visible after the fact.
CREATE TABLE ingest_run (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source      text        NOT NULL,
    kind        text        NOT NULL CHECK (kind IN ('assets', 'bars', 'news', 'corporate_actions', 'demo')),
    params      jsonb       NOT NULL DEFAULT '{}',
    started_at  timestamptz NOT NULL DEFAULT now(),
    finished_at timestamptz,
    inserted    integer     NOT NULL DEFAULT 0 CHECK (inserted >= 0),
    skipped     integer     NOT NULL DEFAULT 0 CHECK (skipped >= 0),
    error       text,
    CHECK (finished_at IS NULL OR finished_at >= started_at)
);

CREATE INDEX ingest_run_started_idx ON ingest_run (started_at DESC);

-- Sector for assets whose provider does not classify them (Alpaca's asset list has no sector).
INSERT INTO sector (name) VALUES ('Unclassified') ON CONFLICT (name) DO NOTHING;
