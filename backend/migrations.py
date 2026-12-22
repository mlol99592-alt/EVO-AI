"""Additive product schema. Never reset or silently downgrade a user profile."""
from __future__ import annotations

SCHEMA_VERSION = 6

def migrate_product_schema(db):
    version = db.execute('PRAGMA user_version').fetchone()[0]
    if version > SCHEMA_VERSION:
        raise RuntimeError('This profile was created by a newer EVO AI. Open it with that version.')
    columns = {row['name'] for row in db.execute('PRAGMA table_info(conversations)')}
    for name, definition in (('project', "TEXT NOT NULL DEFAULT ''"),
                             ('kind', "TEXT NOT NULL DEFAULT 'chat'"),
                             ('character_id', 'INTEGER'),
                             ('pinned', 'INTEGER NOT NULL DEFAULT 0'),
                             ('auto_title', 'INTEGER NOT NULL DEFAULT 0')):
        if name not in columns:
            db.execute(f'ALTER TABLE conversations ADD COLUMN {name} {definition}')
    if 'images_json' not in {r['name'] for r in db.execute('PRAGMA table_info(messages)')}:
        db.execute("ALTER TABLE messages ADD COLUMN images_json TEXT NOT NULL DEFAULT '[]'")
    if 'embedding_model' not in {r['name'] for r in db.execute('PRAGMA table_info(documents)')}:
        db.execute("ALTER TABLE documents ADD COLUMN embedding_model TEXT NOT NULL DEFAULT ''")
        legacy=db.execute("SELECT value FROM settings WHERE key='rag_embedding_model'").fetchone()
        if legacy:db.execute('UPDATE documents SET embedding_model=?',(legacy[0],))
    statements = [
        "CREATE TABLE IF NOT EXISTS projects(name TEXT PRIMARY KEY, description TEXT NOT NULL DEFAULT '', root_path TEXT NOT NULL DEFAULT '', archived INTEGER NOT NULL DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP)",
        "CREATE TABLE IF NOT EXISTS notes(id INTEGER PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '', project TEXT NOT NULL DEFAULT '', updated_at TEXT DEFAULT CURRENT_TIMESTAMP)",
        "CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL DEFAULT '', project TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'todo', due TEXT NOT NULL DEFAULT '', updated_at TEXT DEFAULT CURRENT_TIMESTAMP)",
        "CREATE TABLE IF NOT EXISTS characters(id INTEGER PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', personality TEXT NOT NULL DEFAULT '', background TEXT NOT NULL DEFAULT '', scenario TEXT NOT NULL DEFAULT '', portrait TEXT NOT NULL DEFAULT '', creativity REAL NOT NULL DEFAULT 0.8, response_tokens INTEGER NOT NULL DEFAULT 512, use_memory INTEGER NOT NULL DEFAULT 0)",
        "CREATE TABLE IF NOT EXISTS model_favorites(tag TEXT PRIMARY KEY)",
        "CREATE TABLE IF NOT EXISTS generations(id INTEGER PRIMARY KEY, prompt TEXT NOT NULL, path TEXT NOT NULL, settings_json TEXT NOT NULL DEFAULT '{}', created_at TEXT DEFAULT CURRENT_TIMESTAMP)",
        "CREATE TABLE IF NOT EXISTS message_revisions(id INTEGER PRIMARY KEY, message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE, content TEXT NOT NULL, saved_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)",
        "CREATE INDEX IF NOT EXISTS idx_messages_conversation_id ON messages(conversation_id,id)",
        "CREATE INDEX IF NOT EXISTS idx_conversations_kind_project ON conversations(kind,project,updated_at)",
        "CREATE INDEX IF NOT EXISTS idx_conversations_recent ON conversations(kind,character_id,pinned DESC,updated_at DESC,id DESC)",
        "CREATE INDEX IF NOT EXISTS idx_notes_project ON notes(project,updated_at)",
        "INSERT OR IGNORE INTO projects(name) SELECT DISTINCT project FROM documents WHERE project<>''",
    ]
    for sql in statements:
        db.execute(sql)
    if 'archived' not in {r['name'] for r in db.execute('PRAGMA table_info(projects)')}:
        db.execute('ALTER TABLE projects ADD COLUMN archived INTEGER NOT NULL DEFAULT 0')
    from backend.preferences import DEFAULTS
    for key,value in DEFAULTS.items():
        db.execute('INSERT OR IGNORE INTO settings(key,value) VALUES(?,?)',(key,value))
    # Legacy auto_memory meant "show approval prompts". It is deliberately not
    # interpreted as consent to silent learning; existing memories are retained.
    from backend.missions.schema import migrate
    migrate(db)
    db.execute(f'PRAGMA user_version={SCHEMA_VERSION}')
