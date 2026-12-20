-- Fixture scoped to this transaction. Never add generated hints to real histories.
BEGIN;
INSERT INTO corpus.history VALUES (-1,'2025-01-01');
INSERT INTO corpus.original VALUES (-1,'demo',0,0,'2024-12-31','user','Amber arrived.');
INSERT INTO corpus.passage(scope,kind,source,members,body)
 VALUES (-1,'original','demo',ARRAY['demo'],'Amber arrived.');
INSERT INTO corpus.hint(scope,source,qa,entities)
 VALUES (-1,'demo','Which shipment was delivered? Amber','Amber parcel');
SET LOCAL ROLE corpus_reader;
DO $$
BEGIN
 IF (SELECT count(*) FROM corpus.hint WHERE scope=-1 AND qa_terms @@ plainto_tsquery('english','shipment'))<>1
 OR (SELECT count(*) FROM corpus.hint WHERE scope=-1 AND entity_terms @@ plainto_tsquery('english','parcel'))<>1
 OR (SELECT count(*) FROM corpus.original WHERE scope=-1 AND speaker='user')<>1
 OR (SELECT count(*) FROM corpus.passage WHERE scope=-1 AND kind='original' AND body LIKE '%Amber%')<>1
 THEN RAISE EXCEPTION 'Missing controlled match'; END IF;
END $$;
ROLLBACK;
