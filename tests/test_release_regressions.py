"""Regressions found in the Windows release audit."""
import io
import json
from threading import Event
import pytest
from backend.ollama import OllamaBackend, BackendError, _NoRedirect
from backend.runtime_manager import OllamaRuntimeManager
from ui.workers import DownloadWorker

def response(*events):
    return io.BytesIO(b''.join(json.dumps(e).encode() + b'\n' for e in events))

def test_model_stream_must_confirm_success(monkeypatch):
    api = OllamaBackend()
    monkeypatch.setattr(api, '_request', lambda *a, **kw: response({'status':'pulling','completed':1}))
    with pytest.raises(BackendError, match='before Ollama confirmed success'):
        list(api.pull_model('model', confirmed_by_user=True))

def test_chat_stream_must_confirm_completion(monkeypatch):
    api = OllamaBackend()
    monkeypatch.setattr(api, '_request', lambda *a, **kw: response({'message':{'content':'partial'}}))
    with pytest.raises(BackendError, match='before completion'):
        list(api.chat_stream('model', []))
    cancelled = Event()
    cancelled.set()
    assert list(api.chat_stream('model', [], cancel=cancelled)) == []

def test_cloud_model_tags_are_rejected_before_request(monkeypatch):
    api = OllamaBackend()
    monkeypatch.setattr(api,'_request',lambda *a,**k:pytest.fail('cloud tag reached local daemon'))
    for name in ('model:cloud','model:120b-cloud'):
        with pytest.raises(BackendError,match='Cloud model tags'):
            list(api.chat_stream(name,[]))

def test_local_api_never_follows_redirects():
    with pytest.raises(BackendError, match='redirects'):
        _NoRedirect().redirect_request(None,None,302,'',{},'https://example.com/prompt')

def test_local_api_disables_system_proxy(monkeypatch):
    import urllib.request
    monkeypatch.setenv('HTTP_PROXY','http://example.com:9999')
    api = OllamaBackend()
    # An empty ProxyHandler installs no proxy methods in the opener.
    assert not any(isinstance(h,urllib.request.ProxyHandler) and h.proxies for h in api.opener.handlers)

def test_download_progress_supports_five_gigabyte_models(monkeypatch):
    class API:
        def __init__(self, **kwargs): pass
        def pull_model(self,*args,**kwargs):
            yield {'status':'pulling','completed':4_000_000_000,'total':5_000_000_000}
            yield {'status':'success'}
    monkeypatch.setattr('ui.workers.OllamaBackend',API)
    worker = DownloadWorker('large-model')
    progress, done, failed = [], [], []
    worker.progress.connect(lambda *args:progress.append(args))
    worker.done.connect(done.append)
    worker.failed.connect(failed.append)
    worker.run()
    assert progress[0][1:] == (4_000_000_000,5_000_000_000)
    assert done == ['large-model'] and not failed

def test_runtime_retry_preserves_ownership_and_uses_configured_port(tmp_path):
    class Child:
        def poll(self): return None
    calls = []
    class API:
        def __init__(self,**kwargs): calls.append(kwargs)
        def list_models(self): return []
    manager = OllamaRuntimeManager(tmp_path,tmp_path/'models',api_factory=API,port=11439)
    manager.process = Child()
    manager.managed = True
    status = manager.ensure_running()
    assert status.available and status.managed
    assert calls[0]['base_url'] == 'http://127.0.0.1:11439'

def test_setup_download_does_not_replace_active_worker(tmp_path):
    from PySide6.QtWidgets import QApplication
    from backend.storage import LocalStore
    from backend.runtime_manager import RuntimeStatus
    from ui.main_window import MainWindow
    class NoRuntime:
        def ensure_running(self):return RuntimeStatus(False,False,'test unavailable')
        def stop(self):pass
    class ActiveDownload:
        def isRunning(self):return True
    app = QApplication.instance() or QApplication([])
    window = MainWindow(LocalStore(tmp_path/'test.sqlite3'),runtime_manager=NoRuntime())
    window.runtime_worker.wait(5000)
    app.processEvents()
    active = ActiveDownload()
    window.downloader = active
    window.download_model_entry({'ollama_tag':'qwen2.5:0.5b','size_gb':0.4})
    assert window.downloader is active
    window.models_loaded(['all-minilm:latest','qwen2.5:0.5b'])
    assert window.installed_models == ['all-minilm:latest','qwen2.5:0.5b']
    assert window.model_box.count() == 1
    assert window.model_box.currentText() == 'qwen2.5:0.5b'
    window.downloader = None
    window.close()

def test_update_link_is_private_repository_release_page():
    from ui.update_dialog import release_page
    assert release_page() == 'https://github.com/theoriginaloguricap/EVO-AI/releases'

@pytest.mark.skipif(__import__('sys').platform != 'win32', reason='Windows junction regression')
def test_delete_and_encryption_never_follow_windows_junction(tmp_path):
    import _winapi
    from backend.secure_data import wipe_folder, is_linklike
    from backend.data_protection import DataProtection
    profile = tmp_path/'profile'
    profile.mkdir()
    target = tmp_path/'outside-profile'
    target.mkdir()
    sentinel = target/'important.txt'
    sentinel.write_text('must survive', encoding='utf-8')
    junction = profile/'linked-documents'
    try:
        _winapi.CreateJunction(str(target), str(junction))
    except PermissionError as exc:
        pytest.skip(f'Creating a Windows junction is not permitted in this environment: {exc}')
    assert is_linklike(junction)
    protection = DataProtection(profile)
    protection.enable('test passphrase at least twelve')
    assert 'Symbolic links' in protection.finish()
    assert sentinel.read_text(encoding='utf-8') == 'must survive'
    wipe_folder(profile)
    assert sentinel.read_text(encoding='utf-8') == 'must survive'
