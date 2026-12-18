CREATE INDEX message_text ON message USING gin(terms);
CREATE INDEX token_neighbors ON token USING hnsw(embedding vector_ip_ops);
CREATE TEMP TABLE postings AS
SELECT id, lexeme, cardinality(positions) AS tf,
       count(*) OVER (PARTITION BY lexeme) AS df,
       sum(cardinality(positions)) OVER (PARTITION BY id) AS length
FROM message CROSS JOIN LATERAL unnest(terms);
CREATE UNIQUE INDEX term_documents ON postings(lexeme,id);
CREATE TEMP TABLE stats AS
SELECT count(*)::float8 AS n, avg(COALESCE(length,0))::float8 AS mean_length FROM message
LEFT JOIN (SELECT id, max(length) AS length FROM postings GROUP BY id) counts USING(id);
ANALYZE message;
ANALYZE token;
ANALYZE postings;

-- Robertson BM25 with positive IDF, k1=1.2 and b=0.75. GIN gates candidates.
CREATE OR REPLACE FUNCTION pg_temp.bm25(q text)
RETURNS TABLE(doc integer, score float8) LANGUAGE sql STABLE AS $$
    WITH request AS (
        SELECT tsvector_to_array(to_tsvector('english',q)) AS words
    ), expression AS (
        SELECT words, (SELECT string_agg(quote_literal(word), ' | ') FROM unnest(words) word)::tsquery AS search
        FROM request
    )
    SELECT m.id, sum(ln(1 + (s.n - p.df + 0.5)/(p.df + 0.5)) * p.tf * 2.2
          / (p.tf + 1.2 * (0.25 + 0.75 * p.length / s.mean_length)))::float8
    FROM message m JOIN postings p USING(id) CROSS JOIN stats s CROSS JOIN expression e
    WHERE m.terms @@ e.search AND p.lexeme = ANY(e.words)
    GROUP BY m.id ORDER BY 2 DESC, 1
$$;

-- Candidate generation uses token ANN. Score the union with full, unpooled MaxSim.
CREATE OR REPLACE FUNCTION pg_temp.late_interaction()
RETURNS TABLE(doc integer, score float8) LANGUAGE sql STABLE AS $$
    WITH candidates AS MATERIALIZED (
        SELECT DISTINCT nn.id FROM query_token q CROSS JOIN LATERAL (
            SELECT t.id FROM token t ORDER BY t.embedding <#> q.embedding LIMIT 32
        ) nn
    ), best AS (
        SELECT d.id, q.position, max(-(d.embedding <#> q.embedding)) AS similarity
        FROM candidates c JOIN token d USING(id) CROSS JOIN query_token q GROUP BY d.id, q.position
    )
    SELECT id, sum(similarity ORDER BY position) FROM best GROUP BY id ORDER BY 2 DESC,1
$$;

-- Shared infrequent terms and explicit reply/forward links work in both directions.
CREATE OR REPLACE FUNCTION pg_temp.bridges(seeds integer[])
RETURNS TABLE(doc integer, weight float8, sources integer[], via text[]) LANGUAGE sql STABLE AS $$
    WITH selected AS (
        SELECT seed, ord::float8 FROM unnest(seeds) WITH ORDINALITY AS s(seed,ord)
    ), paths AS (
        SELECT seed, CASE WHEN child = seed THEN parent ELSE child END AS neighbor,
               3.0 / sqrt(ord) AS strength, 'message link' AS why
        FROM selected JOIN pointer ON seed IN (parent, child)
        UNION ALL
        SELECT seed, b.id, ln(s.n/a.df)/sqrt(ord), a.lexeme
        FROM selected JOIN postings a ON seed = a.id JOIN postings b USING(lexeme) CROSS JOIN stats s
        WHERE b.id <> seed AND a.df BETWEEN 2 AND greatest(2,s.n/4)
    )
    SELECT neighbor, sum(strength), array_agg(DISTINCT seed ORDER BY seed), array_agg(DISTINCT why ORDER BY why)
    FROM paths WHERE neighbor <> ALL(seeds) GROUP BY neighbor ORDER BY 2 DESC, 1
$$;
