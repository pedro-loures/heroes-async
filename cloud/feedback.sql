CREATE TABLE IF NOT EXISTS player_feedback (
  receipt TEXT PRIMARY KEY NOT NULL,
  received INTEGER NOT NULL DEFAULT (unixepoch()),
  kind TEXT NOT NULL CHECK(kind IN ('bug','suggestion')),
  message TEXT NOT NULL CHECK(length(message) BETWEEN 1 AND 2000),
  version TEXT NOT NULL,
  system TEXT NOT NULL
);
