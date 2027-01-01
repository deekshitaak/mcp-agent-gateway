CREATE TABLE IF NOT EXISTS evaluation_runs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    cases integer NOT NULL,
    correct_tool integer NOT NULL,
    completed integer NOT NULL,
    report jsonb NOT NULL
);
