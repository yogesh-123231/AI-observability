-- Runs automatically the first time the Postgres container starts.
CREATE TABLE IF NOT EXISTS sample_data (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    value INTEGER NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

INSERT INTO sample_data (name, value) VALUES
    ('alpha', 10), ('beta', 20), ('gamma', 30), ('delta', 40), ('omega', 50);
