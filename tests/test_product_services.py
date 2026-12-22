"""Behavior and safety regressions for the native product milestone."""
import base64
import json
import pytest
from backend.storage import LocalStore
from backend.workspace import Workspace
from backend.file_edits import FileRevision,safe_file
from backend.model_registry import ModelRegistry
from backend.memory_learning import known_preferences,commit_learning
from backend.preferences import enable_automatic_learning
from backend.attachments import inspect_image,encode_image
from backend.rag import LocalRAG


def test_reviewed_file_edit_requires_consent_preserves_backup_and_refuses_conflict(tmp_path):
    path=tmp_path/'main.py';path.write_text('value = 1\n',encoding='utf-8');revision=FileRevision(tmp_path,path)
    assert '-value = 1' in revision.diff('value = 2\n')
    with pytest.raises(PermissionError):revision.apply('value = 2\n')
    assert path.read_text()=='value = 1\n'
    revision.apply('value = 2\n',confirmed=True)
    assert next((tmp_path/'.evo-backups').iterdir()).read_text()=='value = 1\n'
    path.write_text('changed externally\n')
    with pytest.raises(RuntimeError,match='changed on disk'):revision.apply('value = 3\n',confirmed=True)
    assert path.read_text()=='changed externally\n'
    with pytest.raises(PermissionError):safe_file(tmp_path,tmp_path.parent/'outside.py')
    with pytest.raises(ValueError):safe_file(tmp_path,'program.exe')


def test_workspace_survives_reopen_archive_is_metadata_only_and_character_import_has_no_consent(tmp_path):
    store=LocalStore(tmp_path/'profile.sqlite3');ws=Workspace(store);folder=tmp_path/'source';folder.mkdir();original=folder/'keep.py';original.write_text('user code')
    ws.save_project('Demo','Local project',str(folder));note=ws.save_record('notes','Design','# Plan','Demo');task=ws.save_record('tasks','Review','Check source','Demo',status='doing',due='2026-12-01')
    ws.save_record('tasks','Reviewed','Done','Demo',task,status='done')
    assert 'Design' in ws.context('Demo') and 'Reviewed' not in ws.context('Demo')
    ws.archive_project('Demo');assert ws.projects()==[] and original.read_text()=='user code'
    ws.save_project('Demo','Restored',str(folder));assert ws.projects()[0]['name']=='Demo'
    with pytest.raises(PermissionError):ws.delete_record('notes',note)
    cid=ws.save_character({'name':'Mira','personality':'Curious','use_memory':True,'portrait':str(original)})
    exported=tmp_path/'character.json';ws.export_character(cid,exported)
    assert 'portrait' not in json.loads(exported.read_text())['character']
    imported=ws.import_character(exported)
    reopened=Workspace(LocalStore(store.path))
    assert reopened.records('notes')[0]['body']=='# Plan'
    assert reopened.records('tasks')[0]['status']=='done'
    assert next(c for c in reopened.characters() if c['id']==imported)['use_memory']==0


def test_registry_uses_exact_metadata_and_backend_capabilities_instead_of_names():
    registry=ModelRegistry()
    class API:
        def list_model_details(self):return [{'name':'embedding-vision-coder:custom','digest':'1'},{'name':'qwen2.5:0.5b','digest':'2'},{'name':'private-model:latest','digest':'3'}]
        def show_model(self,name):return {'capabilities':['embedding']} if name.startswith('qwen') else {'capabilities':['completion'],'remote_host':'cloud.invalid'} if name.startswith('private') else {}
    rows=registry.inspect(API())
    assert registry.lookup('embedding-vision-coder:custom') is None
    assert rows[0]['capabilities']==[]
    assert rows[1]['capabilities']==['embedding']
    assert rows[2]['remote'] and rows[2]['capabilities']==[]
    assert all(m['backend']=='comfyui' for m in registry.search(category='image'))
    installed=registry.search(installed=['qwen2.5:0.5b'],tab='installed')
    assert len(installed)==1 and installed[0]['ollama_tag']=='qwen2.5:0.5b'
    assert registry.search(favorites=['qwen2.5:0.5b'],tab='favorites')[0]['favorite']


@pytest.mark.parametrize('text',['I like cocaine','I work as a doctor','My political view is private','I prefer concise answers today','My identity is sensitive'])
def test_silent_learning_never_saves_arbitrary_personal_facts(text):
    assert known_preferences(text)==[]


def test_automatic_learning_arabic_allowlist_and_consent_revocation(tmp_path):
    store=LocalStore(tmp_path/'p.sqlite3');text='أفضل الردود المختصرة';items=known_preferences(text)
    assert items==[{'text':'I prefer concise answers.','category':'preference'}]
    assert commit_learning(store,items,text)==0
    enable_automatic_learning(store,explicitly_consented=True)
    assert commit_learning(store,items,text)==1
    store.set_setting('automatic_memory_consent','0')
    assert commit_learning(store,items,text)==0


def test_image_attachment_is_explicit_revision_not_arbitrary_file(tmp_path):
    path=tmp_path/'sample.png';raw=b'\x89PNG\r\n\x1a\nselected revision';path.write_bytes(raw);descriptor=inspect_image(path)
    assert base64.b64decode(encode_image(descriptor))==raw
    path.write_bytes(raw+b' changed')
    with pytest.raises(ValueError,match='changed on disk'):encode_image(descriptor)
    with pytest.raises(ValueError):inspect_image(tmp_path/'secret.txt')


def test_partial_reindex_never_compares_embeddings_from_different_models(tmp_path):
    store=LocalStore(tmp_path/'p.sqlite3');first=tmp_path/'a.md';second=tmp_path/'b.md';first.write_text('alpha local knowledge');second.write_text('beta other knowledge')
    old=LocalRAG(store,lambda texts:[[1.,0.] for _ in texts],'embed-old');new=LocalRAG(store,lambda texts:[[1.,0.] for _ in texts],'embed-new')
    old.ingest_file(first);old.ingest_file(second)
    assert len(old.search('knowledge'))==2 and new.search('knowledge')==[]
    # Same text with a new embedding model must not be skipped.
    assert not new.ingest_file(first)['skipped']
    assert [r['source_name'] for r in new.search('knowledge')]==['a.md']
    assert [r['source_name'] for r in old.search('knowledge')]==['b.md']


def test_message_edit_keeps_original_revision_until_explicit_deletion(tmp_path):
    store=LocalStore(tmp_path/'p.sqlite3');cid=store.conversations()[0]['id'];store.add_message(cid,'assistant','Original answer');mid=store.messages(cid)[0]['id']
    store.update_message(mid,'Reviewed answer')
    with store.connect() as db:assert db.execute('SELECT content FROM message_revisions WHERE message_id=?',(mid,)).fetchone()[0]=='Original answer'
    store.delete_message(mid)
    with store.connect() as db:assert db.execute('SELECT count(*) FROM message_revisions').fetchone()[0]==0


def test_cpu_compatibility_setting_only_changes_owned_child_environment(tmp_path,monkeypatch):
    from backend.runtime_manager import OllamaRuntimeManager
    import os
    runtime=tmp_path/'runtime';runtime.mkdir();(runtime/'ollama.exe').write_bytes(b'test fixture')
    calls=[]
    class Child:
        def poll(self):return None
    def spawn(**kwargs):calls.append(kwargs);return Child()
    manager=OllamaRuntimeManager(runtime,tmp_path/'models',platform_name='win32',process_factory=spawn,compute_mode='cpu')
    ready=iter([False,True]);monkeypatch.setattr(manager,'_api_ready',lambda:next(ready));monkeypatch.setattr(manager,'_port_is_in_use',lambda:False)
    before=os.environ.get('CUDA_VISIBLE_DEVICES')
    assert manager.ensure_running().managed
    assert calls[0]['env']['CUDA_VISIBLE_DEVICES']=='-1' and calls[0]['env']['OLLAMA_VULKAN']=='0'
    assert os.environ.get('CUDA_VISIBLE_DEVICES')==before


@pytest.mark.parametrize('send_headers',[False,True])
def test_cancel_interrupts_waiting_for_first_token_headers(send_headers):
    import threading,time
    from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
    from backend.ollama import OllamaBackend
    entered=threading.Event();release=threading.Event();failures=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            self.rfile.read(int(self.headers['Content-Length']))
            if send_headers:self.send_response(200);self.end_headers();self.wfile.flush()
            entered.set();release.wait(5)
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler);server_thread=threading.Thread(target=server.serve_forever,daemon=True);server_thread.start();api=OllamaBackend(f'http://127.0.0.1:{server.server_port}',timeout=30)
    def request():
        try:list(api.chat_stream('local-model',[]))
        except Exception as exc:failures.append(str(exc))
    thread=threading.Thread(target=request,daemon=True);thread.start()
    try:
        assert entered.wait(3);start=time.monotonic();api.cancel_current();thread.join(2)
        assert not thread.is_alive() and time.monotonic()-start<2 and failures
    finally:release.set();server.shutdown();server.server_close();thread.join(3);server_thread.join(3)


def test_reopening_current_profile_leaves_no_sqlite_handle_locked(tmp_path):
    path=tmp_path/'profile.sqlite3';first=LocalStore(path);second=LocalStore(path)
    assert first.integrity_check()['ok'] and second.integrity_check()['ok']
    # On Windows this fails if the migration version check leaks its connection.
    moved=path.with_suffix('.closed.sqlite3');path.rename(moved)
    assert moved.is_file()


def test_response_preferences_follow_topic_changes_but_respect_character_scope(tmp_path):
    from backend.memory import MemoryService
    store=LocalStore(tmp_path/'p.sqlite3');service=MemoryService(store)
    service.add('I prefer concise answers.',category='preference',approved=True)
    service.add('I prefer detailed answers.',category='preference',project='roleplay:1',approved=True)
    assert service.search('orbital mechanics')==[]
    assert [m['text'] for m in service.response_preferences()]==['I prefer concise answers.']
    assert [m['text'] for m in service.response_preferences('roleplay:1')]==['I prefer detailed answers.']
    assert known_preferences("An example: I prefer concise answers.")==[]
