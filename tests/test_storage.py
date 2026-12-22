import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from backend.storage import LocalStore

def test_conversations_persist_and_cascade_delete(tmp_path):
    store=LocalStore(tmp_path/'data'/'db.sqlite3');conversations=store.conversations();cid=conversations[0]['id']
    store.add_message(cid,'user','احتفظ بهذا محلياً');store.add_message(cid,'assistant','حُفظ.')
    assert [m['content'] for m in store.messages(cid)]==['احتفظ بهذا محلياً','حُفظ.']
    store.rename_conversation(cid,'مشروع');assert store.conversations()[0]['title']=='مشروع'
    store.delete_conversation(cid)
    assert len(store.conversations())==1 and store.messages(cid)==[]

def test_settings_are_local_and_persistent(tmp_path):
    path=tmp_path/'store.sqlite3';store=LocalStore(path);store.set_setting('offline','1')
    assert LocalStore(path).get_setting('offline')=='1'


def test_document_delete_cascades_to_chunks_and_integrity_is_ok(tmp_path):
    store=LocalStore(tmp_path/'data'/'db.sqlite3')
    with store.connect() as db:
        cur=db.execute("INSERT INTO documents(source_path,source_name,content_hash,project) VALUES(?,?,?,?)",('/tmp/note.md','note.md','hash','work'))
        doc_id=cur.lastrowid
        db.execute('INSERT INTO document_chunks(document_id,chunk_index,page,text,embedding_json) VALUES(?,?,?,?,?)',(doc_id,0,None,'local text','[1.0,0.0]'))
        db.execute("INSERT INTO memories(text,category,source_type,project,confidence) VALUES(?,?,?,?,?)",('Likes short answers','preferences','manual','work',0.9))
    with store.connect() as db:db.execute('DELETE FROM documents WHERE id=?',(doc_id,))
    with store.connect() as db:assert db.execute('SELECT count(*) FROM document_chunks').fetchone()[0]==0
    assert store.integrity_check()=={'ok':True,'integrity':['ok'],'foreign_key_errors':[]}

def test_memory_source_conversation_is_set_null_on_delete(tmp_path):
    store=LocalStore(tmp_path/'data'/'db.sqlite3');cid=store.create_conversation('Source')
    with store.connect() as db:db.execute("INSERT INTO memories(text,source_type,source_conversation_id) VALUES(?,?,?)",('Learning Python','conversation',cid))
    with store.connect() as db:db.execute('DELETE FROM conversations WHERE id=?',(cid,))
    with store.connect() as db:assert db.execute('SELECT source_conversation_id FROM memories').fetchone()[0] is None

def test_old_memory_schema_migrates_embedding_model_column(tmp_path):
    import sqlite3
    path=tmp_path/'old.sqlite3'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE conversations(id INTEGER PRIMARY KEY,title TEXT NOT NULL,system_prompt TEXT NOT NULL DEFAULT "",created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)')
        db.execute('CREATE TABLE memories(id INTEGER PRIMARY KEY,text TEXT NOT NULL,category TEXT NOT NULL DEFAULT "other",source_type TEXT NOT NULL DEFAULT "manual",source_conversation_id INTEGER,project TEXT NOT NULL DEFAULT "",confidence REAL NOT NULL DEFAULT 1.0,embedding_json TEXT,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)')
    store=LocalStore(path)
    with store.connect() as db:assert 'embedding_model' in {row['name'] for row in db.execute('PRAGMA table_info(memories)')}
