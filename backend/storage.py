"""SQLite persistence for chats, RAG documents, embeddings and approved memories."""
import sqlite3
from contextlib import closing
from pathlib import Path

class _ClosingConnection(sqlite3.Connection):
    """Make `with store.connect()` both transact and close the handle."""
    def __exit__(self, exc_type, exc, tb):
        try:
            return super().__exit__(exc_type, exc, tb)
        finally:
            self.close()

class LocalStore:
    def __init__(self,path):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True)
        self._backup_before_migration()
        self._init()
    def _backup_before_migration(self):
        if not self.path.is_file() or self.path.stat().st_size==0:return
        with closing(sqlite3.connect(self.path)) as source:
            version=source.execute('PRAGMA user_version').fetchone()[0]
            from backend.migrations import SCHEMA_VERSION
            if version>SCHEMA_VERSION:raise RuntimeError('This profile requires a newer EVO AI version.')
            if version>=SCHEMA_VERSION:return
            backup=self.path.parent/'backups'/f'before-v{SCHEMA_VERSION}.sqlite3'
            from backend.secure_data import is_linklike
            if is_linklike(backup.parent) or is_linklike(backup):raise PermissionError('Migration backups cannot use linked paths.')
            if backup.exists():return
            backup.parent.mkdir(exist_ok=True)
            with closing(sqlite3.connect(backup)) as target:source.backup(target)
    def connect(self):
        db=sqlite3.connect(self.path,timeout=15,factory=_ClosingConnection)
        db.row_factory=sqlite3.Row;db.execute('PRAGMA foreign_keys=ON');db.execute('PRAGMA journal_mode=WAL');db.execute('PRAGMA synchronous=NORMAL')
        return db
    def _init(self):
        with self.connect() as db:
            db.executescript('''
            CREATE TABLE IF NOT EXISTS conversations(id INTEGER PRIMARY KEY, title TEXT NOT NULL, system_prompt TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE, role TEXT NOT NULL CHECK(role IN ('system','user','assistant')), content TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, source_path TEXT NOT NULL, source_name TEXT NOT NULL, content_hash TEXT NOT NULL, project TEXT NOT NULL DEFAULT '', added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, UNIQUE(source_path,project));
            CREATE TABLE IF NOT EXISTS document_chunks(id INTEGER PRIMARY KEY, document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE, chunk_index INTEGER NOT NULL, page INTEGER, text TEXT NOT NULL, embedding_json TEXT NOT NULL, UNIQUE(document_id,chunk_index));
            CREATE INDEX IF NOT EXISTS idx_document_chunks_document ON document_chunks(document_id);
            CREATE TABLE IF NOT EXISTS memories(id INTEGER PRIMARY KEY, text TEXT NOT NULL, category TEXT NOT NULL DEFAULT 'other', source_type TEXT NOT NULL DEFAULT 'manual', source_conversation_id INTEGER REFERENCES conversations(id) ON DELETE SET NULL, project TEXT NOT NULL DEFAULT '', confidence REAL NOT NULL DEFAULT 1.0, embedding_json TEXT, embedding_model TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            CREATE INDEX IF NOT EXISTS idx_memories_project ON memories(project);
            ''')
            memory_columns={row['name'] for row in db.execute('PRAGMA table_info(memories)')}
            if 'embedding_model' not in memory_columns:db.execute('ALTER TABLE memories ADD COLUMN embedding_model TEXT')
            from backend.migrations import migrate_product_schema
            migrate_product_schema(db)
            if db.execute('SELECT count(*) FROM conversations').fetchone()[0]==0:
                db.execute("INSERT INTO conversations(title,auto_title) VALUES ('New chat',1)")
    def integrity_check(self):
        with self.connect() as db:
            rows=[r[0] for r in db.execute('PRAGMA integrity_check')]
            foreign=[tuple(r) for r in db.execute('PRAGMA foreign_key_check')]
        return {'ok':rows==['ok'] and not foreign,'integrity':rows,'foreign_key_errors':foreign}
    def conversations(self):
        with self.connect() as db:return [dict(r) for r in db.execute('SELECT * FROM conversations ORDER BY updated_at DESC,id DESC')]
    def create_conversation(self,title='New chat'):
        with self.connect() as db:
            cur=db.execute('INSERT INTO conversations(title,auto_title) VALUES(?,1)',(title,));return cur.lastrowid
    def rename_conversation(self,cid,title):
        title=(title.strip() or 'New chat')[:100]
        with self.connect() as db:db.execute('UPDATE conversations SET title=?,auto_title=0,updated_at=CURRENT_TIMESTAMP WHERE id=?',(title,cid))
    def conversation(self,cid):
        with self.connect() as db:
            row=db.execute('SELECT * FROM conversations WHERE id=?',(cid,)).fetchone()
            return dict(row) if row else None
    def conversation_page(self,query='',kind='chat',character_id=None,*,limit=60,offset=0):
        with self.connect() as db:
            sql='SELECT c.* FROM conversations c WHERE 1=1';args=[]
            if kind is not None:sql+=' AND c.kind=?';args.append(kind)
            if character_id is not None:sql+=' AND c.character_id=?';args.append(character_id)
            if query.strip():
                sql+=' AND (c.title LIKE ? ESCAPE "!" OR EXISTS(SELECT 1 FROM messages m WHERE m.conversation_id=c.id AND m.content LIKE ? ESCAPE "!"))'
                pattern='%'+query.replace('!','!!').replace('%','!%').replace('_','!_')+'%';args.extend([pattern,pattern])
            sql+=' ORDER BY c.pinned DESC,c.updated_at DESC,c.id DESC LIMIT ? OFFSET ?';args.extend([max(1,min(500,int(limit))),max(0,int(offset))])
            return [dict(row) for row in db.execute(sql,args)]
    def pin_conversation(self,cid,pinned):
        with self.connect() as db:db.execute('UPDATE conversations SET pinned=? WHERE id=?',(int(bool(pinned)),cid))
    def move_conversation(self,cid,project):
        with self.connect() as db:db.execute('UPDATE conversations SET project=? WHERE id=?',(project,cid))
    def auto_title(self,cid,title):
        with self.connect() as db:db.execute('UPDATE conversations SET title=?,auto_title=0 WHERE id=? AND auto_title=1',(title[:100],cid))
    def delete_conversation(self,cid):
        with self.connect() as db:db.execute('DELETE FROM conversations WHERE id=?',(cid,))
        if not self.conversations():self.create_conversation()
    def messages(self,cid):
        with self.connect() as db:return [dict(r) for r in db.execute('SELECT * FROM messages WHERE conversation_id=? ORDER BY id',(cid,))]
    def message_page(self,cid,before_id=None,limit=40):
        with self.connect() as db:
            sql='SELECT * FROM messages WHERE conversation_id=?';args=[cid]
            if before_id is not None:sql+=' AND id<?';args.append(before_id)
            sql+=' ORDER BY id DESC LIMIT ?';args.append(max(1,min(200,int(limit))))
            return list(reversed([dict(r) for r in db.execute(sql,args)]))
    def search_conversations(self,query='',kind='chat',character_id=None):
        with self.connect() as db:
            sql='SELECT c.* FROM conversations c WHERE c.kind=?';args=[kind]
            if character_id is not None:sql+=' AND c.character_id=?';args.append(character_id)
            if query.strip():
                sql+=' AND (c.title LIKE ? ESCAPE "!" OR EXISTS(SELECT 1 FROM messages m WHERE m.conversation_id=c.id AND m.content LIKE ? ESCAPE "!"))'
                pattern='%'+query.replace('!','!!').replace('%','!%').replace('_','!_')+'%';args.extend([pattern,pattern])
            sql+=' ORDER BY c.updated_at DESC,c.id DESC LIMIT 500'
            return [dict(r) for r in db.execute(sql,args)]
    def update_message(self,message_id,content):
        if not content.strip():raise ValueError('Message cannot be empty.')
        with self.connect() as db:
            db.execute('INSERT INTO message_revisions(message_id,content) SELECT id,content FROM messages WHERE id=? AND content<>?',(message_id,content))
            db.execute('UPDATE messages SET content=? WHERE id=?',(content,message_id))
    def delete_message(self,message_id):
        with self.connect() as db:db.execute('DELETE FROM messages WHERE id=?',(message_id,))
    def add_message(self,cid,role,content):
        with self.connect() as db:
            db.execute('INSERT INTO messages(conversation_id,role,content) VALUES(?,?,?)',(cid,role,content))
            db.execute('UPDATE conversations SET updated_at=CURRENT_TIMESTAMP WHERE id=?',(cid,))
            if role=='user':
                row=db.execute('SELECT title FROM conversations WHERE id=?',(cid,)).fetchone()
                if row and row['title']=='محادثة جديدة':db.execute('UPDATE conversations SET title=? WHERE id=?',(content[:48].replace('\n',' '),cid))
    def get_setting(self,key,default=None):
        with self.connect() as db:
            row=db.execute('SELECT value FROM settings WHERE key=?',(key,)).fetchone();return row['value'] if row else default
    def set_setting(self,key,value):
        with self.connect() as db:db.execute('INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value',(key,str(value)))
