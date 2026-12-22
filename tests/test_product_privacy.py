from backend.storage import LocalStore
from backend.chat_session import ChatSessions
from backend.preferences import MemoryPreferences,enable_automatic_learning
from backend.memory import MemoryService
from backend.memory_learning import commit_learning
import sqlite3,pytest

def test_v3_migration_keeps_data_and_never_inherits_silent_learning_consent(tmp_path):
    from contextlib import closing
    path=tmp_path/'profile.sqlite3';cid=7
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
        CREATE TABLE conversations(id INTEGER PRIMARY KEY,title TEXT NOT NULL,system_prompt TEXT NOT NULL DEFAULT '',created_at TEXT DEFAULT CURRENT_TIMESTAMP,updated_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE messages(id INTEGER PRIMARY KEY,conversation_id INTEGER REFERENCES conversations(id),role TEXT,content TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        INSERT INTO conversations(id,title) VALUES(7,'Existing chat');
        INSERT INTO messages(conversation_id,role,content) VALUES(7,'user','Existing conversation');
        INSERT INTO settings VALUES('auto_memory','1');
        PRAGMA user_version=3;
        """)
    # Seed a legacy memory using the pre-existing memory service, which has no
    # dependency on product schema or learning consent.
    class Legacy:
        def connect(self):
            from backend.storage import _ClosingConnection
            db=sqlite3.connect(path,factory=_ClosingConnection);db.row_factory=sqlite3.Row;return db
    MemoryService(Legacy()).add('I prefer concise answers.',category='preference',approved=True)
    migrated=LocalStore(path)
    assert migrated.messages(cid)[0]['content']=='Existing conversation'
    assert MemoryService(migrated).list()[0]['text']=='I prefer concise answers.'
    assert not MemoryPreferences.read(migrated).automatic_learning
    assert (tmp_path/'backups/before-v6.sqlite3').is_file()
    assert migrated.integrity_check()['ok']

def test_history_off_never_writes_future_messages_and_keeps_existing_history(tmp_path):
    store=LocalStore(tmp_path/'store.sqlite3');sessions=ChatSessions(store);cid=sessions.create();sessions.append(cid,'user','Already saved')
    store.set_setting('save_history','0');sessions.append(cid,'user','Private new message');sessions.append(cid,'assistant','Private response')
    assert [m['content'] for m in store.messages(cid)]==['Already saved']
    assert len(sessions.messages(cid))==3
    temporary=sessions.create();sessions.append(temporary,'user','Temporary conversation')
    assert temporary<0 and all('Temporary' not in m['content'] for c in store.conversations() for m in store.messages(c['id']))

def test_history_and_memory_are_independent_and_learning_needs_consent(tmp_path):
    store=LocalStore(tmp_path/'store.sqlite3');store.set_setting('save_history','0')
    assert MemoryPreferences.read(store).long_term_memory
    with pytest.raises(PermissionError):enable_automatic_learning(store,explicitly_consented=False)
    candidates=[{'text':'I prefer concise answers.','category':'preference'}]
    assert commit_learning(store,candidates,'I prefer concise answers.')==0
    enable_automatic_learning(store,explicitly_consented=True)
    assert commit_learning(store,candidates,'I prefer concise answers.')==1
    store.set_setting('long_term_memory','0')
    assert commit_learning(store,candidates,'I prefer concise answers.')==0
    assert len(MemoryService(store).list())==1

@pytest.mark.parametrize('text',['I like my password hunter2','I prefer concise answers and my phone is 5551234567','I like my medical diagnosis','I like a temporary plan today'])
def test_automatic_learning_rejects_sensitive_or_temporary_source(tmp_path,text):
    store=LocalStore(tmp_path/'s.sqlite3');enable_automatic_learning(store,explicitly_consented=True)
    assert commit_learning(store,[{'text':text,'category':'preference'}],text)==0
    assert MemoryService(store).list()==[]

def test_roleplay_memory_never_leaks_into_ordinary_retrieval(tmp_path):
    store=LocalStore(tmp_path/'s.sqlite3');memory=MemoryService(store)
    memory.add('The violet kingdom is fictional.',project='roleplay:7',approved=True)
    assert memory.search('violet kingdom')==[]
    assert memory.search('violet kingdom',project='roleplay:7')

def test_future_schema_is_refused_without_downgrade(tmp_path):
    path=tmp_path/'future.sqlite3'
    with sqlite3.connect(path) as db:db.execute('PRAGMA user_version=100')
    with pytest.raises(RuntimeError):LocalStore(path)
    with sqlite3.connect(path) as db:assert db.execute('PRAGMA user_version').fetchone()[0]==100
