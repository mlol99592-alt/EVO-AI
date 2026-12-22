"""Missions: real execution, scoped grants, output previews and persistent evidence."""
from __future__ import annotations
import json
from pathlib import Path
from PySide6.QtCore import Qt,QThread,Signal,QTimer
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QSplitter,
    QPlainTextEdit,QLineEdit,QComboBox,QListWidget,QListWidgetItem,QTreeWidget,QTreeWidgetItem,
    QCheckBox,QDialog,QDialogButtonBox,QFileDialog,QMessageBox,QGroupBox,QInputDialog,QScrollArea,QLayout,QSizePolicy,QHeaderView)
from backend.missions.repository import MissionRepository
from backend.missions.engine import MissionEngine
from backend.missions.permissions import MissionPermissions
from backend.missions.plans import inventory_plan,validate_plan
from ui.components import button,text_label
from ui.chat_controls import ElidedLabel

class MissionWorker(QThread):
    failed=Signal(str)
    def __init__(self,engine,action,position=None):
        super().__init__();self.engine=engine;self.action=action;self.position=position
    def stop(self,action='pause'):self.engine.stop(action)
    def run(self):
        try:
            if self.action=='plan':self.engine.plan()
            elif self.action=='reconcile':self.engine.reconcile(self.position)
            else:self.engine.run()
        except Exception as exc:self.failed.emit(str(exc))

class NewMissionDialog(QDialog):
    def __init__(self,owner):
        super().__init__(owner);self.setWindowTitle('New mission');self.resize(680,560)
        layout=QVBoxLayout(self);layout.addWidget(text_label('What would you like to accomplish?','Title'))
        self.goal=QPlainTextEdit();self.goal.setPlaceholderText('Describe the outcome, input files and checks you expect. You can write in any language.');self.goal.setMaximumHeight(160);layout.addWidget(self.goal)
        form=QFormLayout();self.root=QLineEdit();self.root.setReadOnly(True);self.root.setPlaceholderText('Select a specific working folder')
        folder=QHBoxLayout();folder.addWidget(self.root,1);folder.addWidget(button('Choose…',self.choose));form.addRow('Working folder',folder)
        self.project=QComboBox();self.project.addItem('Personal','')
        for project in owner.workspace.projects():self.project.addItem(project['name'],project['name'])
        form.addRow('Project',self.project)
        self.mode=QComboBox();self.mode.addItem('AI-generated plan','ai');self.mode.addItem('File inventory recipe · no model needed','inventory');form.addRow('Planning',self.mode)
        self.model=QComboBox()
        for entry in owner.inventory:
            if 'completion' in entry.get('capabilities',[]) and not entry.get('remote'):self.model.addItem(entry['name'])
        self.model.setCurrentText(owner.model_box.currentText());form.addRow('Local model',self.model);layout.addLayout(form)
        layout.addWidget(text_label('Missions save goals, plans, file excerpts and activity locally, independently of chat-history settings. Selecting a folder does not grant access; review permissions before running.','Muted'))
        layout.addWidget(text_label('Foundation tools: list a folder, read UTF-8 text/code, draft locally, preview/create new text files and verify them. Desktop/browser control, Excel/PDF extraction and code execution are not mission tools yet.','Muted'))
        controls=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);controls.button(QDialogButtonBox.StandardButton.Ok).setText('Create plan');controls.accepted.connect(self.validate);controls.rejected.connect(self.reject);layout.addWidget(controls)
    def choose(self):
        path=QFileDialog.getExistingDirectory(self,'Choose mission working folder')
        if path:self.root.setText(str(Path(path).resolve()))
    def validate(self):
        if not self.goal.toPlainText().strip():QMessageBox.information(self,'Goal required','Describe the mission goal.');return
        if not self.root.text():QMessageBox.information(self,'Folder required','Select a working folder.');return
        if self.mode.currentData()=='ai' and not self.model.currentText():QMessageBox.information(self,'Model required','Install/select a local chat model, or use the inventory recipe.');return
        self.accept()

class MissionsPage(QWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.repo=owner.missions;self.selected=None;self.snapshot=None;self.rows=[];self._refreshing=False;self._request=0;self._offset=0;self._last_pending=None
        outer=QVBoxLayout(self);outer.setContentsMargins(28,24,28,20);outer.setSpacing(12)
        header=QHBoxLayout();header.addWidget(text_label('Missions','Title'),1);header.addWidget(button('New mission',self.new,True));outer.addLayout(header)
        outer.addWidget(text_label('Ask. Plan. Execute. Verify. Deliver. Local tasks with reviewed file access and visible results.','Muted'))
        split=QSplitter();outer.addWidget(split,1)
        left=QWidget();ll=QVBoxLayout(left);ll.setContentsMargins(0,0,8,0);self.search=QLineEdit();self.search.setPlaceholderText('Search missions…');ll.addWidget(self.search)
        self.list=QListWidget();self.list.setUniformItemSizes(True);self.list.setTextElideMode(Qt.TextElideMode.ElideRight);self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);ll.addWidget(self.list,1)
        paging=QHBoxLayout();self.previous=button('Previous',self.load_previous);self.more=button('Next page',self.load_more);paging.addWidget(self.previous);paging.addWidget(self.more);ll.addLayout(paging);split.addWidget(left)
        right=QWidget();body=QVBoxLayout(right);body.setContentsMargins(8,0,4,0);body.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        self.title=text_label('Create your first mission','Subtitle');body.addWidget(self.title)
        self.summary=text_label('Start with a selected folder and a small, verifiable result.','Muted');body.addWidget(self.summary)
        permissions=QHBoxLayout();self.read=QCheckBox('Read files');self.read.setToolTip('Grant read access inside the displayed folder for this task.');self.create=QCheckBox('Create new files');self.create.setToolTip('Grant create-only access; every new file still requires its content preview to be approved.');permissions.addWidget(self.read);permissions.addWidget(self.create);permissions.addStretch();body.addLayout(permissions)
        self.scope=ElidedLabel('Select a mission to review its working folder.');self.scope.setObjectName('Muted');self.scope.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed);body.addWidget(self.scope)
        self.steps=QTreeWidget();self.steps.setHeaderLabels(['Step / result','Tool','State']);self.steps.setRootIsDecorated(False);self.steps.setMinimumHeight(140);self.steps.header().setStretchLastSection(False);self.steps.setColumnWidth(0,330);self.steps.setColumnWidth(1,120);body.addWidget(self.steps,2)
        self.steps.header().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
        for column in (1,2):self.steps.header().setSectionResizeMode(column,QHeaderView.ResizeMode.ResizeToContents)
        self.preview_title=text_label('Step result','Section');body.addWidget(self.preview_title)
        self.preview=QPlainTextEdit();self.preview.setReadOnly(True);self.preview.setMinimumHeight(140);self.preview.setPlaceholderText('Select a step to inspect its actual result or proposed file.')
        option=self.preview.document().defaultTextOption();option.setTextDirection(Qt.LayoutDirection.LayoutDirectionAuto);self.preview.document().setDefaultTextOption(option);body.addWidget(self.preview,2)
        action_bar=QWidget();action_layout=QVBoxLayout(action_bar);action_layout.setContentsMargins(8,8,0,0)
        actions=QHBoxLayout();self.run=button('Approve plan & run',self.approve_run,True);self.pause=button('Pause',lambda:self.control('pause'));self.cancel=button('Cancel',lambda:self.control('cancel'));self.approve_output=button('Approve output & continue',self.review_output);self.revoke=button('Revoke access',self.revoke_access)
        for widget in (self.run,self.approve_output):actions.addWidget(widget)
        actions.addStretch();action_layout.addLayout(actions);controls=QHBoxLayout()
        for widget in (self.pause,self.cancel,self.revoke):controls.addWidget(widget)
        controls.addStretch();action_layout.addLayout(controls)
        advanced=QHBoxLayout();self.details_button=button('Plan details…',self.edit_plan);advanced.addWidget(self.details_button);self.replan=button('Update goal…',self.replan_goal);advanced.addWidget(self.replan);self.export_button=button('Export…',self.export_evidence);advanced.addWidget(self.export_button);advanced.addStretch();action_layout.addLayout(advanced)
        self.notice=text_label('','Muted');action_layout.addWidget(self.notice)
        self.logs_group=QGroupBox('Activity');self.logs_group.setToolTip('Shows the latest 250 events. Export evidence includes the full history.');self.logs_group.setCheckable(True);self.logs_group.setChecked(False);logs_layout=QVBoxLayout(self.logs_group);self.logs=QPlainTextEdit();self.logs.setReadOnly(True);self.logs.setMaximumHeight(150);self.logs.hide();self.logs_group.toggled.connect(self.logs.setVisible);logs_layout.addWidget(self.logs);body.addWidget(self.logs_group)
        details=QScrollArea();details.setWidgetResizable(True);details.setFrameShape(QScrollArea.Shape.NoFrame);details.setWidget(right)
        pane=QWidget();pane_layout=QVBoxLayout(pane);pane_layout.setContentsMargins(0,0,0,0);pane_layout.addWidget(details,1);pane_layout.addWidget(action_bar);split.addWidget(pane);split.setSizes([240,820]);self.list.currentItemChanged.connect(self.choose);self.steps.currentItemChanged.connect(self.show_step)
        for control in (self.run,self.approve_output,self.pause,self.cancel,self.revoke,self.replan,self.details_button,self.export_button,self.read,self.create):control.setEnabled(False)
        self.debounce=QTimer(self);self.debounce.setSingleShot(True);self.debounce.setInterval(180);self.search.textChanged.connect(lambda:self.debounce.start());self.debounce.timeout.connect(self.search_changed)
        self.timer=QTimer(self);self.timer.setInterval(900);self.timer.timeout.connect(lambda:self.refresh() if self.isVisible() else None);self.timer.start();self.refresh()

    def search_changed(self):self._offset=0;self._request+=1;self.refresh()
    def load_more(self):self._offset+=60;self._request+=1;self.refresh()
    def load_previous(self):self._offset=max(0,self._offset-60);self._request+=1;self.refresh()
    def choose(self,item,previous=None):
        if item:
            self.selected=item.data(Qt.ItemDataRole.UserRole);self.snapshot=None;self.read.setChecked(False);self.create.setChecked(False);self.run.setEnabled(False);self.approve_output.setEnabled(False);self.steps.clear();self.preview.clear();self.title.setText('Loading mission…');self.scope.setText('Loading folder…');self._request+=1;self.refresh()
            for control in (self.pause,self.cancel,self.revoke,self.replan,self.details_button,self.export_button,self.read,self.create):control.setEnabled(False)
    def refresh(self):
        if self._refreshing or self.owner._close_pending:return
        self._refreshing=True;request=self._request;mid=self.selected;query=self.search.text();offset=self._offset
        def read():
            return self.repo.list(query,limit=60,offset=offset), (self.repo.get(mid),self.repo.steps(mid),self.repo.recent_events(mid)) if mid else None
        def loaded(value):
            self._refreshing=False
            if request!=self._request:self.refresh();return
            rows,snapshot=value;self.rows=rows;self.list.blockSignals(True);self.list.clear()
            for row in rows:
                item=QListWidgetItem(row['goal'].replace('\n',' ')[:100]+'  ·  '+row['state']);item.setToolTip(row['goal']);item.setData(Qt.ItemDataRole.UserRole,row['id']);self.list.addItem(item)
                if row['id']==mid:self.list.setCurrentItem(item)
            self.list.blockSignals(False);self.more.setVisible(len(rows)==60);self.previous.setEnabled(offset>0)
            if snapshot:self.render(snapshot)
            elif rows and mid is None:self.selected=rows[0]['id'];self.refresh()
        def failed(message):self._refreshing=False;self.notice.setText(message)
        self.owner.run_task(read,loaded,failed)

    def render(self,snapshot):
        self.snapshot=snapshot;mission,rows,events=snapshot;state=mission['state'];self.title.setText(state+' · '+mission['goal'][:120])
        questions=mission['plan'].get('questions',[]);self.summary.setText(mission['error'] or '\n'.join(questions) or ('Approved steps and declared file checks passed. Review content quality and requested behavior.' if state=='Completed' else mission['plan'].get('summary','Planning has not produced a validated plan.')))
        self.scope.setText('Task folder: '+mission['root']);self.scope.setToolTip(mission['root']+'\nTask grants expire after 8 hours and are revoked at completion/cancellation. Each UI run replaces them with the checked choices.')
        selected=self.steps.currentItem().data(0,Qt.ItemDataRole.UserRole) if self.steps.currentItem() else 0
        pending=next((row for row in rows if row['state'] in ('Awaiting Approval','Interrupted') and row['spec']['tool']=='create_text'),None)
        pending_key=(mission['id'],pending['position']) if pending else None
        if pending_key and pending_key!=self._last_pending:selected=pending['position']
        self._last_pending=pending_key
        self.steps.blockSignals(True);self.steps.clear()
        for row in rows:
            result=row['result'];label=row['spec']['title']
            if result.get('verification')=='Passed':label+=' · checks passed'
            item=QTreeWidgetItem([label,row['spec']['tool'],row['state']]);item.setData(0,Qt.ItemDataRole.UserRole,row['position']);self.steps.addTopLevelItem(item)
            if row['position']==selected:self.steps.setCurrentItem(item)
        self.steps.blockSignals(False)
        if rows and not self.steps.currentItem():self.steps.setCurrentItem(self.steps.topLevelItem(0))
        self.show_step();self.logs.setPlainText('\n'.join(f"{e['created_at']} · {e['kind']} · {e['message']}" for e in events))
        active=state in ('Running','Planning');closed=state in ('Completed','Cancelled')
        self.details_button.setEnabled(not active);self.export_button.setEnabled(True)
        self.replan.setEnabled(not active and not closed and not any(r['state']=='Done' or r['intent'] for r in rows))
        self.run.setEnabled(not active and not closed and bool(rows) and not questions and not pending);self.run.setText('Approve plan & run' if not mission['approved_hash'] else 'Resume / run')
        self.pause.setEnabled(active);self.cancel.setEnabled(not closed);self.revoke.setEnabled(not closed);self.read.setEnabled(not active and not closed);self.create.setEnabled(not active and not closed)

    def selected_step(self):
        item=self.steps.currentItem()
        return next((r for r in self.snapshot[1] if r['position']==item.data(0,Qt.ItemDataRole.UserRole)),None) if item and self.snapshot else None
    def show_step(self,*args):
        row=self.selected_step();can_review=bool(self.snapshot and self.snapshot[0]['id']==self.selected and self.snapshot[0]['state'] not in ('Running','Planning','Completed','Cancelled'))
        self.approve_output.setEnabled(bool(can_review and row and row['spec']['tool']=='create_text' and row['state'] in ('Awaiting Approval','Interrupted')))
        if not row:self.preview.clear();return
        info=row['spec']['args'].get('path',row['spec']['title'])
        self.preview_title.setText(('New file preview · ' if row['intent'] else 'Step result · ')+info)
        self.preview_title.setToolTip('Recorded SHA-256: '+row['intent']['sha256'] if row['intent'] else row['spec']['tool'])
        result=row['result'];text=(row['error']+'\n\n' if row['error'] else '')
        if result.get('verification')=='Passed':text+='Checks passed:\n'+'\n'.join('✓ '+check for check in result.get('checks',[]))+'\n\n'
        text+=result.get('text','') or 'No result yet. '+row['spec']['title']+'.'
        if text!=self.preview.toPlainText():
            bar=self.preview.verticalScrollBar();value=bar.value();self.preview.setPlainText(text);bar.setValue(value)
        self.approve_output.setText('Verify interrupted output' if row['state']=='Interrupted' else 'Approve output & continue')

    def new(self):
        if self.busy():return
        dialog=NewMissionDialog(self.owner)
        if not dialog.exec():return
        # Capture widgets only on the GUI thread; the worker receives plain values.
        values=(dialog.goal.toPlainText(),dialog.root.text(),dialog.project.currentData(),dialog.model.currentText(),dialog.mode.currentData())
        def create_record():
            mid=self.repo.create(*values[:4])
            if values[4]=='inventory':self.repo.save_plan(mid,inventory_plan())
            return mid
        def created(mid):
            self.selected=mid;self.read.setChecked(False);self.create.setChecked(False);self._request+=1
            if values[4]=='ai':self.start_worker('plan')
            self.refresh()
        self.owner.run_task(create_record,created)

    def busy(self):
        worker=getattr(self.owner,'mission_worker',None)
        if (worker and worker.isRunning()) or self.owner.worker_running():self.notice.setText('Wait for the active chat or mission, or pause it first.');return True
        return False
    def grant(self):
        permissions=MissionPermissions(self.repo)
        capabilities=[]
        if self.read.isChecked():capabilities.append('read')
        if self.create.isChecked():capabilities.append('create')
        permissions.replace(self.selected,capabilities,confirmed=True)
        self.repo.approve(self.selected)
    def approve_run(self):
        if self.selected is None or not self.snapshot or self.snapshot[0]['id']!=self.selected or self.busy():return
        try:self.grant();self.start_worker('run')
        except Exception as exc:self.notice.setText(str(exc))
    def start_worker(self,action,position=None):
        engine=MissionEngine(self.repo,self.selected);worker=MissionWorker(engine,action,position);self.owner.mission_worker=worker;self.owner.retain_worker(worker)
        worker.failed.connect(self.notice.setText);worker.finished.connect(self.refresh);worker.start();self.owner.update_composer()
    def control(self,action):
        if self.selected is None:return
        worker=getattr(self.owner,'mission_worker',None)
        if worker and worker.isRunning() and worker.engine.mid==self.selected:worker.stop(action)
        else:self.repo.request(self.selected,action)
        self.refresh()
    def revoke_access(self):
        if self.selected is None:return
        MissionPermissions(self.repo).revoke(self.selected)
        worker=getattr(self.owner,'mission_worker',None)
        if worker and worker.isRunning() and worker.engine.mid==self.selected:worker.stop()
        self.read.setChecked(False);self.create.setChecked(False);self.refresh()
    def review_output(self):
        row=self.selected_step()
        if not row or self.busy():return
        try:
            self.grant()
            if row['state']=='Interrupted':self.start_worker('reconcile',row['position'])
            else:
                MissionEngine(self.repo,self.selected).approve_output(row['position'],confirmed=True);self.start_worker('run')
        except Exception as exc:self.notice.setText(str(exc))
    def edit_plan(self):
        if self.selected is None or self.busy():return
        mission=self.repo.get(self.selected);dialog=QDialog(self);dialog.setWindowTitle('Review mission plan');dialog.resize(800,640);layout=QVBoxLayout(dialog)
        layout.addWidget(text_label('Only the five supported tools are accepted. Editing invalidates approval and task grants. Executed plans cannot be rewritten.','Muted'))
        editor=QPlainTextEdit(json.dumps(mission['plan'],ensure_ascii=False,indent=2));layout.addWidget(editor)
        editable=mission['state'] not in ('Completed','Cancelled') and not any(row['state']=='Done' or row['intent'] for row in self.repo.steps(self.selected))
        if not editable:
            editor.setReadOnly(True);close=QDialogButtonBox(QDialogButtonBox.StandardButton.Close);close.rejected.connect(dialog.reject);layout.addWidget(close);dialog.exec();return
        controls=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel);controls.rejected.connect(dialog.reject)
        def save():
            try:self.repo.save_plan(self.selected,validate_plan(editor.toPlainText()));dialog.accept();self.read.setChecked(False);self.create.setChecked(False);self.refresh()
            except Exception as exc:QMessageBox.information(dialog,'Plan not saved',str(exc))
        controls.accepted.connect(save);layout.addWidget(controls);dialog.exec()

    def replan_goal(self):
        if self.selected is None or self.busy():return
        mission=self.repo.get(self.selected);model=self.owner.model_box.currentText()
        if not model:self.notice.setText('Choose an installed local model in Chat before replanning.');return
        goal,ok=QInputDialog.getMultiLineText(self,'Update mission goal','Answer the open questions or clarify the desired result:',mission['goal'])
        if ok:
            try:
                self.repo.revise_goal(self.selected,goal,model);self.read.setChecked(False);self.create.setChecked(False);self.start_worker('plan');self.refresh()
            except Exception as exc:self.notice.setText(str(exc))

    def export_evidence(self):
        if self.selected is None or not self.snapshot or self.snapshot[0]['id']!=self.selected:return
        path,_=QFileDialog.getSaveFileName(self,'Export evidence · includes stored file excerpts','mission-evidence.json','JSON (*.json)')
        if not path:return
        mid=self.selected
        def export():
            data=self.repo.evidence(mid)
            with open(path,'x',encoding='utf-8') as stream:json.dump(data,stream,ensure_ascii=False,indent=2)
        self.owner.run_task(export,lambda _:self.notice.setText('Evidence exported. Review private excerpts before sharing.'))
