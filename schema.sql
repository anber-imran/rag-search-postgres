CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS documents (
    source text PRIMARY KEY,
    digest text NOT NULL
);
CREATE TABLE IF NOT EXISTS passages (
    source text REFERENCES documents ON DELETE CASCADE,
    chunk integer CHECK (chunk > 0),
    page integer NOT NULL CHECK (page > 0),
    body text NOT NULL CHECK (length(body) > 0),
    embedding vector(384) NOT NULL,
    PRIMARY KEY (source, chunk)
);
CREATE INDEX IF NOT EXISTS words ON passages USING gin (to_tsvector('english', body));
