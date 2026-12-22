"""Native product flow using genuine bundled Ollama and already installed weights.

No downloads, no ordinary profile access. Core Python runs with loopback guard;
this is not an OS firewall or a test with the network adapter disconnected.
"""
from __future__ import annotations
import argparse,json,os,sys,tempfile,time,subprocess
from pathlib import Path
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication,QMessageBox
from backend.ollama import OllamaBackend,configure_local_endpoint
from backend.runtime_manager import OllamaRuntimeManager
from backend.storage import LocalStore
from backend.workspace import Workspace
from backend.rag import LocalRAG
from backend.preferences import enable_automatic_learning
from backend import network_guard
from ui.product_window import ProductWindow

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--models',required=True);parser.add_argument('--report',required=True);parser.add_argument('--cpu',action='store_true');parser.add_argument('--port',type=int,default=11439);args=parser.parse_args()
    app=QApplication([]);app.setQuitOnLastWindowClosed(False);window=None;manager=None;report={'real_inference':True,'model':'qwen2.5:0.5b','embedding_model':'all-minilm:latest','os_network_disconnected':False,'compute_mode':'cpu' if args.cpu else 'auto'}
    previous={key:os.environ.get(key) for key in ('HTTP_PROXY','HTTPS_PROXY')}
    runtime_log=open(str(args.report)+'.runtime.log','w',encoding='utf-8')
    def spawn(**kwargs):
        kwargs['stdout']=runtime_log;kwargs['stderr']=runtime_log
        return subprocess.Popen(**kwargs)
    try:
        network_guard.enable();os.environ.update(HTTP_PROXY='http://127.0.0.1:9',HTTPS_PROXY='http://127.0.0.1:9');configure_local_endpoint(f'http://127.0.0.1:{args.port}')
        manager=OllamaRuntimeManager(Path(__file__).resolve().parents[1]/'build/windows/runtime/ollama',Path(args.models),port=args.port,startup_timeout=30,process_factory=spawn,compute_mode='cpu' if args.cpu else 'auto')
        print('Starting private runtime',flush=True);status=manager.ensure_running();report['runtime']=status.__dict__
        assert status.available and status.managed,status.message
        api=OllamaBackend(timeout=300);assert {'qwen2.5:0.5b','all-minilm:latest'}<=set(api.list_models()),'Installed test weights are required; no download is attempted.'
        with tempfile.TemporaryDirectory(prefix='evo-product-real-') as temp:
            store=LocalStore(Path(temp)/'profile.sqlite3');store.set_setting('language','en');store.set_setting('embedding_model','all-minilm:latest');store.set_setting('num_predict','100');store.set_setting('num_ctx','2048');store.set_setting('temperature','0');enable_automatic_learning(store,explicitly_consented=True)
            ws=Workspace(store);ws.save_project('Observatory','A local science workspace');ws.save_record('notes','Next step','Review the telescope.','Observatory')
            note=Path(temp)/'observatory.txt';note.write_text('The test observatory opens at 9 AM. The telescope is violet.',encoding='utf-8')
            print('Indexing test note',flush=True)
            LocalRAG(store,lambda texts:api.embed('all-minilm:latest',texts),'all-minilm:latest').ingest_file(note,'Observatory');store.set_setting('rag_embedding_model','all-minilm:latest')
            window=ProductWindow(store,manager);window.show()
            def pump(predicate,timeout=120):
                end=time.monotonic()+timeout;stable=None
                while time.monotonic()<end:
                    app.processEvents();time.sleep(.01)
                    if predicate():
                        stable=stable or time.monotonic()
                        if time.monotonic()-stable>.15:return
                    else:stable=None
                raise TimeoutError('Product flow timed out: '+window.status.text()+'; workers='+','.join(type(w).__name__ for w in window._threads if w.isRunning())+'; stream='+window._stream_text[:200])
            pump(lambda:bool(window.inventory) and not any(w.isRunning() for w in window._threads))
            report['inventory']=window.inventory
            window.model_box.setCurrentText('qwen2.5:0.5b');report['inspected_chat_models']=[window.model_box.itemText(i) for i in range(window.model_box.count())];assert 'qwen2.5:0.5b' in report['inspected_chat_models'] and 'all-minilm:latest' not in report['inspected_chat_models']
            # Any unsolicited memory modal would fail this run instead of hiding a hang.
            def forbidden(*args,**kwargs):raise AssertionError('Unexpected automatic confirmation dialog')
            QMessageBox.question=forbidden
            window.new_conversation();window.set_project('Observatory');cid=window.active_id
            print('Sending native chat',flush=True)
            window.input.setPlainText('I prefer concise answers. When does the observatory open?');window.send_message();pump(lambda:not any(w.isRunning() for w in window._threads))
            report['chat_status']=window.status.text();report['chat_messages']=store.messages(cid);answer=store.messages(cid)[-1]['content'];assert len(store.messages(cid))==2 and answer.strip() and '[observatory.txt]' in answer
            report['rag_chat_response']=answer;report['streamed_native_chat_persisted']=True
            with store.connect() as db:report['automatic_preferences_saved']=db.execute("SELECT count(*) FROM memories WHERE source_type='automatic'").fetchone()[0]
            assert report['automatic_preferences_saved']==1
            original_count=len(store.messages(cid));window.message_action('regenerate',dict(window.feed.bubbles[-1].message));pump(lambda:not any(w.isRunning() for w in window._threads))
            assert len(store.messages(cid))==original_count and len(window.feed.bubbles)==original_count
            report['regenerate_replaced_message']=True
            # Disabling history does not destroy existing saved records.
            store.set_setting('save_history','0');window.new_conversation();assert window.active_id<0
            window.input.setPlainText('أجب بالعربية فقط بجملة ترحيب قصيرة.');window.send_message();pump(lambda:not any(w.isRunning() for w in window._threads))
            assert len(window.sessions.messages(window.active_id))==2 and len(store.messages(cid))==original_count
            report['temporary_chat_not_persisted']=True
            report['multilingual_response']=window.sessions.messages(window.active_id)[-1]['content']
            assert any('\u0600'<=char<='\u06ff' for char in report['multilingual_response'])
            report['interface_language']=window.lang;assert window.lang=='en'
            report['profile_reopened_integrity']=LocalStore(store.path).integrity_check();assert report['profile_reopened_integrity']['ok']
            report['python_guard_enabled']=network_guard.is_enabled();report['passed']=True
            window.close();pump(lambda:not window.isVisible());window=None
    except Exception as exc:
        import traceback
        report.update(passed=False,error=str(exc),traceback=traceback.format_exc())
    finally:
        if window:
            window.close()
            end=time.monotonic()+15
            while window.isVisible() and time.monotonic()<end:app.processEvents();time.sleep(.01)
        if manager:manager.stop()
        report['managed_process_stopped']=not manager or manager.process is None
        runtime_log.close()
        configure_local_endpoint('http://127.0.0.1:11434');network_guard.disable()
        for key,value in previous.items():
            if value is None:os.environ.pop(key,None)
            else:os.environ[key]=value
        Path(args.report).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True,indent=2),flush=True);return 0 if report.get('passed') else 1

if __name__=='__main__':raise SystemExit(main())
