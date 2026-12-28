-- Additive only. Apply once to the account Worker DB before enabling retention.
-- The relay appends revisions, never removes or renumbers them.
CREATE TABLE save_retention (
  seq INTEGER PRIMARY KEY,
  game TEXT NOT NULL,
  rev INTEGER NOT NULL,
  object_key TEXT NOT NULL UNIQUE,
  digest TEXT NOT NULL,
  verified INTEGER NOT NULL DEFAULT 0 CHECK(verified IN (0,1)),
  UNIQUE(game,rev)
);
CREATE INDEX retention_status ON save_retention(verified,seq);
CREATE INDEX retention_object ON revisions(object_key);
INSERT INTO save_retention(seq,game,rev,object_key,digest)
  SELECT rowid,game,rev,object_key,digest FROM revisions
  WHERE rev>0 AND object_key<>'empty'
    AND EXISTS (SELECT 1 FROM save_parts s WHERE s.object_key=revisions.object_key AND offset_bytes=0);
