"""Render the actual widgets with a disposable synthetic QA profile, not a mock UI."""
from __future__ import annotations
import os,sys,tempfile,time,json
from pathlib import Path
os.environ['QT_QPA_PLATFORM']='offscreen'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication,QComboBox
from backend.storage import LocalStore
from backend.workspace import Workspace
from backend.runtime_manager import RuntimeStatus
from backend.data_protection import DataProtection
from ui.main_window import MainWindow

class NoRuntime:
    def ensure_running(self):return RuntimeStatus(False,False,'UI verification profile — no inference in this visual check')
    def stop(self):pass

def main():
    output=Path(sys.argv[1]).resolve();output.mkdir(parents=True,exist_ok=True);app=QApplication([]);app.setQuitOnLastWindowClosed(False);report={}
    with tempfile.TemporaryDirectory(prefix='evo-product-preview-') as temp:
        store=LocalStore(Path(temp)/'evo_ai.sqlite3');store.set_setting('language','en');store.set_setting('first_run_complete','1');workspace=Workspace(store)
        workspace.save_project('Observatory','Plan an offline learning workspace. Notes, documents and tasks stay organized here.')
        workspace.save_record('notes','A quiet workspace','# Observatory\n\nA place to organize ideas, learn and build.\n\n- Keep context together\n- Make the next step clear\n- Review AI suggestions before applying','Observatory')
        workspace.save_record('tasks','Review the first prototype','Check the local experience and verify data retention.','Observatory',status='doing')
        workspace.save_character({'name':'Mira','description':'A fictional observatory guide.','personality':'Curious, calm and precise.','scenario':'An evening under the stars.'})
        cid=store.conversations()[0]['id'];store.rename_conversation(cid,'Design a calmer workspace');store.pin_conversation(cid,True)
        for title in ['A reading list for the weekend','Debug the project imports','Plan a research notebook','Outline a short story','Summarize the observatory notes','Compare local reasoning models','Build a useful daily routine','A focused writing session']:
            store.create_conversation(title)
        store.add_message(cid,'user','How should I organize a small local project?')
        store.add_message(cid,'assistant','Start with a clear goal, keep your notes nearby, and choose one small task.\n\n### A practical outline\n\n1. Define the outcome.\n2. Gather your documents.\n3. Review the next step.\n\n```python\ndef next_step(tasks):\n    return tasks[0] if tasks else None\n```\n\nEverything in this preview uses a disposable verification profile.')
        store.set_setting('last_conversation_id',cid)
        window=MainWindow(store,NoRuntime(),DataProtection(temp));window.show();window.resize(1380,900);report['qt_device_pixel_ratio']=window.devicePixelRatioF()
        def pump(seconds=.35):
            deadline=time.monotonic()+seconds
            while time.monotonic()<deadline:app.processEvents();time.sleep(.01)
        pump(.8)
        inventory=[{'name':m['ollama_tag'],'capabilities':m['capabilities'],'catalog':m} for m in window.registry.entries if m['id'] in ('qwen25-05b','all-minilm')]
        window.models_loaded(inventory)
        for page in ('chat','models','memory','projects','notes','tasks','documents','code','images','roleplay','downloads','settings','missions'):
            try:
                window.navigate(page);pump()
                if page=='settings':window.pages[page].tabs.setCurrentIndex(2);pump(.1)
                if page=='notes':window.pages[page].list.setCurrentRow(0);pump(.1)
                window.grab().save(str(output/(page+'-dark.png')));report[page]='rendered'
            except Exception as exc:report[page]=str(exc)
        from ui.first_run import FirstRunWizard
        wizard=FirstRunWizard(window,DataProtection(temp));wizard.show();pump()
        for number in range(1,4):
            wizard.grab().save(str(output/f'onboarding-{number}.png'));wizard.next() if number<3 else None;pump(.15)
        wizard.reject();pump()
        window.navigate('chat');window.new_conversation();pump();window.grab().save(str(output/'welcome-dark.png'));window.open_conversation(cid);pump();store.set_setting('theme','light');window.apply_appearance();pump();window.grab().save(str(output/'chat-light.png'))
        store.set_setting('theme','dark');store.set_setting('language','ar');window.language_changed();window.navigate('chat');window.active_id=cid;window.sessions.append(cid,'user','هل يمكننا تنظيم مشروع محلي؟ Mix Arabic and English.');window.sessions.append(cid,'assistant','نعم، يمكنك تنظيم ملاحظاتك ومهامك هنا.\n\n**Multilingual text:** 日本語 · 中文 · 한국어\n\nYour messages keep their original language.');window.render_conversation();pump();window.grab().save(str(output/'chat-multilingual.png'))
        window.open_conversation(cid);pump();store.set_setting('language','en');window.language_changed();window.resize(960,680);window.navigate('models');pump();window.grab().save(str(output/'models-compact.png'));report['compact_window']={'width':window.width(),'height':window.height()}
        window.toggle_sidebar();pump(.4);window.navigate('chat');pump();window.grab().save(str(output/'chat-collapsed.png'))
        window.navigate('settings');window.pages['settings'].tabs.setCurrentIndex(0);next(combo for combo in window.pages['settings'].findChildren(QComboBox) if combo.findData('150')>=0).setCurrentIndex(next(combo for combo in window.pages['settings'].findChildren(QComboBox) if combo.findData('150')>=0).findData('150'));pump();window.grab().save(str(output/'settings-scale150.png'))
        report['unsaved_drafts_after_appearance']={name:window.pages[name].dirty for name in ('notes','tasks')}
        assert not any(report['unsaved_drafts_after_appearance'].values()),'Appearance changes incorrectly marked workspace drafts modified.'
        window.close();pump(1)
        deadline=time.monotonic()+12
        while window.isVisible() and time.monotonic()<deadline:app.processEvents();time.sleep(.02)
        report['closed']=not window.isVisible()
    (output/'visual-check.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2))

if __name__=='__main__':main()
