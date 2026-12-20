BEGIN;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE INDEX literal_lookup ON corpus.passage USING gin(body gin_trgm_ops) WHERE kind='original';
CREATE TABLE corpus.hint(
 scope integer, kind text DEFAULT 'original' CHECK(kind='original'), source text,
 qa text NOT NULL, entities text NOT NULL,
 qa_terms tsvector GENERATED ALWAYS AS (to_tsvector('english',qa)) STORED,
 entity_terms tsvector GENERATED ALWAYS AS (to_tsvector('english',entities)) STORED,
 PRIMARY KEY(scope,source), FOREIGN KEY(scope,kind,source) REFERENCES corpus.passage
);
CREATE INDEX qa_lookup ON corpus.hint USING gin(qa_terms);
CREATE INDEX entity_lookup ON corpus.hint USING gin(entity_terms);
CREATE TABLE corpus.colbert(
 scope integer, kind text, source text, model text NOT NULL,
 embeddings vector(128)[] NOT NULL CHECK(cardinality(embeddings)>0),
 PRIMARY KEY(scope,kind,source), FOREIGN KEY(scope,kind,source) REFERENCES corpus.passage
);
CREATE FUNCTION corpus.bm25(s integer,k text,q text)
RETURNS TABLE(doc text, score float8) LANGUAGE sql STABLE AS $$
 SELECT p.source,sum(ln(1+(a.n-p.df+0.5)/(p.df+0.5))*p.tf*2.2/
 (p.tf+1.2*(0.25+0.75*p.len/NULLIF(a.mean_length,0))))::float8
 FROM corpus.posting p JOIN corpus.statistics a USING(scope,kind)
 WHERE p.scope=s AND p.kind=k AND p.lexeme=ANY(tsvector_to_array(to_tsvector('english',q)))
 GROUP BY p.source ORDER BY 2 DESC,1 LIMIT 12
$$;
CREATE FUNCTION corpus.maxsim(s integer,k text,checkpoint text,q vector[])
RETURNS TABLE(doc text, score float8) LANGUAGE sql STABLE AS $$
 SELECT source, sum(best ORDER BY ordinal)::float8 FROM (
 SELECT c.source,qt.ordinal,max(-(token <#> qt.v)) AS best
 FROM corpus.colbert c CROSS JOIN LATERAL unnest(c.embeddings) token
 CROSS JOIN unnest(q) WITH ORDINALITY AS qt(v,ordinal)
 WHERE c.scope=s AND c.kind=k AND c.model=checkpoint
 GROUP BY c.source,qt.ordinal
 ) x GROUP BY source ORDER BY 2 DESC,1 LIMIT 12
$$;
CREATE ROLE corpus_reader NOLOGIN;
GRANT USAGE ON SCHEMA corpus TO corpus_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA corpus TO corpus_reader;
COMMIT;
