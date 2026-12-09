-- Results of the ISTQB practice quiz (one row per finished quiz). Kept 2 years (see worker.js, PURGE).
CREATE TABLE IF NOT EXISTS results (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  created_at TEXT NOT NULL,          -- ISO date-time, UTC
  email TEXT NOT NULL,
  first_name TEXT NOT NULL,
  last_name TEXT NOT NULL,
  job TEXT NOT NULL,
  lang TEXT NOT NULL,                -- fr | en
  quiz TEXT NOT NULL,                -- istqb-foundation
  score INTEGER NOT NULL,
  total INTEGER NOT NULL,
  answers TEXT NOT NULL,             -- JSON array of the option chosen per question
  marketing INTEGER NOT NULL         -- 1 = agreed to receive training offers
);
CREATE INDEX IF NOT EXISTS results_email ON results (email, created_at);
-- Brevo set-up done by the Worker itself (list id, name attributes), see ensureBrevo() in worker.js.
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
