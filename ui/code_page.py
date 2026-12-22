"""Native multi-tab code editor with explicit reviewed AI changes, never execution."""
from __future__ import annotations
import os,re
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QComboBox,QSplitter,QTreeWidget,QTreeWidgetItem,QTabWidget,QLineEdit,QDialog,QDialogButtonBox,QMessageBox,QInputDialog
from backend.workspace import Workspace
from backend.file_edits import FileRevision,TEXT_SUFFIXES,safe_file
from backend.secure_data import is_linklike
from ui.components import text_label,button,CodeEditor,SafeMarkdown

class CodePage(QWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.tabs_state={};self.roots=[];self.assistant_worker=None
        outer=QVBoxLayout(self);outer.setContentsMargins(28,24,28,24);outer.addWidget(text_label('Code workspace','Title'))
        outer.addWidget(text_label('Local AI assistance with reviewed diffs. Reading a project never authorizes changing its files. Generated code is never executed.','Muted'))
        top=QHBoxLayout();self.project=QComboBox();top.addWidget(self.project,1);top.addWidget(button('Refresh files',self.refresh_files));top.addWidget(button('Save file…',self.save));outer.addLayout(top)
        split=QSplitter();self.tree=QTreeWidget();self.tree.setHeaderLabel('Project files');self.tree.setMinimumWidth(190);split.addWidget(self.tree)
        self.tabs=QTabWidget();self.tabs.setTabsClosable(True);self.tabs.tabCloseRequested.connect(self.close_tab);split.addWidget(self.tabs);split.setStretchFactor(1,1);outer.addWidget(split,2)
        tools=QHBoxLayout();self.mode=QComboBox()
        for en,ar,value in [('Explain','شرح','explain'),('Refactor','تحسين','refactor'),('Debug','تصحيح','debug'),('Generate replacement','توليد بديل','generate')]:self.mode.addItem(en,value)
        tools.addWidget(self.mode);self.prompt=QLineEdit();self.prompt.setPlaceholderText('Describe the change or question…');tools.addWidget(self.prompt,1);self.ask_btn=button('Ask local AI',self.ask,True);tools.addWidget(self.ask_btn);tools.addWidget(button('Stop',self.stop));outer.addLayout(tools)
        self.result=CodeEditor();self.result.setPlaceholderText('AI explanations or suggested replacement appear here. Review before applying.');self.result.setMaximumHeight(240);outer.addWidget(self.result,1)
        controls=QHBoxLayout();self.apply_btn=button('Review diff & apply…',self.apply);self.apply_btn.setEnabled(False);controls.addWidget(self.apply_btn);controls.addWidget(button('Reject suggestion',self.reject));controls.addStretch();outer.addLayout(controls)
        self.tree.itemDoubleClicked.connect(self.open_item);self.project.currentIndexChanged.connect(self.refresh_files)
    def refresh(self):
        current=self.project.currentData();self.project.blockSignals(True);self.project.clear();self.project.addItem('Choose a project with a folder','')
        for project in Workspace(self.owner.store).projects():
            if project['root_path']:self.project.addItem(project['name'],project['root_path'])
        self.project.setCurrentIndex(max(0,self.project.findData(current)));self.project.blockSignals(False);self.refresh_files()
    def refresh_files(self):
        root=self.project.currentData();self.tree.clear()
        if not root:return
        def scan():
            rows=[]
            for folder,dirs,files in os.walk(root,followlinks=False):
                dirs[:]=[d for d in sorted(dirs) if d not in ('.git','.venv','venv','node_modules','dist','__pycache__','.evo-backups') and not is_linklike(Path(folder)/d)]
                for name in sorted(files):
                    path=Path(folder)/name
                    if path.suffix.lower() in TEXT_SUFFIXES and not is_linklike(path):rows.append(str(path.relative_to(root)))
                    if len(rows)>=1500:return rows
            return rows
        self.owner.run_task(scan,lambda rows:self._files(root,rows))
    def _files(self,root,rows):
        if root!=self.project.currentData():return
        self.tree.clear()
        for relative in rows:
            item=QTreeWidgetItem([relative]);item.setData(0,Qt.ItemDataRole.UserRole,(root,relative));self.tree.addTopLevelItem(item)
    def open_item(self,item,column=0):
        value=item.data(0,Qt.ItemDataRole.UserRole)
        if not value:return
        root,relative=value
        self.owner.run_task(lambda:FileRevision(root,relative),self.open_revision)
    def open_revision(self,revision):
        for editor,state in self.tabs_state.items():
            if state.path==revision.path:self.tabs.setCurrentWidget(editor);return
        editor=CodeEditor();editor.setPlainText(revision.text);editor.document().setModified(False);self.tabs_state[editor]=revision;self.tabs.addTab(editor,revision.path.name);self.tabs.setCurrentWidget(editor)
    def editor(self):return self.tabs.currentWidget()
    def save(self):
        editor=self.editor()
        if not editor:return
        self.review_apply(self.tabs_state[editor],editor.toPlainText(),editor)
    def review_apply(self,revision,text,editor):
        diff=revision.diff(text)
        if not diff:return
        dialog=QDialog(self);dialog.setWindowTitle('Review file changes');dialog.resize(850,650);layout=QVBoxLayout(dialog);layout.addWidget(text_label(str(revision.path),'Muted'));view=CodeEditor();view.setReadOnly(True);view.setPlainText(diff);layout.addWidget(view)
        layout.addWidget(text_label('Apply changes this file only and writes a backup inside .evo-backups. If the file changed on disk, the edit is refused.','Muted'))
        controls=QDialogButtonBox(QDialogButtonBox.StandardButton.Apply|QDialogButtonBox.StandardButton.Cancel);controls.button(QDialogButtonBox.StandardButton.Apply).clicked.connect(dialog.accept);controls.rejected.connect(dialog.reject);layout.addWidget(controls)
        if dialog.exec():
            try:revision.apply(text,confirmed=True);editor.setPlainText(text);editor.document().setModified(False);self.apply_btn.setEnabled(False)
            except Exception as exc:self.owner.error(str(exc))
    def close_tab(self,index):
        editor=self.tabs.widget(index)
        if editor.document().isModified() and QMessageBox.question(self,'EVO AI','Discard unsaved editor changes?')!=QMessageBox.StandardButton.Yes:return
        self.tabs_state.pop(editor,None);self.tabs.removeTab(index);editor.deleteLater()
    def ask(self):
        editor=self.editor()
        if not editor:self.owner.error('Open a project file first.');return
        if self.assistant_worker and self.assistant_worker.isRunning():return
        model=self.owner.model_box.currentText()
        if not model:self.owner.error('Select an installed chat/coding model.');return
        import copy
        mode=self.mode.currentData();question=self.prompt.text();revision=self.tabs_state[editor];self.target_editor=editor;self.target_revision=copy.copy(revision);self.target_text=editor.toPlainText()
        instructions='Explain the file and answer the question.' if mode=='explain' else 'Return ONLY the complete replacement file in one fenced code block. Do not execute commands. Preserve unrelated behavior.'
        from ui.workers import ChatWorker
        worker=ChatWorker(self.owner.store,None,model,[{'role':'system','content':instructions},{'role':'user','content':f'Mode: {mode}\nQuestion: {question}\nFile: {revision.path.name}\n```\n{editor.toPlainText()[:50000]}\n```'}],persist=False,use_memory=False,use_documents=False,generation_options={'num_predict':4096,'num_ctx':8192})
        self.assistant_worker=worker;self.owner.retain_worker(worker);self.result.clear();self.result.setReadOnly(True);self.ask_btn.setEnabled(False);self.apply_btn.setEnabled(False)
        worker.chunk.connect(lambda chunk:self.result.insertPlainText(chunk));worker.failed.connect(self.failed);worker.done.connect(lambda _:self.done(mode));worker.start()
    def done(self,mode):self.result.setReadOnly(False);self.ask_btn.setEnabled(True);self.apply_btn.setEnabled(mode!='explain' and bool(self.result.toPlainText().strip()))
    def failed(self,message):self.result.setReadOnly(False);self.ask_btn.setEnabled(True);self.owner.error(message)
    def stop(self):
        if self.assistant_worker and self.assistant_worker.isRunning():self.assistant_worker.stop()
    def reject(self):self.result.clear();self.apply_btn.setEnabled(False)
    def apply(self):
        editor=getattr(self,'target_editor',None)
        if editor not in self.tabs_state:self.owner.error('The target file tab is no longer open.');return
        if editor.toPlainText()!=self.target_text:self.owner.error('The editor changed while AI was working. Request a new suggestion before applying.');return
        text=self.result.toPlainText();matches=re.findall(r'```[^\n]*\n([\s\S]*?)```',text)
        if len(matches)!=1:self.owner.error('The model must provide exactly one complete code block. Review the response; nothing was written.');return
        self.review_apply(self.target_revision,matches[0],editor)
