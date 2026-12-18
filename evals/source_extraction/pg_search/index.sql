-- One new connection per history. None of these rows survive a disconnect.
CREATE TEMP TABLE message (
    id integer PRIMARY KEY,
    body text NOT NULL,
    record jsonb NOT NULL,
    terms tsvector GENERATED ALWAYS AS (to_tsvector('english',body)) STORED,
    CHECK ((record->>'id')::integer = id AND record->>'text' = body)
);
CREATE TEMP TABLE pointer (
    child integer REFERENCES message, parent integer REFERENCES message,
    PRIMARY KEY(child,parent), CHECK (parent < child)
);
CREATE TEMP TABLE token (
    id integer REFERENCES message, position integer NOT NULL,
    embedding vector(128) NOT NULL, PRIMARY KEY(id,position)
);
CREATE TEMP TABLE query_token (position integer PRIMARY KEY, embedding vector(128) NOT NULL);
CREATE TEMP TABLE inference (
    question text NOT NULL, id integer REFERENCES message, probability float8 NOT NULL,
    PRIMARY KEY(question,id), CHECK(probability BETWEEN 0 AND 1)
);

-- SQL AI operators use exact, batch-materialized question/document predictions.
-- Absent model results are errors. Never treat a missing row as a negative.
CREATE OR REPLACE FUNCTION ai.score(q text, document_id integer)
RETURNS float8 LANGUAGE plpgsql STABLE STRICT AS $$
DECLARE value float8;
BEGIN
    SELECT probability INTO STRICT value FROM pg_temp.inference WHERE question=q AND id=document_id;
    RETURN value;
END $$;

CREATE OR REPLACE FUNCTION ai."if"(q text, document_id integer, cutoff float8)
RETURNS boolean LANGUAGE sql STABLE STRICT AS $$
    SELECT ai.score(q,document_id) >= cutoff
$$;
