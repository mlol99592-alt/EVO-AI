"""Additive mission tables. Kept separate from ordinary chat and personal memory."""

def migrate(db):
    for sql in (
        """CREATE TABLE IF NOT EXISTS missions(
        id INTEGER PRIMARY KEY, goal TEXT NOT NULL, project TEXT NOT NULL DEFAULT '',
        root TEXT NOT NULL DEFAULT '', model TEXT NOT NULL DEFAULT '',
        state TEXT NOT NULL DEFAULT 'Planning', plan_json TEXT NOT NULL DEFAULT '{}',
        approved_hash TEXT NOT NULL DEFAULT '', control TEXT NOT NULL DEFAULT '',
        error TEXT NOT NULL DEFAULT '', runs INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
        """CREATE TABLE IF NOT EXISTS mission_steps(
        mission_id INTEGER NOT NULL REFERENCES missions(id) ON DELETE CASCADE,
        position INTEGER NOT NULL, step_id TEXT NOT NULL, spec_json TEXT NOT NULL,
        state TEXT NOT NULL DEFAULT 'Pending', attempts INTEGER NOT NULL DEFAULT 0,
        result_json TEXT NOT NULL DEFAULT '{}', intent_json TEXT NOT NULL DEFAULT '{}',
        error TEXT NOT NULL DEFAULT '', PRIMARY KEY(mission_id,position))""",
        """CREATE TABLE IF NOT EXISTS mission_events(
        id INTEGER PRIMARY KEY, mission_id INTEGER NOT NULL REFERENCES missions(id) ON DELETE CASCADE,
        kind TEXT NOT NULL, message TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""",
        """CREATE TABLE IF NOT EXISTS mission_grants(
        id INTEGER PRIMARY KEY, mission_id INTEGER NOT NULL REFERENCES missions(id) ON DELETE CASCADE,
        capability TEXT NOT NULL, root TEXT NOT NULL, identity TEXT NOT NULL,
        expires REAL NOT NULL, revoked INTEGER NOT NULL DEFAULT 0)""",
        """CREATE TABLE IF NOT EXISTS mission_owner(
        slot INTEGER PRIMARY KEY CHECK(slot=1), mission_id INTEGER NOT NULL,
        token TEXT NOT NULL, pid INTEGER NOT NULL, process_created REAL NOT NULL)""",
        'CREATE INDEX IF NOT EXISTS idx_missions_recent ON missions(updated_at DESC,id DESC)',
        'CREATE INDEX IF NOT EXISTS idx_mission_events ON mission_events(mission_id,id)',
    ):
        db.execute(sql)
