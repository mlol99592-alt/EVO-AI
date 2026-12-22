"""Explicit memory management. All indexing/search/import work runs in workers."""
from __future__ import annotations
from PySide6.QtCore import Qt,QTimer,Signal
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLineEdit,QTableWidget,QTableWidgetItem,QHeaderView,QInputDialog,QMessageBox,QFileDialog,QComboBox
from backend.memory import MemoryService
from ui.components import text_label,button

class MemoryPage(QWidget):
    settings_requested=Signal()
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.store=owner.store;self.lang=owner.lang;self.rows=[];self.request=0
        layout=QVBoxLayout(self);layout.setContentsMargins(28,24,28,24);heading=QHBoxLayout();heading.addWidget(text_label('Memory Center','Title'),1);heading.addWidget(button('Memory settings',self.settings_requested.emit));layout.addLayout(heading)
        layout.addWidget(text_label('Personal memory is separate from conversation history. Manage every saved fact here; chats never show automatic approval popups.','Muted'))
        self.scope=QComboBox();self.scope.addItem('Personal and project memories',None);layout.addWidget(self.scope);self.scope.currentIndexChanged.connect(self.refresh)
        self.search=QLineEdit();self.search.setPlaceholderText('Search saved memories…');layout.addWidget(self.search)
        self.debounce=QTimer(self);self.debounce.setSingleShot(True);self.debounce.setInterval(250);self.search.textChanged.connect(lambda:self.debounce.start());self.debounce.timeout.connect(self.refresh)
        self.table=QTableWidget(0,4);self.table.setHorizontalHeaderLabels(['Memory','Category','Scope','Source']);self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch);self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows);self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers);layout.addWidget(self.table,1)
        controls=QHBoxLayout()
        for en,ar,callback in [('Add','إضافة',self.add),('Edit','تعديل',self.edit),('Delete','حذف',self.delete),('Clear all','مسح الكل',self.clear),('Export','تصدير',self.export),('Import','استيراد',self.import_),('Index memories','فهرسة الذاكرة',self.index)]:controls.addWidget(button(en,callback))
        layout.addLayout(controls);self.status=text_label('','Muted');layout.addWidget(self.status)
    def tr(self,en,ar):
        from ui.i18n import text
        return text(en,ar,self.lang)
    def refresh(self,*args):
        from backend.workspace import Workspace
        scope=self.scope.currentData();self.scope.blockSignals(True);self.scope.clear();self.scope.addItem('Personal and project memories',None)
        for character in Workspace(self.store).characters():self.scope.addItem('Character: '+character['name'],'roleplay:'+str(character['id']))
        self.scope.setCurrentIndex(max(0,self.scope.findData(scope)));self.scope.blockSignals(False)
        self.request+=1;request=self.request;query=self.search.text();scope=self.scope.currentData()
        def load():
            service=MemoryService(self.store);items=service.search(query,project=scope,top_k=500) if query else service.list(scope)
            # Roleplay memories are isolated from the ordinary center by default.
            return [item for item in items if scope is not None or not item.get('project','').startswith('roleplay:')][:500]
        self.owner.run_task(load,lambda items:self.loaded(items) if request==self.request else None)
    def loaded(self,items):
        self.rows=items;self.table.setRowCount(len(items))
        for row,item in enumerate(items):
            for col,value in enumerate((item['text'],item['category'],item.get('project') or 'Personal',item.get('source_type','manual'))):self.table.setItem(row,col,QTableWidgetItem(str(value)))
        self.status.setText(f'{len(items)} '+'saved memories')
    def selected(self):
        row=self.table.currentRow();return self.rows[row] if 0<=row<len(self.rows) else None
    def add(self):
        text,ok=QInputDialog.getMultiLineText(self,'EVO AI','Save a lasting fact or preference. Never enter secrets.')
        scope=self.scope.currentData() or ''
        if ok and text.strip():self.owner.run_task(lambda:MemoryService(self.store).add(text,project=scope,approved=True),lambda _:self.refresh())
    def edit(self):
        item=self.selected()
        if not item:return
        text,ok=QInputDialog.getMultiLineText(self,'EVO AI','Edit memory',item['text'])
        if ok:self.owner.run_task(lambda:MemoryService(self.store).edit(item['id'],text),lambda _:self.refresh())
    def delete(self):
        item=self.selected()
        if item and QMessageBox.question(self,'EVO AI','Delete this memory?')==QMessageBox.StandardButton.Yes:self.owner.run_task(lambda:MemoryService(self.store).delete(item['id']),lambda _:self.refresh())
    def clear(self):
        scope=self.scope.currentData()
        if QMessageBox.warning(self,'EVO AI','Delete every memory in the selected scope? This cannot be undone.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Yes:return
        def remove():
            with self.store.connect() as db:
                if scope is None:db.execute("DELETE FROM memories WHERE project NOT LIKE 'roleplay:%'")
                else:db.execute("DELETE FROM memories WHERE project=?",(scope,))
        self.owner.run_task(remove,lambda _:self.refresh())
    def export(self):
        path,_=QFileDialog.getSaveFileName(self,'Export memories','','JSON (*.json)')
        if path:
            scope=self.scope.currentData()
            def write():
                import json
                from pathlib import Path
                rows=[{k:v for k,v in item.items() if k not in ('embedding','embedding_model')} for item in MemoryService(self.store).list(scope) if scope is not None or not item.get('project','').startswith('roleplay:')]
                Path(path).write_text(json.dumps({'format':'evo-ai-memory-v1','memories':rows},ensure_ascii=False,indent=2),encoding='utf-8')
            self.owner.run_task(write,lambda _:self.status.setText('Exported locally.'))
    def import_(self):
        path,_=QFileDialog.getOpenFileName(self,'Import memories','','JSON (*.json)')
        scope=self.scope.currentData() or ''
        if path and QMessageBox.question(self,'EVO AI','Import memories into the selected scope?')==QMessageBox.StandardButton.Yes:self.owner.run_task(lambda:MemoryService(self.store).import_json(path,project=scope,approved=True),lambda _:self.refresh())
    def index(self):
        model=self.store.get_setting('embedding_model','');scope=self.scope.currentData()
        def work():
            from backend.ollama import OllamaBackend
            api=OllamaBackend();service=MemoryService(self.store,lambda text:api.embed(model,[text])[0],model)
            scopes=[scope] if scope is not None else {item['project'] for item in service.list() if not item['project'].startswith('roleplay:')}
            return sum(service.reembed_all(project) for project in scopes)
        self.owner.run_task(work,lambda _:self.refresh())
