CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL,
    block TEXT NOT NULL, category TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('Open','In progress','Resolved')), updated INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, description TEXT NOT NULL,
    block TEXT NOT NULL, category TEXT NOT NULL, created INTEGER NOT NULL,
    code TEXT NOT NULL UNIQUE, request_key TEXT NOT NULL UNIQUE,
    incident_id INTEGER REFERENCES incidents(id)
);
CREATE TABLE IF NOT EXISTS updates (
    id INTEGER PRIMARY KEY, incident_id INTEGER NOT NULL REFERENCES incidents(id),
    status TEXT NOT NULL, note TEXT NOT NULL, created INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS report_incident ON reports(incident_id);
CREATE INDEX IF NOT EXISTS update_incident ON updates(incident_id,created);
