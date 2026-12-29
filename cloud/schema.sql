CREATE TABLE IF NOT EXISTS identities (token_hash TEXT PRIMARY KEY, player TEXT NOT NULL, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS members (game TEXT NOT NULL, seat INTEGER NOT NULL, player TEXT NOT NULL, PRIMARY KEY(game,seat), UNIQUE(game,player));
CREATE TABLE IF NOT EXISTS revisions (game TEXT NOT NULL, rev INTEGER NOT NULL, active INTEGER, day INTEGER NOT NULL, rules TEXT NOT NULL, actor TEXT NOT NULL, submission TEXT NOT NULL, fingerprint TEXT NOT NULL, object_key TEXT NOT NULL, digest TEXT NOT NULL, metadata TEXT NOT NULL, PRIMARY KEY(game,rev), UNIQUE(game,submission));
