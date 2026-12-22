"""Projects, Markdown notes, tasks and genuine local RAG document tools."""
from __future__ import annotations
from pathlib import Path
from PySide6.QtCore import Qt,QTimer
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QLineEdit,QPlainTextEdit,QComboBox,QListWidget,QListWidgetItem,QSplitter,QDialog,QDialogButtonBox,QFileDialog,QMessageBox,QTableWidget,QTableWidgetItem,QHeaderView
from backend.workspace import Workspace
from backend.rag import LocalRAG
from ui.components import text_label,button,CodeEditor,SafeMarkdown

class ProjectDialog(QDialog):
    def __init__(self,lang,data=None,parent=None):
        super().__init__(parent);self.setWindowTitle('Project');self.resize(530,390);layout=QVBoxLayout(self);form=QFormLayout();layout.addLayout(form)
        self.name=QLineEdit((data or {}).get('name',''));self.description=QPlainTextEdit((data or {}).get('description',''));self.root=QLineEdit((data or {}).get('root_path',''))
        if data:self.name.setReadOnly(True)
        form.addRow('Name',self.name);form.addRow('Description',self.description)
        row=QHBoxLayout();row.addWidget(self.root)
        def choose():
            path=QFileDialog.getExistingDirectory(self,'Choose project folder')
            if path:self.root.setText(path)
        row.addWidget(button('…',choose));form.addRow('Folder (optional)',row)
        layout.addWidget(text_label('Selecting a folder permits reading its files. AI changes still require an explicit reviewed Apply action.','Muted'))
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)
    def values(self):return self.name.text(),self.description.toPlainText(),self.root.text()

class ProjectsPage(QWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.workspace=Workspace(owner.store);self.rows=[]
        layout=QVBoxLayout(self);layout.setContentsMargins(28,24,28,24);layout.addWidget(text_label('Projects','Title'));layout.addWidget(text_label('Keep documents, notes, tasks and AI context together. Archiving only hides the project; files and records stay intact.','Muted'))
        row=QHBoxLayout();row.addWidget(button('New project',self.create,True));row.addWidget(button('Edit',self.edit));row.addWidget(button('Use project context',self.use));row.addWidget(button('Archive',self.archive));row.addStretch();layout.addLayout(row)
        self.list=QListWidget();layout.addWidget(self.list,1);self.details=SafeMarkdown();self.details.setMinimumHeight(100);layout.addWidget(self.details);self.list.currentRowChanged.connect(self.selected)
    def refresh(self):
        self.rows=self.workspace.projects();self.list.clear()
        for row in self.rows:self.list.addItem(row['name']+'\n'+(row['description'][:120] or 'No description'))
    def selected(self,index):
        if 0<=index<len(self.rows):self.details.setPlainText(self.rows[index]['description']+'\n'+self.rows[index]['root_path'])
    def current(self):
        index=self.list.currentRow();return self.rows[index] if 0<=index<len(self.rows) else None
    def create(self):self._edit(None)
    def edit(self):
        if self.current():self._edit(self.current())
    def _edit(self,row):
        dialog=ProjectDialog(self.owner.lang,row,self)
        if dialog.exec():
            try:self.workspace.save_project(*dialog.values());self.refresh();self.owner.refresh_projects()
            except Exception as exc:self.owner.error(str(exc))
    def use(self):
        if self.current():self.owner.set_project(self.current()['name']);self.owner.navigate('chat')
    def archive(self):
        if self.current():self.workspace.archive_project(self.current()['name']);self.refresh();self.owner.refresh_projects()

class RecordsPage(QWidget):
    def __init__(self,owner,kind='notes'):
        super().__init__();self.owner=owner;self.kind=kind;self.workspace=Workspace(owner.store);self.record_id=None;self.rows=[];self.dirty=False
        outer=QVBoxLayout(self);outer.setContentsMargins(28,24,28,24);outer.addWidget(text_label('Notes & Markdown' if kind=='notes' else 'Tasks','Title'))
        row=QHBoxLayout();self.search=QLineEdit();self.search.setPlaceholderText('Search…');row.addWidget(self.search,1);row.addWidget(button('New',self.new,True));row.addWidget(button('Save',self.save));row.addWidget(button('Delete',self.delete));outer.addLayout(row)
        split=QSplitter();self.list=QListWidget();self.list.setMinimumWidth(220);split.addWidget(self.list);right=QWidget();form=QVBoxLayout(right);self.title=QLineEdit();self.title.setPlaceholderText('Title');form.addWidget(self.title)
        self.project=QComboBox();form.addWidget(self.project);self.status=QComboBox()
        for value,en,ar in [('todo','To do','للعمل'),('doing','In progress','جارٍ العمل'),('done','Done','مكتملة')]:self.status.addItem(en,value)
        self.due=QLineEdit();self.due.setPlaceholderText('Due date or reminder note (local only)')
        if kind=='tasks':form.addWidget(self.status);form.addWidget(self.due)
        self.editor=CodeEditor();self.editor.setPlaceholderText('Write a note in Markdown…');form.addWidget(self.editor,1)
        self.preview=SafeMarkdown();self.preview.setMinimumHeight(150)
        if kind=='notes':form.addWidget(self.preview)
        split.addWidget(right);split.setStretchFactor(1,1);outer.addWidget(split,1)
        self.list.currentRowChanged.connect(self.select);self.search.textChanged.connect(self.refresh)
        self.preview_timer=QTimer(self);self.preview_timer.setSingleShot(True);self.preview_timer.setInterval(300);self.preview_timer.timeout.connect(lambda:self.preview.setMarkdown(self.editor.toPlainText()))
        self.editor.textChanged.connect(lambda:self.preview_timer.start());self.editor.textChanged.connect(self.mark_dirty);self.title.textChanged.connect(self.mark_dirty);self.due.textChanged.connect(self.mark_dirty);self.status.currentIndexChanged.connect(self.mark_dirty);self.project.currentIndexChanged.connect(self.mark_dirty)
        self.notice=text_label('Saved locally. No external file is changed.','Muted');outer.addWidget(self.notice)
        self._saved_state=self.snapshot()
    def snapshot(self):
        return (self.title.text(),self.editor.toPlainText(),self.project.currentData() or '',self.status.currentData() if self.kind=='tasks' else '',self.due.text() if self.kind=='tasks' else '')
    def mark_dirty(self,*args):self.dirty=self.snapshot()!=self._saved_state
    def refresh(self,*args):
        self.rows=self.workspace.records(self.kind,query=self.search.text());self.list.blockSignals(True);self.list.clear()
        for row in self.rows:self.list.addItem(('✓ ' if row.get('status')=='done' else '')+row['title']+('  ·  '+row['project'] if row['project'] else ''))
        self.list.blockSignals(False);current=self.project.currentData();self.project.blockSignals(True);self.project.clear();self.project.addItem('Personal','')
        for project in self.workspace.projects():self.project.addItem(project['name'],project['name'])
        self.project.setCurrentIndex(max(0,self.project.findData(current)));self.project.blockSignals(False)
    def maybe_save(self):
        if not self.dirty:return True
        answer=QMessageBox.question(self,'EVO AI','Save changes before switching?',QMessageBox.StandardButton.Save|QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Save)
        if answer==QMessageBox.StandardButton.Cancel:return False
        if answer==QMessageBox.StandardButton.Save:return self.save()
        self.dirty=False;return True
    def new(self):
        if not self.maybe_save():return
        self.record_id=None;self.title.clear();self.editor.clear();self.status.setCurrentIndex(0);self.due.clear();self._saved_state=self.snapshot();self.dirty=False
    def select(self,index):
        if not 0<=index<len(self.rows) or not self.maybe_save():return
        row=self.rows[index];self.record_id=row['id'];self.title.setText(row['title']);self.editor.setPlainText(row['body']);self.project.setCurrentIndex(max(0,self.project.findData(row['project'])));self.status.setCurrentIndex(max(0,self.status.findData(row.get('status','todo'))));self.due.setText(row.get('due',''));self._saved_state=self.snapshot();self.dirty=False
    def save(self):
        try:
            self.record_id=self.workspace.save_record(self.kind,self.title.text(),self.editor.toPlainText(),self.project.currentData() or '',self.record_id,self.status.currentData(),self.due.text());self._saved_state=self.snapshot();self.dirty=False;self.refresh();self.notice.setText('Saved on this device.');return True
        except Exception as exc:self.owner.error(str(exc));return False
    def delete(self):
        if self.record_id and QMessageBox.question(self,'EVO AI','Delete this record?')==QMessageBox.StandardButton.Yes:
            self.workspace.delete_record(self.kind,self.record_id,confirmed=True);self.dirty=False;self.new();self.refresh()

class DocumentsPage(QWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.store=owner.store;self.rows=[];self.busy=False;self.request=0
        layout=QVBoxLayout(self);layout.setContentsMargins(28,24,28,24);layout.addWidget(text_label('Documents & local knowledge','Title'))
        layout.addWidget(text_label('Index text, Markdown, code and text-based PDFs locally. Originals are never modified or deleted. Scanned PDFs need OCR, which is not available.','Muted'))
        row=QHBoxLayout();self.project=QComboBox();row.addWidget(self.project,1);self.import_btn=button('Import & index',self.import_,True);row.addWidget(self.import_btn);self.reindex_btn=button('Re-index',self.reindex);row.addWidget(self.reindex_btn);row.addWidget(button('Preview',self.preview));row.addWidget(button('Remove from index',self.remove));layout.addLayout(row)
        self.table=QTableWidget(0,3);self.table.setHorizontalHeaderLabels(['Document','Project','Original path']);self.table.horizontalHeader().setSectionResizeMode(2,QHeaderView.ResizeMode.Stretch);self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows);self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers);layout.addWidget(self.table,1)
        query=QHBoxLayout();self.query=QLineEdit();self.query.setPlaceholderText('Ask your indexed documents…');query.addWidget(self.query,1);query.addWidget(button('Search',self.search));layout.addLayout(query)
        self.results=SafeMarkdown();self.results.setMinimumHeight(180);layout.addWidget(self.results);self.status=text_label('','Muted');layout.addWidget(self.status);self.query.returnPressed.connect(self.search)
    def refresh(self):
        self.rows=LocalRAG(self.store,lambda texts:[]).documents();self.table.setRowCount(len(self.rows))
        for i,row in enumerate(self.rows):
            for j,value in enumerate((row['source_name'],row['project'],row['source_path'])):self.table.setItem(i,j,QTableWidgetItem(value))
        selected=self.project.currentData();self.project.clear();self.project.addItem('General','')
        for row in Workspace(self.store).projects():self.project.addItem(row['name'],row['name'])
        self.project.setCurrentIndex(max(0,self.project.findData(selected)))
    def current(self):
        index=self.table.currentRow();return self.rows[index] if 0<=index<len(self.rows) else None
    def _rag(self):
        from backend.ollama import OllamaBackend
        api=OllamaBackend(timeout=300);model=self.store.get_setting('embedding_model','bge-m3')
        if self.store.get_setting('rag_embedding_model','') not in ('',model):raise ValueError('Embedding model changed. Re-index all documents before searching or importing.')
        return LocalRAG(self.store,lambda texts:api.embed(model,texts),model)
    def start(self,function,callback):
        if self.busy:return
        self.busy=True;self.import_btn.setEnabled(False);self.reindex_btn.setEnabled(False);self.status.setText('Working locally…')
        def finish(value):self.busy=False;self.import_btn.setEnabled(True);self.reindex_btn.setEnabled(True);self.status.setText('Completed locally.');callback(value)
        def fail(message):self.busy=False;self.import_btn.setEnabled(True);self.reindex_btn.setEnabled(True);self.status.setText(message);self.owner.error(message)
        self.owner.run_task(function,finish,fail)
    def import_(self):
        files,_=QFileDialog.getOpenFileNames(self,'Import documents','','Documents (*.pdf *.txt *.md *.py *.js *.ts *.json *.luau *.lua);;All files (*)')
        if not files:return
        project=self.project.currentData() or '';model=self.store.get_setting('embedding_model','bge-m3')
        def work():
            rag=self._rag();results=[rag.ingest_file(path,project) for path in files];self.store.set_setting('rag_embedding_model',model);return results
        self.start(work,lambda _:self.refresh())
    def reindex(self):
        from backend.ollama import OllamaBackend
        model=self.store.get_setting('embedding_model','bge-m3')
        def work():
            api=OllamaBackend(timeout=300);rag=LocalRAG(self.store,lambda texts:api.embed(model,texts),model);result=rag.reindex_all()
            if any('error' in item for item in result['results']):raise ValueError('Some documents could not be re-indexed. Previous embedding identity was retained; review original files and retry.')
            self.store.set_setting('rag_embedding_model',model);return result
        self.start(work,lambda _:self.refresh())
    def search(self):
        query=self.query.text().strip();project=self.project.currentData()
        if query:self.start(lambda:self._rag().search(query,project=project,top_k=6),lambda rows:self.results.setPlainText('\n\n'.join(f"[{r['source_name']}, p.{r.get('page') or '—'}]\n{r['text']}" for r in rows) or 'No matching passages.'))
    def preview(self):
        if self.current():
            path=self.current()['source_path'];self.start(lambda:LocalRAG._read(Path(path)),lambda pages:self.results.setPlainText('\n\n'.join(f'Page {page or 1}\n{text}' for page,text in pages)[:100000]))
    def remove(self):
        if self.busy:return
        row=self.current()
        if row and QMessageBox.question(self,'EVO AI','Remove this document from the index? Its original file will remain.')==QMessageBox.StandardButton.Yes:LocalRAG(self.store,lambda texts:[]).remove_document(row['id']);self.refresh()
