"""Native widget behavior with deterministic inference; genuine inference is separate."""
import os,time,copy
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import pytest
from PySide6.QtCore import QThread,Signal,QUrl
from PySide6.QtGui import QTextDocument
from PySide6.QtWidgets import QApplication,QMessageBox
from backend.storage import LocalStore
from backend.runtime_manager import RuntimeStatus
from backend.preferences import enable_automatic_learning
from backend.file_edits import FileRevision
from ui.components import SafeMarkdown,MessageBubble
from ui.product_window import ProductWindow

class NoRuntime:
    def ensure_running(self):return RuntimeStatus(False,False,'Test profile: runtime deliberately unavailable')
    def stop(self):pass

class InferenceFixture(QThread):
    chunk=Signal(str);done=Signal(str);failed=Signal(str);context_info=Signal(str);security_notice=Signal(str)
    def __init__(self,store,cid,model,messages,*args,**kwargs):super().__init__();self.model=model
    def run(self):self.chunk.emit('A local test answer.');self.done.emit('A local test answer.')
    def stop(self):pass

def pump_until(app,predicate,timeout=8):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        app.processEvents()
        if predicate():app.processEvents();return
        time.sleep(.01)
    pytest.fail('Native widget operation timed out')

@pytest.fixture
def window(tmp_path,monkeypatch):
    import ui.product_window as module
    monkeypatch.setattr(module,'ChatWorker',InferenceFixture)
    app=QApplication.instance() or QApplication([]);store=LocalStore(tmp_path/'p.sqlite3');store.set_setting('language','en')
    win=ProductWindow(store,NoRuntime());win.show()
    pump_until(app,lambda:not any(w.isRunning() for w in win._threads))
    win.models_loaded(['qwen2.5:0.5b','all-minilm:latest'])
    yield app,win
    for name in ('notes','tasks'):
        if name in win.pages:win.pages[name].dirty=False
    for editor in getattr(win.pages.get('code'),'tabs_state',{}):editor.document().setModified(False)
    win.close();pump_until(app,lambda:not win.isVisible())

def test_chat_regeneration_replaces_existing_bubble_and_no_memory_prompt(window,monkeypatch):
    app,win=window;enable_automatic_learning(win.store,explicitly_consented=True)
    monkeypatch.setattr(QMessageBox,'question',lambda *args,**kwargs:pytest.fail('Unexpected automatic confirmation popup'))
    win.new_conversation();cid=win.active_id;win.input.setPlainText('I prefer concise answers.');win.send_message()
    pump_until(app,lambda:not any(w.isRunning() for w in win._threads) and len(win.sessions.messages(cid))==2)
    assert len(win.feed.bubbles)==2
    win.message_action('regenerate',dict(win.feed.bubbles[-1].message))
    pump_until(app,lambda:not any(w.isRunning() for w in win._threads))
    assert len(win.feed.bubbles)==2 and len(win.store.messages(cid))==2
    pump_until(app,lambda:win.worker is None and not win._threads)
    assert win.feed.bubbles[-1].message['id'] is not None
    with win.store.connect() as db:assert db.execute('SELECT count(*) FROM memories').fetchone()[0]==1
    win.feed.bubbles[-1].invoke('copy');assert QApplication.clipboard().text()=='A local test answer.'

def test_all_pages_load_offline_with_english_controls_and_multilingual_content(window):
    app,win=window
    for page in ('models','memory','projects','documents','notes','tasks','code','images','roleplay','settings','downloads'):
        win.navigate(page);app.processEvents();assert win.stack.currentWidget() is win.pages[page]
    assert not win.pages['images'].generate.isEnabled()
    assert not win.pages['settings'].learning.isChecked()
    win.pages['settings'].history.setChecked(False);win.new_conversation();assert win.active_id<0
    win.input.setPlainText('This stays temporary');win.send_message();pump_until(app,lambda:not win.worker_running())
    assert all(m['content']!='This stays temporary' for c in win.store.conversations() for m in win.store.messages(c['id']))
    win.store.set_setting('language','ar');win.language_changed()
    assert win.history_toggle.toolTip()=='Conversation actions' and win.send_btn.text()=='Send'
    assert win.pages['settings'].tabs.tabText(0)=='General'
    assert win.pages['code'].ask_btn.text()=='Ask local AI'

def test_character_memories_can_be_managed_without_entering_ordinary_scope(window):
    from backend.memory import MemoryService
    app,win=window;cid=win.workspace.save_character({'name':'Mira'})
    service=MemoryService(win.store);service.add('The kingdom is fictional.',project=f'roleplay:{cid}',approved=True);service.add('My local project is private.',approved=True)
    win.navigate('memory');page=win.pages['memory'];pump_until(app,lambda:len(page.rows)==1)
    assert page.rows[0]['project']==''
    page.scope.setCurrentIndex(page.scope.findData(f'roleplay:{cid}'));pump_until(app,lambda:len(page.rows)==1 and page.rows[0]['project']==f'roleplay:{cid}')
    assert page.rows[0]['text']=='The kingdom is fictional.'

def test_ai_code_suggestion_refuses_editor_changes_after_generation(window):
    app,win=window;root=win.store.path.parent/'source';root.mkdir();file=root/'main.py';file.write_text('print(1)\n');win.workspace.save_project('Code','',str(root));win.navigate('code');page=win.pages['code'];revision=FileRevision(root,file);page.open_revision(revision);editor=page.editor()
    page.target_editor=editor;page.target_revision=copy.copy(revision);page.target_text=editor.toPlainText();page.result.setPlainText('```python\nprint(2)\n```');editor.setPlainText('print(3)\n')
    page.apply();assert file.read_text()=='print(1)\n' and 'editor changed' in win.status.text()

def test_markdown_never_loads_model_supplied_resources_or_leaks_code_buttons():
    app=QApplication.instance() or QApplication([])
    view=SafeMarkdown('![remote](https://example.invalid/private)')
    assert view.loadResource(QTextDocument.ResourceType.ImageResource,QUrl('file:///secret.png')) is None
    bubble=MessageBubble({'id':1,'role':'assistant','content':'```python\nprint(1)\n```'})
    initial=bubble.body_layout.count();bubble.render('```python\nprint(2)\n```');assert bubble.body_layout.count()==initial
    bubble.render('plain text');assert bubble.body_layout.count()==1
    bubble.deleteLater();view.deleteLater();app.processEvents()


def test_growing_chat_follows_bottom_but_never_overrides_manual_scroll(window):
    app,win=window;win.new_conversation();cid=win.active_id
    win.sessions.append(cid,'user','A long test conversation')
    win.sessions.append(cid,'assistant','\n\n'.join('Readable paragraph '+str(i) for i in range(60)))
    win.render_conversation();bar=win.feed.verticalScrollBar()
    pump_until(app,lambda:bar.maximum()>100 and bar.value()==bar.maximum())
    bar.setValue(0);assert not win.feed.follow
    win.feed.bubbles[-1].render('\n\n'.join('Expanded paragraph '+str(i) for i in range(80)))
    for _ in range(5):app.processEvents()
    assert bar.value()==0 and not win.feed.follow


def test_theme_scale_and_language_changes_preserve_clean_and_dirty_workspace_drafts(window):
    app,win=window
    win.workspace.save_record('notes','Saved note','# Text')
    win.navigate('notes');page=win.pages['notes'];page.list.setCurrentRow(0);assert not page.dirty
    source=win.store.path.parent/'clean.py';source.write_text('print(1)\n');win.navigate('code');code=win.pages['code'];code.open_revision(FileRevision(source.parent,source));editor=code.editor()
    win.store.set_setting('theme','light');win.store.set_setting('interface_scale','150');win.apply_appearance();app.processEvents()
    assert not page.dirty
    assert not editor.document().isModified()
    page.editor.setPlainText('# Unsaved draft');assert page.dirty
    win.store.set_setting('language','ar');win.language_changed();app.processEvents()
    assert page.editor.toPlainText()=='# Unsaved draft' and page.dirty
    page.editor.setPlainText('# Text');assert not page.dirty
