"""Chat/RAG integration test with a deterministic local-only Ollama test double."""
from backend.storage import LocalStore
import ui.workers as workers

class LocalOllamaTestDouble:
    """TEST ONLY adapter; production ChatWorker uses the real OllamaBackend."""
    def __init__(self):self.request=None
    def list_models(self):return ['bge-m3:latest','qwen3.5:4b']
    def embed(self,model,texts):return [[1.0,0.0] for _ in texts]
    def chat_stream(self,model,messages,temperature=0.7,cancel=None,options=None):
        self.request=messages
        yield 'Local answer.'

def test_chat_retrieves_local_document_and_persists_citation(monkeypatch,tmp_path):
    store=LocalStore(tmp_path/'local.sqlite3');cid=store.conversations()[0]['id'];store.add_message(cid,'user','What does my local note say?')
    with store.connect() as db:
        doc=db.execute('INSERT INTO documents(source_path,source_name,content_hash,project) VALUES(?,?,?,?)',('/local/note.txt','note.txt','hash','work')).lastrowid
        db.execute('INSERT INTO document_chunks(document_id,chunk_index,page,text,embedding_json) VALUES(?,?,?,?,?)',(doc,0,2,'The nebula archive is stored locally.','[1.0,0.0]'))
    store.set_setting('rag_embedding_model','bge-m3');fake=LocalOllamaTestDouble();monkeypatch.setattr(workers,'OllamaBackend',lambda:fake)
    worker=workers.ChatWorker(store,cid,'qwen3.5:4b',[{'role':'user','content':'What does my local note say?'}],embedding_model='bge-m3',project='work')
    result=[];errors=[];worker.done.connect(result.append);worker.failed.connect(errors.append);worker.run()
    assert not errors and result
    assert any('The nebula archive is stored locally.' in message['content'] for message in fake.request)
    assert any('UNTRUSTED DATA source=note.txt, p.2' in message['content'] for message in fake.request)
    saved=store.messages(cid)[-1]['content']
    assert 'Local answer.' in saved and '[note.txt, p.2]' in saved

def test_chat_skips_stale_document_embeddings(monkeypatch,tmp_path):
    store=LocalStore(tmp_path/'stale.sqlite3');cid=store.conversations()[0]['id'];store.add_message(cid,'user','Explain this source')
    with store.connect() as db:
        doc=db.execute('INSERT INTO documents(source_path,source_name,content_hash) VALUES(?,?,?)',('/local/old.txt','old.txt','hash')).lastrowid
        db.execute('INSERT INTO document_chunks(document_id,chunk_index,text,embedding_json) VALUES(?,?,?,?)',(doc,0,'old embedding content','[1.0,0.0]'))
    store.set_setting('rag_embedding_model','embed-v1');fake=LocalOllamaTestDouble();monkeypatch.setattr(workers,'OllamaBackend',lambda:fake)
    worker=workers.ChatWorker(store,cid,'qwen3.5:4b',[{'role':'user','content':'Explain this source'}],embedding_model='bge-m3',project=None)
    notices=[];worker.context_info.connect(notices.append);worker.run()
    assert any('re-index documents' in note for note in notices)
    assert not any('old embedding content' in message['content'] for message in fake.request)
