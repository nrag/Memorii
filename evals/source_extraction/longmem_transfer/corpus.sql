BEGIN;
CREATE SCHEMA corpus;
SET LOCAL search_path=corpus,public;
CREATE TABLE history(scope integer PRIMARY KEY, cutoff timestamptz NOT NULL);
CREATE TABLE original(
 scope integer REFERENCES history, source text, conversation integer NOT NULL,
 ordinal integer NOT NULL, retained timestamptz NOT NULL, speaker text NOT NULL, body text NOT NULL,
 PRIMARY KEY(scope,source), UNIQUE(scope,conversation,ordinal)
);
CREATE TABLE passage(
 scope integer REFERENCES history, kind text CHECK(kind IN ('original','window')), source text,
 members text[] NOT NULL, body text NOT NULL,
 terms tsvector GENERATED ALWAYS AS (to_tsvector('english',body)) STORED,
 PRIMARY KEY(scope,kind,source)
);
CREATE TEMP TABLE staging(item jsonb) ON COMMIT DROP;
COPY staging FROM stdin;
-- COPY RECORDS HERE
INSERT INTO history SELECT (item#>>'{1,0}')::int,(item#>>'{1,1}')::timestamptz
 FROM staging WHERE item->>0='cut';
INSERT INTO original SELECT (a->>0)::int,a->>1,(a->>2)::int,(a->>3)::int,
 (a->>4)::timestamptz,a->>5,a->>6 FROM (SELECT item->1 a FROM staging WHERE item->>0='original') d;
INSERT INTO passage(scope,kind,source,members,body)
 SELECT scope,'original',source,ARRAY[source],body FROM original JOIN history USING(scope)
 WHERE retained<=cutoff;
INSERT INTO passage(scope,kind,source,members,body)
 SELECT (a->>0)::int,'window',a->>1,ARRAY(SELECT jsonb_array_elements_text(a->2)),a->>3
 FROM (SELECT item->1 a FROM staging WHERE item->>0='window') d;
DO $$
BEGIN
 IF (SELECT count(*) FROM history) <> 500 OR EXISTS (
  SELECT p.scope,p.source FROM passage p
  CROSS JOIN LATERAL unnest(p.members) WITH ORDINALITY AS m(id,n)
  LEFT JOIN original o ON (o.scope,o.source)=(p.scope,m.id)
  JOIN history h ON h.scope=p.scope
  WHERE p.kind='window' GROUP BY p.scope,p.kind,p.source
  HAVING count(o.source)<>cardinality(p.members) OR count(DISTINCT o.conversation)<>1
   OR bool_or(o.retained>h.cutoff) OR string_agg(o.body,E'\n' ORDER BY m.n)<>p.body
 ) THEN RAISE EXCEPTION 'Invalid corpus membership'; END IF;
END $$;
CREATE INDEX text_search ON passage USING gin(terms);
CREATE INDEX attribution ON original(scope,speaker,retained);
CREATE TABLE posting AS
 WITH f AS (
 SELECT scope,kind,source,lexeme,cardinality(positions) tf
 FROM passage CROSS JOIN LATERAL unnest(terms)
 )
 SELECT *,count(*) OVER(PARTITION BY scope,kind,lexeme) df,
 sum(tf) OVER(PARTITION BY scope,kind,source) len FROM f;
CREATE UNIQUE INDEX posting_lookup ON posting(scope,kind,lexeme,source);
CREATE TABLE statistics AS
 SELECT scope,kind,count(*)::float8 n,avg(coalesce(len,0))::float8 mean_length
 FROM passage LEFT JOIN (SELECT scope,kind,source,max(len) len FROM posting GROUP BY 1,2,3) p
 USING(scope,kind,source) GROUP BY scope,kind;
CREATE UNIQUE INDEX statistics_lookup ON statistics(scope,kind);
CREATE TABLE provenance AS SELECT 'CORPUS_DIGEST'::text AS sha256;
ANALYZE passage;
ANALYZE posting;
COMMIT;
