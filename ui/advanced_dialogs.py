"""Phase-2 local dialogs: model manager, approved memory, document RAG, settings."""
from __future__ import annotations
import json
from pathlib import Path
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (QDialog,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QTableWidget,QTableWidgetItem,QHeaderView,QMessageBox,QFileDialog,QLineEdit,QComboBox,QCheckBox,QDialogButtonBox,QDoubleSpinBox,QSpinBox,QListWidget,QListWidgetItem,QInputDialog)
from backend.memory import MemoryService
from backend.ollama import OllamaBackend, is_embedding_model
from backend.rag import LocalRAG
from backend.hardware import fit_model

class _ModelRefresh(QThread):
    result=Signal(list);failed=Signal(str)
    def run(self):
        try:self.result.emit(OllamaBackend(timeout=5).list_model_details())
        except Exception as exc:self.failed.emit(str(exc))
class _ModelDelete(QThread):
    result=Signal(str);failed=Signal(str)
    def __init__(self,name):super().__init__();self.name=name
    def run(self):
        try:OllamaBackend(timeout=60).delete_model(self.name,confirmed_by_user=True);self.result.emit(self.name)
        except Exception as exc:self.failed.emit(str(exc))
class _DocumentTask(QThread):
    progress=Signal(str);done=Signal(list);failed=Signal(str)
    def __init__(self,store,files,project,embed_model,reindex=False):super().__init__();self.store=store;self.files=files;self.project=project;self.embed_model=embed_model;self.reindex=reindex
    def run(self):
        try:
            api=OllamaBackend(timeout=300);rag=LocalRAG(self.store,lambda texts:api.embed(self.embed_model,texts));results=[]
            targets=self.files
            if self.reindex:
                targets=[(d['source_path'],d['project']) for d in rag.documents()]
            for index,item in enumerate(targets,1):
                path,project=(item if self.reindex else (item,self.project))
                self.progress.emit(f'{index}/{len(targets)} · {Path(path).name}')
                try:
                    result=rag.ingest_file(path,project,force=self.reindex);results.append({'path':str(path),'project':project,**result})
                except Exception as exc:results.append({'path':str(path),'project':project,'error':str(exc)[:250]})
            self.done.emit(results)
        except Exception as exc:self.failed.emit(str(exc))

class ModelManagerDialog(QDialog):
    changed=Signal()
    def __init__(self,lang='ar',parent=None,catalog=None,hardware=None):
        super().__init__(parent);lang='en';self.lang='en';self.catalog=catalog or [];self.hardware=hardware or {};self.refresh_thread=None;self.delete_thread=None;self.setWindowTitle('Model manager');self.resize(850,440)
        layout=QVBoxLayout(self);self.info=QLabel('Shows models installed in local Ollama. Delete removes model files from disk.');layout.addWidget(self.info)
        self.table=QTableWidget(0,6);self.table.setHorizontalHeaderLabels(['Model','Disk','Family','Parameters','Quantization','Hardware fit']);self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch);self.table.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.ResizeToContents);self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows);self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers);layout.addWidget(self.table)
        row=QHBoxLayout();self.status=QLabel('');row.addWidget(self.status,1);self.refresh_btn=QPushButton('Refresh');self.delete_btn=QPushButton('Delete selected model');row.addWidget(self.refresh_btn);row.addWidget(self.delete_btn);layout.addLayout(row)
        self.refresh_btn.clicked.connect(self.refresh);self.delete_btn.clicked.connect(self.delete_selected);self.table.itemSelectionChanged.connect(lambda:self.delete_btn.setEnabled(bool(self.table.selectionModel().selectedRows())));self.delete_btn.setEnabled(False);self.refresh()
    def refresh(self):
        if self.refresh_thread and self.refresh_thread.isRunning():return
        self.status.setText('Checking…');self.refresh_btn.setEnabled(False);self.refresh_thread=_ModelRefresh();self.refresh_thread.result.connect(self.loaded);self.refresh_thread.failed.connect(self.error);self.refresh_thread.start()
    def loaded(self,models):
        self.refresh_btn.setEnabled(True);self.table.setRowCount(len(models))
        for r,model in enumerate(models):
            details=model.get('details') or {};size=model.get('size') or 0
            installed_name=model.get('name','');base=installed_name.split(':',1)[0]
            entry=next((m for m in self.catalog if m.get('ollama_tag') and m['ollama_tag'].split(':',1)[0]==base),None)
            if entry:
                fit=fit_model(entry,self.hardware);fit_text=('fits '+str(fit['mode']) if fit['fits'] else 'does not fit')
            else:fit_text='custom / unclassified'
            cells=[installed_name,f'{size/1e9:.2f} GB' if size else '—',details.get('family') or '—',details.get('parameter_size') or '—',details.get('quantization_level') or '—',fit_text]
            for c,value in enumerate(cells):
                item=QTableWidgetItem(str(value))
                if c==0:item.setData(Qt.ItemDataRole.UserRole,model.get('name'))
                self.table.setItem(r,c,item)
        self.status.setText(f'{len(models)} installed model(s)');self.delete_btn.setEnabled(bool(self.table.selectionModel().selectedRows()))
    def error(self,message):self.refresh_btn.setEnabled(True);self.status.setText(('Ollama unavailable: ')+message)
    def delete_selected(self):
        row=self.table.currentRow()
        if row<0:return
        name=self.table.item(row,0).data(Qt.ItemDataRole.UserRole)
        text=f'Delete {name} and its model data from Ollama storage? This cannot be undone.'
        if QMessageBox.warning(self,'Confirm deletion',text,QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Yes:return
        self.delete_btn.setEnabled(False);self.status.setText('Deleting…');self.delete_thread=_ModelDelete(name);self.delete_thread.result.connect(self.deleted);self.delete_thread.failed.connect(self.error);self.delete_thread.start()
    def deleted(self,name):self.changed.emit();self.refresh()
    def done(self,result):
        if any(worker and worker.isRunning() for worker in (self.refresh_thread,self.delete_thread)):
            self.status.setText('Wait for the local operation to finish before closing.');return
        super().done(result)

class DocumentsDialog(QDialog):
    def done(self,result):
        if self.task and self.task.isRunning():
            self.status.setText('Wait for local indexing to complete before closing.');return
        super().done(result)
    def __init__(self,store,embed_model,lang='ar',parent=None):
        super().__init__(parent);lang='en';self.store=store;self.embed_model=embed_model;self.index_model=store.get_setting('rag_embedding_model','');self.lang='en';self.task=None;self.setWindowTitle('Documents & local RAG');self.resize(830,500);layout=QVBoxLayout(self)
        note='Files are indexed locally. An installed embedding model such as bge-m3 is required. Removing a document only removes it from the index, not from its original location.'
        layout.addWidget(QLabel(note));project_row=QHBoxLayout();project_row.addWidget(QLabel('Project:'));self.project=QLineEdit();self.project.setPlaceholderText('General / project name');project_row.addWidget(self.project);layout.addLayout(project_row)
        self.table=QTableWidget(0,4);self.table.setHorizontalHeaderLabels(['Document','Project','Source path','Chunks']);self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.ResizeToContents);self.table.horizontalHeader().setSectionResizeMode(2,QHeaderView.ResizeMode.Stretch);self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows);self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers);layout.addWidget(self.table)
        row=QHBoxLayout();self.status=QLabel('');row.addWidget(self.status,1);self.import_btn=QPushButton('Import files…');self.remove_btn=QPushButton('Remove from index');self.reindex_btn=QPushButton('Re-index');self.close_btn=QPushButton('Close');row.addWidget(self.import_btn);row.addWidget(self.remove_btn);row.addWidget(self.reindex_btn);row.addWidget(self.close_btn);layout.addLayout(row)
        self.import_btn.clicked.connect(self.import_files);self.remove_btn.clicked.connect(self.remove_selected);self.reindex_btn.clicked.connect(self.reindex);self.close_btn.clicked.connect(self.accept);self.table.itemSelectionChanged.connect(lambda:self.remove_btn.setEnabled(bool(self.table.selectionModel().selectedRows())));self.remove_btn.setEnabled(False);self.refresh()
    def refresh(self):
        rag=LocalRAG(self.store,lambda texts:[]);items=rag.documents();self.table.setRowCount(len(items))
        with self.store.connect() as db:
            counts={r['document_id']:r['n'] for r in db.execute('SELECT document_id,count(*) AS n FROM document_chunks GROUP BY document_id')}
        for row,doc in enumerate(items):
            values=[doc['source_name'],doc['project'] or 'General',doc['source_path'],str(counts.get(doc['id'],0))]
            for col,value in enumerate(values):
                cell=QTableWidgetItem(str(value))
                if col==0:cell.setData(Qt.ItemDataRole.UserRole,doc['id'])
                self.table.setItem(row,col,cell)
        self.stale=bool(items and self.embed_model and self.index_model!=self.embed_model)
        self.import_btn.setEnabled(not self.stale and bool(self.embed_model))
        self.reindex_btn.setEnabled(bool(items and self.embed_model))
        if self.stale:self.status.setText('Embedding model changed; re-index all documents before retrieval.')
    def _start(self,files,reindex=False):
        if not self.embed_model:
            QMessageBox.information(self,'EVO AI','Install a local embedding model (for example bge-m3) in Model Manager and select it in generation settings first.');return
        if self.stale and not reindex:
            QMessageBox.information(self,'EVO AI','Re-index the existing documents with this model first.');return
        self.import_btn.setEnabled(False);self.reindex_btn.setEnabled(False);self.close_btn.setEnabled(False);self.status.setText('Indexing…');self.task=_DocumentTask(self.store,files,self.project.text().strip(),self.embed_model,reindex);self.task.progress.connect(self.status.setText);self.task.done.connect(self.done);self.task.failed.connect(self.failed);self.task.start()
    def import_files(self):
        paths,_=QFileDialog.getOpenFileNames(self,'Select local documents','','Documents (*.pdf *.txt *.md *.py *.js *.ts *.json *.html *.css *.yaml *.yml *.toml *.sql *.rs *.go);;All files (*)')
        if paths:self._start(paths)
    def reindex(self):self._start([],True)
    def done(self,results):
        self.close_btn.setEnabled(True);failures=[r for r in results if r.get('error')]
        if results and not failures:
            self.index_model=self.embed_model;self.store.set_setting('rag_embedding_model',self.embed_model)
        self.refresh();self.status.setText(f'{len(results)-len(failures)} succeeded, {len(failures)} failed')
        if self.stale:self.status.setText('Some files could not be re-indexed; the old index remains marked stale.')
        if failures:
            QMessageBox.warning(self,'EVO AI','\n'.join(f"{Path(x['path']).name}: {x['error']}" for x in failures[:8]))
    def failed(self,message):self.close_btn.setEnabled(True);self.refresh();self.status.setText(message)
    def remove_selected(self):
        row=self.table.currentRow()
        if row<0:return
        doc_id=self.table.item(row,0).data(Qt.ItemDataRole.UserRole);name=self.table.item(row,0).text()
        if QMessageBox.question(self,'EVO AI',f'Remove {name} from EVO AI index? The original file will remain.')==QMessageBox.StandardButton.Yes:
            LocalRAG(self.store,lambda texts:[]).remove_document(doc_id);self.refresh()
    def closeEvent(self,event):
        if self.task and self.task.isRunning():
            event.ignore();self.status.setText('Wait for local indexing to complete before closing.');return
        event.accept()

class MemoryCenterDialog(QDialog):
    def __init__(self,service,store,auto_enabled=True,lang='ar',parent=None):
        super().__init__(parent);lang='en';self.service=service;self.store=store;self.lang='en';self.setWindowTitle('Memory Center');self.resize(940,550);layout=QVBoxLayout(self)
        layout.addWidget(QLabel('Every item here is visible, editable and removable. Memory suggestions are never saved without your approval. This is separate from model fine-tuning or weight updates.'))
        options=QHBoxLayout();self.auto=QCheckBox('Suggest memories after replies (approval required)');self.auto.setChecked(auto_enabled);self.auto.stateChanged.connect(lambda state:self.store.set_setting('auto_memory','1' if state else '0'));options.addWidget(self.auto);self.query=QLineEdit();self.query.setPlaceholderText('Search memories…');options.addWidget(self.query);self.search_btn=QPushButton('Search');options.addWidget(self.search_btn);layout.addLayout(options)
        self.table=QTableWidget(0,6);self.table.setHorizontalHeaderLabels(['Memory','Category','Source','Project','Confidence','Relevance']);self.table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch);self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows);self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers);layout.addWidget(self.table)
        row=QHBoxLayout();self.status=QLabel('');row.addWidget(self.status,1);self.add_btn=QPushButton('Add');self.edit_btn=QPushButton('Edit');self.delete_btn=QPushButton('Delete');self.delall_btn=QPushButton('Delete all');self.reembed_btn=QPushButton('Re-embed');self.export_btn=QPushButton('Export JSON');self.import_btn=QPushButton('Import JSON…');self.close_btn=QPushButton('Close')
        for button in [self.add_btn,self.edit_btn,self.delete_btn,self.delall_btn,self.reembed_btn,self.export_btn,self.import_btn,self.close_btn]:row.addWidget(button)
        layout.addLayout(row);self.add_btn.clicked.connect(self.add_memory);self.edit_btn.clicked.connect(self.edit_memory);self.delete_btn.clicked.connect(self.delete_memory);self.delall_btn.clicked.connect(self.delete_all);self.reembed_btn.clicked.connect(self.reembed);self.export_btn.clicked.connect(self.export_memories);self.import_btn.clicked.connect(self.import_memories);self.search_btn.clicked.connect(self.refresh);self.query.returnPressed.connect(self.refresh);self.close_btn.clicked.connect(self.accept);self.table.itemSelectionChanged.connect(self._selection);self._selection();self.refresh()
    def _selection(self):
        enabled=bool(self.table.selectionModel().selectedRows())
        self.edit_btn.setEnabled(enabled);self.delete_btn.setEnabled(enabled)
    def refresh(self):
        all_memories=self.service.list();stale=sum(1 for x in all_memories if self.service.embedder and (x.get('embedding') is None or x.get('embedding_model')!=self.service.embedding_model))
        q=self.query.text().strip();items=self.service.search(q,top_k=100) if q else [{**x,'score':None,'match_mode':'—'} for x in all_memories]
        self.table.setRowCount(len(items))
        for r,item in enumerate(items):
            source=f"{item.get('source_type','manual')}"+(f" · chat {item['source_conversation_id']}" if item.get('source_conversation_id') else '')
            vals=[item['text'],item['category'],source,item.get('project') or 'General',f"{item.get('confidence',1):.2f}",f"{item['score']:.3f} ({item['match_mode']})" if item.get('score') is not None else '—']
            for c,value in enumerate(vals):
                cell=QTableWidgetItem(str(value))
                if c==0:cell.setData(Qt.ItemDataRole.UserRole,item['id'])
                self.table.setItem(r,c,cell)
        self.reembed_btn.setEnabled(bool(stale and self.service.embedder))
        self.status.setText((f"{len(items)} memories; {stale} need re-embedding") if stale else (f"{len(items)} memories"))
    def reembed(self):
        try:
            count=self.service.reembed_all();self.refresh();self.status.setText(f'Re-embedded {count} memories.')
        except Exception as exc:QMessageBox.warning(self,'EVO AI',str(exc))
    def add_memory(self):
        text,ok=QInputDialog.getMultiLineText(self,'EVO AI','Enter a durable fact or preference; never store passwords or secrets:')
        if not ok:return
        category,ok=QInputDialog.getItem(self,'EVO AI','Category:',sorted(__import__('backend.memory',fromlist=['CATEGORIES']).CATEGORIES),0,False)
        if not ok:return
        try:self.service.add(text,category=category,approved=True);self.refresh()
        except Exception as exc:QMessageBox.warning(self,'EVO AI',str(exc))
    def edit_memory(self):
        row=self.table.currentRow()
        if row<0:return
        memory_id=self.table.item(row,0).data(Qt.ItemDataRole.UserRole);current=self.service.list();item=next((x for x in current if x['id']==memory_id),None)
        if not item:return
        text,ok=QInputDialog.getMultiLineText(self,'EVO AI','Edit memory:',item['text'])
        if not ok:return
        try:self.service.edit(memory_id,text);self.refresh()
        except Exception as exc:QMessageBox.warning(self,'EVO AI',str(exc))
    def delete_memory(self):
        row=self.table.currentRow()
        if row<0:return
        memory_id=self.table.item(row,0).data(Qt.ItemDataRole.UserRole)
        if QMessageBox.question(self,'EVO AI','Permanently delete this memory?')==QMessageBox.StandardButton.Yes:self.service.delete(memory_id);self.refresh()
    def delete_all(self):
        if QMessageBox.warning(self,'EVO AI','Delete every memory? This cannot be undone.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)==QMessageBox.StandardButton.Yes:self.service.delete_all();self.refresh()
    def export_memories(self):
        path,_=QFileDialog.getSaveFileName(self,'Export memories','','JSON (*.json)')
        if path:
            try:n=self.service.export_json(path);self.status.setText(f'Exported {n}.')
            except Exception as exc:QMessageBox.warning(self,'EVO AI',str(exc))
    def import_memories(self):
        path,_=QFileDialog.getOpenFileName(self,'Import memories','','JSON (*.json)')
        if not path:return
        try:
            data=json.loads(Path(path).read_text(encoding='utf-8'));rows=data.get('memories',[])
            if not isinstance(rows,list):raise ValueError('Invalid export')
            preview='\n'.join(f"• {str(x.get('text',''))[:120]}" for x in rows[:8] if isinstance(x,dict))
            text=f'Import {len(rows)} item(s) from {Path(path).name}?\n\n{preview}'
            if QMessageBox.warning(self,'Confirm import',text,QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Yes:return
            result=self.service.import_json(path,approved=True);self.status.setText(f'Imported {len(result)}.');self.refresh()
        except Exception as exc:QMessageBox.warning(self,'EVO AI',str(exc))

class MemoryApprovalDialog(QDialog):
    def __init__(self,candidates,service,conversation_id,project='',lang='ar',parent=None):
        super().__init__(parent);lang='en';self.service=service;self.cid=conversation_id;self.project=project;self.lang='en';self.checks=[];self.setWindowTitle('Memory suggestions — your approval required');layout=QVBoxLayout(self);layout.addWidget(QLabel('These are suggestions from your own messages only. Nothing is saved unless you select it. Review each item.'))
        for item in candidates:
            box=QCheckBox(f"[{item['category']}] {item['text']}");box.setChecked(False);self.checks.append((box,item));layout.addWidget(box)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);buttons.button(QDialogButtonBox.StandardButton.Ok).setText('Save selected');buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('Dismiss');buttons.accepted.connect(self.accept_selected);buttons.rejected.connect(self.reject);layout.addWidget(buttons)
    def accept_selected(self):
        count=0
        for box,item in self.checks:
            if box.isChecked():
                try:self.service.add(item['text'],category=item['category'],source_type='conversation',source_conversation_id=self.cid,project=self.project,approved=True);count+=1
                except Exception as exc:QMessageBox.warning(self,'EVO AI',str(exc))
        if count:QMessageBox.information(self,'EVO AI',f"Approved {count} memory item(s).")
        self.accept()

class PrivacyDataDialog(QDialog):
    def __init__(self, protection, lang='ar', parent=None):
        super().__init__(parent)
        self.protection = protection
        self.lang = lang
        self.delete_requested = False
        self.setWindowTitle('Privacy & data')
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(
            'Personal data is encrypted when the app closes and decrypted while it runs. Model files remain unencrypted. Keep the passphrase: encrypted data cannot be recovered without it. SSD deletion is best-effort only.'
        ))
        layout.addWidget(QLabel(('Data folder: ') + str(protection.profile_dir)))
        self.encrypt = QCheckBox('Encrypt personal data on close')
        self.encrypt.setChecked(protection.enabled)
        layout.addWidget(self.encrypt)
        self.password = QLineEdit(); self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm = QLineEdit(); self.confirm.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_label = QLabel('Passphrase (at least 12 characters):')
        self.confirm_label = QLabel('Confirm passphrase:')
        layout.addWidget(self.password_label); layout.addWidget(self.password)
        layout.addWidget(self.confirm_label); layout.addWidget(self.confirm)
        self.encrypt.toggled.connect(self._refresh_password_fields)
        self._refresh_password_fields()
        self.status = QLabel('')
        layout.addWidget(self.status)
        self.delete_button = QPushButton('Delete all my data and managed models…')
        self.delete_button.clicked.connect(self._confirm_delete_all)
        layout.addWidget(self.delete_button)
        layout.addWidget(QLabel('Models owned by an external Ollama service are not removed by this button.'))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText('Save')
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText('Cancel')
        buttons.accepted.connect(self._save); buttons.rejected.connect(self.reject); layout.addWidget(buttons)

    def _refresh_password_fields(self, *_):
        needs_password = self.encrypt.isChecked() and not self.protection.enabled
        for widget in (self.password_label, self.password, self.confirm_label, self.confirm):
            widget.setVisible(needs_password)

    def _save(self):
        try:
            if self.encrypt.isChecked() and not self.protection.enabled:
                if self.password.text() != self.confirm.text():
                    raise ValueError('Passphrases do not match.')
                self.protection.enable(self.password.text())
            elif not self.encrypt.isChecked() and self.protection.enabled:
                answer = QMessageBox.warning(self, self.windowTitle(), 'Personal data will remain unencrypted after closing. Continue?', QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
                if answer != QMessageBox.StandardButton.Yes:
                    return
                self.protection.disable()
            self.accept()
        except Exception as exc:
            self.status.setText(str(exc))

    def _confirm_delete_all(self):
        text = ('This irreversibly deletes chats, settings, memories, document chunks, and models managed in this EVO AI profile. It cannot be undone. Models owned by an external Ollama service are not included. Continue?')
        answer = QMessageBox.warning(self, self.windowTitle(), text, QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
        if answer != QMessageBox.StandardButton.Yes:
            return
        confirmation, ok = QInputDialog.getText(self, self.windowTitle(), 'Type DELETE to confirm:')
        if ok and confirmation == 'DELETE':
            self.delete_requested = True
            self.accept()

class GenerationSettingsDialog(QDialog):
    def __init__(self,current,installed_models,embed_model,lang='ar',parent=None):
        super().__init__(parent);lang='en';self.lang='en';self.setWindowTitle('Local generation settings');layout=QVBoxLayout(self)
        layout.addWidget(QLabel('Settings are sent only to local Ollama.'))
        self.temperature=QDoubleSpinBox();self.temperature.setRange(0,2);self.temperature.setSingleStep(.1);self.temperature.setDecimals(1);self.temperature.setValue(float(current.get('temperature',.7)))
        self.context=QSpinBox();self.context.setRange(1024,131072);self.context.setSingleStep(1024);self.context.setValue(int(current.get('num_ctx',8192)))
        self.predict=QSpinBox();self.predict.setRange(64,8192);self.predict.setSingleStep(128);self.predict.setValue(int(current.get('num_predict',1024)))
        for label,widget in [('Temperature' if lang=='en' else 'درجة العشوائية',self.temperature),('Context tokens' if lang=='en' else 'حد سياق النموذج',self.context),('Max output tokens' if lang=='en' else 'أقصى طول للرد',self.predict)]:
            row=QHBoxLayout();row.addWidget(QLabel(label));row.addWidget(widget);layout.addLayout(row)
        self.embedding=QComboBox();self.embedding.addItem('— no embeddings —','')
        candidates=[m for m in installed_models if is_embedding_model(m)]
        for model in sorted(set(candidates+[embed_model] if embed_model else candidates)):self.embedding.addItem(model,model)
        index=self.embedding.findData(embed_model);self.embedding.setCurrentIndex(index if index>=0 else 0)
        row=QHBoxLayout();row.addWidget(QLabel('Local embedding model:'));row.addWidget(self.embedding);layout.addLayout(row)
        if not candidates:layout.addWidget(QLabel('No embedding model found. Pull bge-m3 in Model Manager to enable semantic RAG.'))
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)
    def values(self):return {'temperature':self.temperature.value(),'num_ctx':self.context.value(),'num_predict':self.predict.value()},self.embedding.currentData()
