"""English chrome, multilingual content, and paginated/race-safe navigation."""
import os,time,threading,sqlite3
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import pytest
from PySide6.QtCore import Qt,QTimer,QThread,Signal,QUrl
from PySide6.QtGui import QFont,QRawFont,QTextCursor
from PySide6.QtWidgets import QApplication,QAbstractButton,QLabel,QLineEdit,QMessageBox,QInputDialog
from backend.storage import LocalStore
from backend.runtime_manager import RuntimeStatus
from backend.workspace import Workspace
from ui.main_window import MainWindow
from ui.components import SafeMarkdown,MessageBubble
from ui.first_run import FirstRunWizard
from backend.data_protection import DataProtection

def settle(app,predicate,timeout=10):
    deadline=time.monotonic()+timeout;stable=None
    while time.monotonic()<deadline:
        app.processEvents();time.sleep(.005)
        if predicate():
            stable=stable or time.monotonic()
            if time.monotonic()-stable>.05:return
        else:stable=None
    pytest.fail('Native UI operation did not settle')

class NoRuntime:
    def ensure_running(self):return RuntimeStatus(False,False,'Test runtime unavailable')
    def stop(self):pass

@pytest.fixture
def factory(tmp_path,monkeypatch):
    monkeypatch.setattr('ui.product_window.detect',lambda path:{'ram_gb':16,'free_disk_gb':100,'gpu':None,'os':'Windows','arch':'amd64','cpu':'Test CPU'})
    app=QApplication.instance() or QApplication([]);windows=[]
    def make(store=None):
        store=store or LocalStore(tmp_path/'profile.sqlite3');win=MainWindow(store,NoRuntime());win.show();windows.append(win)
        settle(app,lambda:not win._threads and not win._loading_chat);win.models_loaded(['qwen2.5:0.5b']);return app,win
    yield make
    for win in windows:
        for name in ('notes','tasks'):
            if name in win.pages:win.pages[name].dirty=False
        win.close();settle(app,lambda:not win.isVisible())

def test_history_thousands_are_paged_and_queried_outside_gui(factory,tmp_path):
    store=LocalStore(tmp_path/'large.sqlite3')
    with store.connect() as db:
        db.executemany('INSERT INTO conversations(title) VALUES(?)',[(f'Research chat {i:04d}',) for i in range(4200)])
    calls=[];original=store.conversation_page;main_thread=threading.get_ident()
    def page(*args,**kwargs):calls.append((threading.get_ident(),kwargs));return original(*args,**kwargs)
    store.conversation_page=page;app,win=factory(store)
    assert win.chat_list.count()==60 and win.more_chats.isVisible()
    assert calls and all(thread!=main_thread and values['limit']==60 for thread,values in calls)
    win.refresh_conversations(append=True);settle(app,lambda:not win._threads)
    assert win.chat_list.count()==120
    win.history_search.setText('Research chat 4199');settle(app,lambda:not win._threads and win.chat_list.count()==1)
    assert win.chat_list.item(0).text()=='Research chat 4199'

def test_pin_project_and_last_opened_chat_persist_without_changing_messages(factory,tmp_path,monkeypatch):
    app,win=factory();store=win.store;ws=Workspace(store);ws.save_project('Local notes')
    cid=store.create_conversation('An existing multilingual title');store.add_message(cid,'user','日本語 · العربية · 中文 · 한국어')
    win.open_conversation(cid);settle(app,lambda:not win._threads and not win._loading_chat)
    win.pin_chat(cid);win.move_chat(cid,'Local notes');settle(app,lambda:not win._threads)
    assert store.conversation(cid)['pinned']==1 and store.conversation(cid)['project']=='Local notes'
    monkeypatch.setattr(QInputDialog,'getText',lambda *a,**kw:('A clearer title',True));win.rename_chat(cid);settle(app,lambda:not win._threads)
    assert store.conversation(cid)['title']=='A clearer title'
    win.close();settle(app,lambda:not win.isVisible())
    _,second=factory(LocalStore(store.path))
    assert second.active_id==cid and second.heading.full_text=='A clearer title'
    assert second.feed.bubbles[0]._text=='日本語 · العربية · 中文 · 한국어'
    assert second.chat_list.item(0).data(Qt.ItemDataRole.UserRole)==cid

def test_fast_switch_discards_stale_loads_and_preserves_event_loop(factory,monkeypatch):
    app,win=factory();store=win.store;a=store.create_conversation('Slow chat');b=store.create_conversation('Latest selection')
    store.add_message(a,'user','This belongs to A');store.add_message(b,'user','This belongs to B');original=store.message_page
    def read(cid,*args,**kwargs):
        if cid==a:time.sleep(.15)
        return original(cid,*args,**kwargs)
    monkeypatch.setattr(store,'message_page',read);ticks=[];timer=QTimer();timer.setInterval(10);timer.timeout.connect(lambda:ticks.append(1));timer.start()
    win.open_conversation(a);win.open_conversation(b);settle(app,lambda:not win._threads and not win._loading_chat);timer.stop()
    assert len(ticks)>2 and win.active_id==b and win.heading.full_text=='Latest selection'
    assert [bubble._text for bubble in win.feed.bubbles]==['This belongs to B']
    for i in range(12):
        cid=store.create_conversation(f'Visited {i}');store.add_message(cid,'user','A persisted message');win.open_conversation(cid);settle(app,lambda:not win._threads and not win._loading_chat)
    assert len(win.sessions.items)<=8

def test_scroll_position_is_preserved_across_chat_switches(factory):
    app,win=factory();store=win.store;a=store.create_conversation('Long chat');b=store.create_conversation('Another chat')
    for i in range(70):store.add_message(a,'assistant',f'Paragraph {i}\n\nA readable discussion of local projects.')
    win.open_conversation(a);settle(app,lambda:not win._threads and win.feed.verticalScrollBar().maximum()>500)
    bar=win.feed.verticalScrollBar();bar.setValue(250);app.processEvents();assert not win.feed.follow
    win.open_conversation(b);settle(app,lambda:not win._threads and not win._loading_chat)
    win.open_conversation(a);settle(app,lambda:not win._threads and not win._loading_chat)
    assert abs(bar.value()-250)<20 and not win.feed.follow

def test_english_controls_ignore_legacy_arabic_locale_and_keep_content(factory):
    app,win=factory();win.store.set_setting('language','ar');win.language_changed()
    for page in ('models','memory','projects','documents','notes','tasks','code','roleplay','images','downloads','settings'):
        win.navigate(page);app.processEvents()
    assert win.layoutDirection()==Qt.LayoutDirection.LeftToRight and win.lang=='en'
    import re
    for widget in win.findChildren(QAbstractButton)+win.findChildren(QLabel):
        assert not re.search('[\u0600-\u06ff]',widget.text()),widget.text()
    wizard=FirstRunWizard(win,DataProtection(win.store.path.parent));assert 'Set up' in wizard.windowTitle();assert 'Hardware' in wizard.page(wizard.pageIds()[0]).title();wizard.reject()
    assert win.store.get_setting('language')=='ar' # UI does not rewrite old preferences or user language.
    text='مرحبا بالعالم — English · 日本語 · 中文 · 한국어'
    bubble=MessageBubble({'id':1,'role':'assistant','content':text},lang='ar');bubble.invoke('copy');assert QApplication.clipboard().text()==text
    view=bubble.findChild(SafeMarkdown);assert text in view.toPlainText();assert view.document().defaultTextOption().textDirection()==Qt.LayoutDirection.LayoutDirectionAuto
    raw=QRawFont.fromFont(QFont('Noto Sans CJK SC',12))
    assert all(raw.supportsCharacter(ord(char)) for char in '日中한')
    bubble.deleteLater()

def test_composer_expands_and_empty_send_stays_disabled(factory):
    app,win=factory();win.new_conversation();assert not win.send_btn.isEnabled();initial=win.input.height()
    win.input.setPlainText('مرحبا\n日本語\n中文\n한국어\nEnglish\nMore text');app.processEvents()
    assert win.input.height()>initial and win.send_btn.isEnabled()
    win.input.clear();app.processEvents();assert win.input.height()==initial and not win.send_btn.isEnabled()

def test_links_require_a_safe_scheme_and_explicit_click_consent(factory,monkeypatch):
    app,_=factory();opened=[];notices=[]
    monkeypatch.setattr(QMessageBox,'information',lambda *args:notices.append(args[2]));monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.StandardButton.Cancel)
    monkeypatch.setattr('ui.components.QDesktopServices.openUrl',lambda url:opened.append(url.toString()))
    view=SafeMarkdown();view.open_link(QUrl('file:///private.txt'));view.open_link(QUrl('javascript:alert(1)'));view.open_link(QUrl('https://example.com/'))
    assert len(notices)==2 and not opened
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.StandardButton.Yes);view.open_link(QUrl('https://example.com/'))
    assert opened==['https://example.com/'];view.deleteLater()

def test_schema4_upgrade_keeps_unicode_history_and_explicit_memory_consent(tmp_path):
    path=tmp_path/'legacy.sqlite3';store=LocalStore(path);cid=store.conversations()[0]['id'];store.rename_conversation(cid,'مشروع 日本語');store.add_message(cid,'user','محتوى محفوظ');store.set_setting('language','ar');store.set_setting('automatic_memory_consent','1')
    with store.connect() as db:db.execute('PRAGMA user_version=4')
    reopened=LocalStore(path)
    assert reopened.messages(cid)[0]['content']=='محتوى محفوظ' and reopened.conversation(cid)['title']=='مشروع 日本語'
    assert reopened.get_setting('automatic_memory_consent')=='1' and (tmp_path/'backups/before-v6.sqlite3').is_file()
    assert reopened.integrity_check()['ok']

def test_clicking_current_sidebar_chat_returns_from_settings(factory):
    app,win=factory();item=win.chat_list.currentItem();assert item is not None
    cid=win.active_id;win.navigate('settings');assert win.current_page=='settings'
    win.chat_list.itemClicked.emit(item)
    assert win.current_page=='chat' and win.active_id==cid and win.stack.currentWidget() is win.pages['chat']

class StreamingFixture(QThread):
    chunk=Signal(str);done=Signal(str);failed=Signal(str);context_info=Signal(str);security_notice=Signal(str)
    requests=[]
    def __init__(self,store,cid,model,messages,*args,**kwargs):super().__init__();self.model=model;self.cancel=False;self.requests.append(messages)
    def run(self):
        text=''
        for part in ('A ','streamed ','local ','answer.'):
            self.msleep(35)
            if self.cancel:break
            text+=part;self.chunk.emit(part)
        self.done.emit(text)
    def stop(self):self.cancel=True

def test_navigation_during_streaming_never_writes_to_the_wrong_chat(factory,monkeypatch):
    monkeypatch.setattr('ui.product_window.ChatWorker',StreamingFixture)
    app,win=factory();win.new_conversation();a=win.active_id;win.input.setPlainText('First chat request');win.send_message();assert win.worker_running()
    win.new_conversation();b=win.active_id;assert b!=a and win.current_page=='chat'
    settle(app,lambda:not win._threads)
    assert [m['role'] for m in win.store.messages(a)]==['user','assistant']
    assert win.store.messages(b)==[] and win.feed.bubbles==[]
    assert int(win.store.get_setting('last_conversation_id'))==b

def test_edit_resend_uses_edited_prefix_and_preserves_other_records(factory,monkeypatch):
    monkeypatch.setattr('ui.product_window.ChatWorker',StreamingFixture);StreamingFixture.requests=[]
    app,win=factory();win.new_conversation();cid=win.active_id;win.input.setPlainText('An original question');win.send_message();settle(app,lambda:not win._threads)
    monkeypatch.setattr(QInputDialog,'getMultiLineText',lambda *a,**kw:('سؤال جديد بالعربية',True))
    win.message_action('edit',dict(win.feed.bubbles[0].message));settle(app,lambda:not win._threads)
    assert len(win.store.messages(cid))==2 and win.store.messages(cid)[0]['content']=='سؤال جديد بالعربية'
    assert next(row['content'] for row in reversed(StreamingFixture.requests[-1]) if row['role']=='user')=='سؤال جديد بالعربية'
    assert not any('only in English' in row.get('content','') for row in StreamingFixture.requests[-1])

def test_markdown_tables_and_code_copy_keep_unicode(factory):
    from PySide6.QtGui import QTextTable
    from PySide6.QtWidgets import QPushButton
    app,_=factory();view=SafeMarkdown('| Language | Text |\n| --- | --- |\n| Arabic | مرحبا |\n| Japanese | 日本語 |')
    assert any(isinstance(frame,QTextTable) and frame.rows()==3 for frame in view.document().rootFrame().childFrames())
    view.selectAll();view.copy();assert 'مرحبا' in QApplication.clipboard().text() and '日本語' in QApplication.clipboard().text()
    code='print("مرحبا · 日本語 · 한국어")';bubble=MessageBubble({'id':1,'role':'assistant','content':'```python\n'+code+'\n```'})
    next(btn for btn in bubble.findChildren(QPushButton) if btn.text()=='Copy code').click();assert QApplication.clipboard().text()==code
    bubble.deleteLater();view.deleteLater()

def test_onboarding_is_modern_and_never_reuses_chat_status_for_downloads(factory):
    from PySide6.QtWidgets import QWizard
    app,win=factory();win.status.setText('An old chat notice');wizard=FirstRunWizard(win,DataProtection(win.store.path.parent));wizard._refresh_status()
    assert wizard.wizardStyle()==QWizard.WizardStyle.ModernStyle
    assert not wizard.hardware_label.isVisible() and wizard.recommendation_label.text()
    assert 'old chat' not in wizard.download_status.text()
    wizard.reject()

def test_composer_keeps_keyboard_focus_after_streaming(factory,monkeypatch):
    monkeypatch.setattr('ui.product_window.ChatWorker',StreamingFixture)
    app,win=factory();win.new_conversation();win.input.setFocus();app.processEvents();assert win.input.hasFocus()
    win.input.setPlainText('A question');win.send_message();settle(app,lambda:not win._threads)
    assert win.input.hasFocus()

def test_download_progress_is_on_downloads_page_and_context_instructions_target_the_clicked_chat(factory,monkeypatch):
    app,win=factory();win.navigate('downloads');assert win.progress.parentWidget() is win.pages['downloads']
    a=win.active_id;b=win.store.create_conversation('Another chat');win.open_conversation(b);settle(app,lambda:not win._threads)
    win.open_conversation(a);settle(app,lambda:not win._threads)
    monkeypatch.setattr(QInputDialog,'getMultiLineText',lambda *a,**kw:('Use concise bullet points.',True))
    win.edit_chat_instructions(b)
    assert win.store.conversation(b)['system_prompt']=='Use concise bullet points.' and win.store.conversation(a)['system_prompt']==''

def test_restored_roleplay_keeps_character_context_and_memory_scope(factory,tmp_path,monkeypatch):
    store=LocalStore(tmp_path/'roleplay.sqlite3');ws=Workspace(store);char=ws.save_character({'name':'Mira','personality':'Curious','use_memory':False})
    from backend.chat_session import ChatSessions
    cid=ChatSessions(store).create('A character scene',kind='roleplay',character_id=char);store.set_setting('last_conversation_id',cid)
    app,win=factory(store);assert win.active_character['id']==char and win.active_kind=='roleplay'
    win.refresh_conversations();settle(app,lambda:not win._threads);win.navigate('settings');win.open_conversation(cid);settle(app,lambda:not win._threads)
    assert win.active_character['id']==char and win.conversation()['kind']=='roleplay'

def test_user_titles_and_backend_notices_are_never_interpreted_as_html(factory):
    app,win=factory();title='<b>Keep this literal — مرحبا</b>'
    cid=win.store.create_conversation(title);win.open_conversation(cid);settle(app,lambda:not win._threads)
    assert win.heading.textFormat()==Qt.TextFormat.PlainText and win.heading.full_text==title
    win.status.setText('<img src="file:///private.png">')
    assert win.status.textFormat()==Qt.TextFormat.PlainText

def test_history_off_never_persists_a_private_automatic_title_in_an_existing_chat(factory,monkeypatch):
    monkeypatch.setattr('ui.product_window.ChatWorker',StreamingFixture)
    app,win=factory();win.new_conversation();cid=win.active_id;win.store.set_setting('save_history','0')
    win.input.setPlainText('A private question that must stay in this session');win.send_message();settle(app,lambda:not win._threads)
    assert win.store.messages(cid)==[] and win.store.conversation(cid)['title']=='New chat'
