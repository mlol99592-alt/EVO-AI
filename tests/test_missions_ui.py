"""Actual native widgets and background mission execution using disposable files."""
import threading,time
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import QAbstractButton,QLabel
from test_premium_navigation import factory,settle
from backend.missions.plans import inventory_plan
from test_missions import draft_plan,DraftModel
from backend.storage import LocalStore

def select_mission(app,win,mid):
    win.navigate('missions');page=win.pages['missions'];page.selected=mid;page._request+=1;page.refresh()
    settle(app,lambda:page.snapshot and page.snapshot[0]['id']==mid and not page._refreshing)
    return page

def test_native_mission_review_writes_only_after_preview_and_persists(factory,tmp_path):
    app,win=factory(LocalStore(tmp_path/'profile'/'db.sqlite3'));root=tmp_path/'authorized';root.mkdir();(root/'input.txt').write_text('User original')
    mid=win.missions.create('Inventory my files',str(root));win.missions.save_plan(mid,inventory_plan());page=select_mission(app,win,mid)
    assert not page.read.isChecked() and not page.create.isChecked()
    page.read.setChecked(True);page.create.setChecked(True);page.run.click()
    settle(app,lambda:win.mission_worker is None and win.missions.get(mid)['state']=='Waiting for Approval')
    page.refresh();settle(app,lambda:page.snapshot and page.snapshot[1][1]['state']=='Awaiting Approval')
    assert not (root/'evo-inventory.md').exists();page.steps.setCurrentItem(page.steps.topLevelItem(1))
    assert 'input.txt' in page.preview.toPlainText() and page.preview.isReadOnly() and page.approve_output.isEnabled()
    page.approve_output.click();settle(app,lambda:win.mission_worker is None and win.missions.get(mid)['state']=='Completed')
    assert 'input.txt' in (root/'evo-inventory.md').read_text() and (root/'input.txt').read_text()=='User original'
    win.navigate('settings');win.navigate('missions');assert win.pages['missions'] is page
    win.store.set_setting('language','ar');win.language_changed()
    assert win.lang=='en' and win.layoutDirection()==Qt.LayoutDirection.LeftToRight
    assert all(not any('\u0600'<=char<='\u06ff' for char in widget.text()) for widget in page.findChildren(QAbstractButton))

def test_selecting_another_mission_resets_permission_choices(factory,tmp_path):
    app,win=factory(LocalStore(tmp_path/'profile'/'db.sqlite3'));root=tmp_path/'work';root.mkdir()
    mids=[win.missions.create('Mission '+str(i),str(root)) for i in range(2)]
    for mid in mids:win.missions.save_plan(mid,inventory_plan())
    page=select_mission(app,win,mids[0]);page.read.setChecked(True);page.create.setChecked(True)
    target=next(page.list.item(i) for i in range(page.list.count()) if page.list.item(i).data(Qt.ItemDataRole.UserRole)==mids[1]);page.list.setCurrentItem(target)
    assert page.snapshot is None and not page.run.isEnabled();page.approve_run();assert win.mission_worker is None
    settle(app,lambda:page.snapshot and page.snapshot[0]['id']==mids[1])
    assert not page.read.isChecked() and not page.create.isChecked()

def test_closing_app_pauses_background_mission_and_ui_keeps_ticking(factory,tmp_path,monkeypatch):
    app,win=factory(LocalStore(tmp_path/'profile'/'db.sqlite3'));root=tmp_path/'work';root.mkdir();(root/'notes.txt').write_text('Original')
    mid=win.missions.create('Draft from note',str(root),model='test');win.missions.save_plan(mid,draft_plan());page=select_mission(app,win,mid)
    entered=threading.Event()
    class Slow(DraftModel):
        def draft(self,*args):
            entered.set()
            while not self.cancel.is_set():time.sleep(.005)
            raise InterruptedError()
    from backend.missions.engine import MissionEngine
    monkeypatch.setattr(MissionEngine,'_model',lambda engine:Slow('test',engine.cancel))
    page.read.setChecked(True);page.create.setChecked(True);page.run.click()
    ticks=[];timer=QTimer();timer.setInterval(5);timer.timeout.connect(lambda:ticks.append(1));timer.start()
    settle(app,lambda:entered.is_set() and len(ticks)>5)
    win.input.setPlainText('Another chat');win.update_composer();assert not win.send_btn.isEnabled()
    win.close();settle(app,lambda:not win.isVisible());timer.stop()
    assert not win._threads and win.missions.get(mid)['state']=='Paused' and not (root/'report.md').exists()
