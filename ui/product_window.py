"""Retained local services, page factories and worker/resource ownership."""
from __future__ import annotations
import platform,shutil
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,Signal,QPropertyAnimation,QEasingCurve
from PySide6.QtGui import QShortcut,QKeySequence
from PySide6.QtWidgets import QMainWindow,QWidget,QVBoxLayout,QHBoxLayout,QFrame,QPushButton,QToolButton,QScrollArea,QStackedWidget,QPlainTextEdit,QComboBox,QListWidget,QListWidgetItem,QLineEdit,QProgressBar,QSplitter,QInputDialog,QMessageBox,QApplication,QFileDialog
from backend.hardware import detect,recommend
from backend.model_registry import ModelRegistry,canonical
from backend.chat_session import ChatSessions
from backend.preferences import MemoryPreferences
from backend.workspace import Workspace,character_prompt
from backend.ollama import OllamaBackend
from backend import network_guard
from ui.workers import RuntimeStartWorker,ChatWorker,DownloadWorker,FunctionWorker,MemoryLearningWorker
from ui.components import text_label,button,ChatFeed
from ui.design import stylesheet,icon,ensure_fonts

class Composer(QPlainTextEdit):
    submitted=Signal()
    def keyPressEvent(self,event):
        if event.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter) and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:self.submitted.emit();return
        super().keyPressEvent(event)

class CoreWindow(QMainWindow):
    def __init__(self,store,runtime_manager=None,data_protection=None,run_first_run_wizard=False):
        super().__init__();ensure_fonts();self.store=store;self.runtime_manager=runtime_manager;self.data_protection=data_protection;self.delete_all_requested=False;self.run_first_run_wizard=run_first_run_wizard
        self.lang='en';self.offline=store.get_setting('offline','1')=='1';self.light=store.get_setting('theme','dark')=='light';self.registry=ModelRegistry();self.models=self.registry.entries
        import psutil
        self.hw={'os':platform.system(),'arch':platform.machine(),'cpu':platform.processor(),'cpu_cores':psutil.cpu_count(),'ram_gb':psutil.virtual_memory().total/1024**3,'gpu':None,'free_disk_gb':shutil.disk_usage(store.path.parent).free/1024**3}
        self.recommendations=recommend(self.hw,self.models);self.sessions=ChatSessions(store);self.workspace=Workspace(store);self.active_id=None;self.active_kind='chat';self.active_character=None
        self.worker=None;self.downloader=None;self.model_worker=None;self.runtime_worker=None;self.hw_worker=None;self.memory_proposal_worker=None;self._proposal_workers=[];self._threads=set();self._tasks=set();self._close_pending=False
        from backend.missions.repository import MissionRepository
        self.missions=MissionRepository(store);self.missions.recover();self.mission_worker=None
        self.installed_models=[];self.inventory=[];self.pages={};self.download_queue=[];self.download_rows={};self._stream_text='';self._stream_bubble=None;self._request_context=None;self._regenerate_target=None
        self.pending_images=[]
        self._activate_tags={}
        self.embedding_model=store.get_setting('embedding_model','bge-m3');self.generation={};self.load_preferences();self.setWindowTitle('EVO AI — Local workspace');self.resize(1380,900);self.setMinimumSize(900,640)
        self.build_shell();self._apply_offline_guard();self.apply_appearance();self.refresh_projects();self.refresh_conversations();self.navigate(store.get_setting('startup_page','chat'))
        self.stream_timer=QTimer(self);self.stream_timer.setInterval(45);self.stream_timer.timeout.connect(self.flush_stream)
        self.status_timer=QTimer(self);self.status_timer.setInterval(30000);self.status_timer.timeout.connect(self.refresh_models);self.status_timer.start()
        self.scan_device()
        if runtime_manager:self.retry_runtime()
        else:self.refresh_models()
        if run_first_run_wizard:QTimer.singleShot(0,self._maybe_show_first_run)
        for key,callback in [('Ctrl+N',self.new_conversation),('Ctrl+K',self.focus_history),('Ctrl+,',lambda:self.navigate('settings')),('Escape',self.stop_generation),('Ctrl+S',self.save_current_editor)]:
            shortcut=QShortcut(QKeySequence(key),self);shortcut.activated.connect(callback)
    def t(self,en,ar):
        from ui.i18n import text
        return text(en,ar,self.lang)
    def apply_appearance(self):
        theme=self.store.get_setting('theme','dark');self.light=theme=='light';self.setStyleSheet(stylesheet(theme,int(self.store.get_setting('interface_scale','100'))));self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        for key,(item,en,ar) in self.nav_buttons.items():item.setIcon(icon(key,theme));item.setText('' if self._collapsed else en);item.setToolTip(en)
        from ui.components import CodeEditor
        for editor in self.findChildren(CodeEditor):editor.highlighter.rehighlight()
        self.history_hint.setText('Enter to send · Shift+Enter for a new line' if MemoryPreferences.read(self.store).save_history else 'History off · future messages stay in this session')
    def load_preferences(self):
        self.embedding_model=self.store.get_setting('embedding_model','bge-m3');self.generation={'temperature':float(self.store.get_setting('temperature','.7')),'num_ctx':int(self.store.get_setting('num_ctx','8192')),'num_predict':int(self.store.get_setting('num_predict','1024'))}
    def settings_changed(self):self.load_preferences();self.offline=self.store.get_setting('offline','1')=='1';self._apply_offline_guard();self.apply_appearance()
    def navigate(self,name):
        if name=='history':
            if self.active_kind=='roleplay' and not self.worker_running():self.active_kind='chat';self.active_character=None;self.active_id=None;self.refresh_conversations();self.render_conversation()
            self.stack.setCurrentWidget(self.pages['chat']);self.history_panel.show();self.history_search.setFocus();return
        if name not in self.pages:
            if name=='missions':
                from ui.missions_page import MissionsPage
                page=MissionsPage(self)
            elif name=='models':
                from ui.model_library import ModelLibraryPage
                page=ModelLibraryPage(self.store,self.registry,self.hw,self.lang);page.install.connect(self.queue_model_entry);page.remove.connect(self.remove_model);page.use.connect(self.use_model);page.refresh_requested.connect(self.refresh_models);page.rescan.connect(self.scan_device);page.set_inventory(self.inventory)
            elif name=='memory':
                from ui.memory_page import MemoryPage
                page=MemoryPage(self);page.settings_requested.connect(lambda:self.navigate('settings'))
            elif name in ('projects','notes','tasks','documents'):
                from ui.workspace_pages import ProjectsPage,RecordsPage,DocumentsPage
                page=ProjectsPage(self) if name=='projects' else DocumentsPage(self) if name=='documents' else RecordsPage(self,name)
            elif name=='code':
                from ui.code_page import CodePage
                page=CodePage(self)
            elif name=='images':
                from ui.creative_pages import ImagePage
                page=ImagePage(self)
            elif name=='roleplay':
                from ui.creative_pages import RoleplayPage
                page=RoleplayPage(self)
            elif name=='settings':
                from ui.settings_page import SettingsPage
                page=SettingsPage(self.store,self.lang);page.changed.connect(self.settings_changed);page.appearance_changed.connect(self.apply_appearance);page.language_changed.connect(self.language_changed);page.setup_requested.connect(self.open_setup);page.retry_requested.connect(self.retry_runtime);page.privacy_requested.connect(self.open_privacy_settings)
                import json
                page.diagnostic_requested.connect(lambda:self.run_task(self.store.integrity_check,lambda result:page.diagnostics.setPlainText(json.dumps(result,indent=2))))
            elif name=='downloads':page=self.make_downloads()
            else:name='chat';page=self.pages['chat']
            if name not in self.pages:self.pages[name]=page;self.stack.addWidget(page)
        self.stack.setCurrentWidget(self.pages[name]);self.current_page=name
        for key,(item,_,_) in self.nav_buttons.items():item.setChecked(key==name)
        if hasattr(self.pages[name],'refresh'):self.pages[name].refresh()
    def retain_worker(self,worker):
        self._threads.add(worker);worker.finished.connect(lambda:self._thread_finished(worker),Qt.ConnectionType.QueuedConnection);return worker
    def _thread_finished(self,worker):
        self._threads.discard(worker);self._tasks.discard(worker)
        if worker in self._proposal_workers:self._proposal_workers.remove(worker)
        for name in ('worker','downloader','model_worker','runtime_worker','hw_worker','mission_worker'):
            if getattr(self,name,None) is worker:setattr(self,name,None)
        code=self.pages.get('code')
        if code and code.assistant_worker is worker:code.assistant_worker=None
        worker.deleteLater()
        if self._close_pending:QTimer.singleShot(0,self.close)
    def run_task(self,function,callback=None,failed=None):
        if self._close_pending:return None
        worker=FunctionWorker(function);self._tasks.add(worker);self.retain_worker(worker)
        if callback:worker.result.connect(callback,Qt.ConnectionType.QueuedConnection)
        worker.failed.connect(failed or self.error,Qt.ConnectionType.QueuedConnection);worker.start();return worker
    def error(self,message):self.status.setText('Could not complete: '+message)
    def scan_device(self):
        if getattr(self,'hw_worker',None) and self.hw_worker.isRunning():return
        path=getattr(self.runtime_manager,'model_dir',self.store.path.parent)
        if 'models' in self.pages:self.pages['models'].device.setText('Checking memory, graphics and storage…')
        self.hw_worker=self.run_task(lambda:detect(path),self.hardware_loaded)
    def hardware_loaded(self,hw):
        hw['cpu_only']=getattr(self.runtime_manager,'compute_mode','auto')=='cpu'
        self.hw=hw;self.recommendations=recommend(hw,self.models,self.installed_models)
        if 'models' in self.pages:self.pages['models'].hw=hw;self.pages['models'].render()
    def refresh_models(self):
        if self._close_pending or (self.model_worker and self.model_worker.isRunning()):return
        self.model_worker=self.run_task(lambda:self.registry.inspect(OllamaBackend(timeout=5)),self.models_loaded,self.models_failed)
    def models_loaded(self,models):
        if models and isinstance(models[0],str):models=[dict(name=tag,capabilities=(self.registry.lookup(tag) or {}).get('capabilities',[]),catalog=self.registry.lookup(tag)) for tag in models]
        self.inventory=models;self.installed_models=[m['name'] for m in models];previous=self.store.get_setting('chat_model','');self.model_box.blockSignals(True);self.model_box.clear()
        for model in models:
            if 'completion' in model.get('capabilities',[]) and not model.get('remote'):self.model_box.addItem(model['name'])
        if previous in [self.model_box.itemText(i) for i in range(self.model_box.count())]:self.model_box.setCurrentText(previous)
        for entry in models:
            name=entry['name']
            key=canonical(name)
            if key not in self._activate_tags or entry.get('remote'):continue
            purpose=self._activate_tags.pop(key)
            if purpose=='embed' and 'embedding' in entry.get('capabilities',[]):
                self.store.set_setting('embedding_model',name);self.embedding_model=name
                self.status.setText('Search model selected. Re-index documents to use it with existing files.')
            elif purpose!='embed' and 'completion' in entry.get('capabilities',[]):
                self.model_box.setCurrentText(name);self.store.set_setting('chat_model',name)
                self.status.setText('Ready for chat · '+name)
            else:self.error('Installed model did not report the expected capability. Check Model Library.')
        self.model_box.blockSignals(False);self.connection.setText('● Local engine ready'+f'  ·  {len(models)} '+'installed models')
        if 'models' in self.pages:self.pages['models'].set_inventory(models)
    def models_failed(self,message):self.connection.setText('Local engine unavailable — retry in Settings');self.status.setText(message)
    def runtime_started(self,result):self.connection.setText(result.message);self.refresh_models() if result.available else None
    def retry_runtime(self):
        if not self.runtime_manager:self.refresh_models();return
        if self.runtime_worker and self.runtime_worker.isRunning():return
        self.runtime_worker=self.retain_worker(RuntimeStartWorker(self.runtime_manager));self.runtime_worker.result.connect(self.runtime_started);self.runtime_worker.start()
    def _apply_offline_guard(self):network_guard.enable() if self.offline else network_guard.disable()
    def toggle_offline(self):self.offline=not self.offline;self.store.set_setting('offline',int(self.offline));self._apply_offline_guard()
    def refresh_projects(self):
        previous=self.project_box.currentData();self.project_box.blockSignals(True);self.project_box.clear();self.project_box.addItem('Personal','')
        for row in self.workspace.projects():self.project_box.addItem(row['name'],row['name'])
        self.project_box.setCurrentIndex(max(0,self.project_box.findData(previous)));self.project_box.blockSignals(False)
    def set_project(self,name):self.refresh_projects();self.project_box.setCurrentIndex(max(0,self.project_box.findData(name)))
    def worker_running(self):return bool(self.worker and self.worker.isRunning())
    def fill_prompt(self,text):self.input.setPlainText(text);self.input.setFocus()
    def attach_image(self):
        selected=next((m for m in self.inventory if m['name']==self.model_box.currentText()),{})
        if 'vision' not in selected.get('capabilities',[]):self.status.setText('Select an inspected vision-capable model first.');return
        path,_=QFileDialog.getOpenFileName(self,'Attach image','','Images (*.png *.jpg *.jpeg *.webp)')
        if path:
            from backend.attachments import inspect_image
            def attached(descriptor):self.pending_images=[descriptor];self.status.setText('Image attached: '+descriptor['name'])
            self.run_task(lambda:inspect_image(path),attached)
    def begin_response(self,regenerate_target=None):
        if self.mission_worker and self.mission_worker.isRunning():self.status.setText('Pause the active mission before starting chat inference.');self.status.show();return
        self.load_preferences();cid=self.active_id;messages=list(self.sessions.messages(cid));conv=self.conversation();self._regenerate_target=dict(regenerate_target) if regenerate_target else None
        if regenerate_target:
            if regenerate_target['id'] not in [m['id'] for m in messages]:messages=self.store.message_page(cid,before_id=regenerate_target['id'],limit=100)
            else:messages=messages[:next(i for i,m in enumerate(messages) if m['id']==regenerate_target['id'])]
        request=[{'role':m['role'],'content':m['content'],'attachments':m.get('attachments',[])} for m in messages[-80:]]
        prompt=conv.get('system_prompt','');scope=self.project_box.currentData() or '';use_memory=MemoryPreferences.read(self.store).long_term_memory;use_documents=True;memory_scope=None;options=dict(self.generation)
        if self.active_character:
            prompt=character_prompt(self.active_character)+'\n'+prompt;memory_scope='roleplay:'+str(self.active_character['id']);use_memory=use_memory and bool(self.active_character['use_memory']);use_documents=False;options['temperature']=self.active_character['creativity'];options['num_predict']=self.active_character['response_tokens']
        if prompt:request.insert(0,{'role':'system','content':prompt})
        self._stream_text=''
        self._stream_bubble=next((bubble for bubble in self.feed.bubbles if regenerate_target and bubble.message['id']==regenerate_target['id']),None)
        if self._stream_bubble is None:self._stream_bubble=self.feed.add({'id':None,'role':'assistant','content':''},self.lang)
        self._stream_bubble.render('',streaming=True);self.feed.show();self.welcome.hide();self.feed.follow=True
        context=(lambda:self.workspace.context(scope)) if not self.active_character else ''
        self.worker=ChatWorker(self.store,cid,self.model_box.currentText(),request,options['temperature'],options,self.embedding_model,scope,persist=False,use_memory=use_memory,use_documents=use_documents,memory_scope=memory_scope,extra_context=context)
        self.retain_worker(self.worker);self._request_context=(cid,request[-1]['content'] if request else '',memory_scope or scope,bool(self.active_character),use_memory)
        self.worker.chunk.connect(self.on_chunk);self.worker.done.connect(self.chat_done);self.worker.failed.connect(self.chat_failed);self.worker.context_info.connect(self.status.setText);self.worker.security_notice.connect(self.status.setText);self._set_chat_controls(False);self.stream_timer.start();self.worker.start()
    def on_chunk(self,text):self._stream_text+=text
    def chat_failed(self,message):
        self.stream_timer.stop();self._set_chat_controls(True)
        if self._stream_bubble:self._stream_bubble.render(self._stream_text+'\n\n'+'Response failed: '+message)
        self._stream_bubble=None;self.error(message)
    def stop_generation(self):
        if self.worker_running():self.worker.stop();self.status.setText('Stopping local generation…')
    def message_action(self,action,message):
        if self.worker_running() or message.get('id') is None:return
        if action=='edit':
            text,ok=QInputDialog.getMultiLineText(self,'EVO AI','Edit message',message['content'])
            if ok and text.strip():self.sessions.edit(self.active_id,message['id'],text);self.render_conversation()
        elif action=='delete':
            if QMessageBox.question(self,'EVO AI','Delete this message?')==QMessageBox.StandardButton.Yes:self.sessions.delete(self.active_id,message['id']);self.render_conversation()
        elif action=='regenerate':self.begin_response(message)
        elif action=='memory':
            from backend.memory import MemoryService
            text,ok=QInputDialog.getMultiLineText(self,'EVO AI','Choose the durable fact to remember. Do not include secrets.',message['content'])
            scope='roleplay:'+str(self.active_character['id']) if self.active_character else (self.project_box.currentData() or '')
            if ok and text.strip():self.run_task(lambda:MemoryService(self.store).add(text,source_type='manual',project=scope,approved=True),lambda _:self.status.setText('Saved to local memory.'))
    def use_model(self,tag):self.model_box.setCurrentText(tag);self.store.set_setting('chat_model',tag);self.navigate('chat')
    def make_downloads(self):
        page=QWidget();layout=QVBoxLayout(page);layout.setContentsMargins(28,24,28,24);layout.addWidget(text_label('Downloads','Title'));layout.addWidget(text_label('Only explicitly selected models download. One transfer runs at a time; retry uses Ollama’s cached blobs.','Muted'));self.download_list=QListWidget();layout.addWidget(self.download_list,1);controls=QHBoxLayout();controls.addWidget(button('Cancel current',self.cancel_download));controls.addWidget(button('Cancel selected queued item',self.cancel_queued));controls.addWidget(button('Retry selected',self.retry_download));layout.addLayout(controls);return page
    def download_model_entry(self,model,parent=None):
        if self._close_pending or (self.downloader and self.downloader.isRunning()):return
        self.queue_model_entry(model,parent)
    def queue_model_entry(self,model,parent=None):
        if self._close_pending:return
        if not model or not model.get('ollama_tag'):return
        if any(row['ollama_tag']==model['ollama_tag'] for row in self.download_queue) or (self.downloader and self.downloader.isRunning() and self.downloader.tag==model['ollama_tag']):return
        tag=model['ollama_tag']
        source='Hugging Face' if tag.startswith('hf.co/') else 'Ollama'
        folder=Path(getattr(self.runtime_manager,'model_dir',self.store.path.parent))
        while not folder.exists() and folder!=folder.parent:folder=folder.parent
        try:free=shutil.disk_usage(folder).free/1e9
        except OSError:
            QMessageBox.warning(parent or self,'Model storage','Cannot check the model drive. Check the storage directory in Settings.');return
        pending=sum(float(row.get('size_gb',0)) for row in self.download_queue)
        if self.downloader and self.downloader.isRunning():
            pending+=float((self.registry.lookup(self.downloader.tag) or {}).get('size_gb',0))
        if (float(model.get('size_gb',0))+pending)*1.2>free:
            QMessageBox.warning(parent or self,'Model storage','Not enough space for this model and the download queue.');return
        action='Install and select' if model.get('activate_after') else 'Install'
        details=f"{action} {model.get('name',tag)}?\n\n{source}  ·  ~{model.get('size_gb','?')} GB  ·  {model.get('license','See model details')}\n{tag}"
        if model.get('activate_after') and model.get('task')=='embed':details+='\nRe-index existing documents after changing the search model.'
        from backend.hardware import fit_model
        if not fit_model(model,self.hw)['fits']:details+='\nThis model may exceed available memory. It may be slow or fail to load.'
        if QMessageBox.question(parent or self,'Install model',details,QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Yes:return
        self.navigate('downloads')
        item=QListWidgetItem(model['ollama_tag']+' · '+'Queued');item.setData(Qt.ItemDataRole.UserRole,model);self.download_list.addItem(item);self.download_rows[model['ollama_tag']]=item
        self.download_queue.append(model);self.start_next_download()
    def start_next_download(self):
        if self.downloader and self.downloader.isRunning():return
        if not self.download_queue or self._close_pending:return
        model=self.download_queue.pop(0);self.downloader=self.retain_worker(DownloadWorker(model['ollama_tag']));item=self.download_rows.pop(model['ollama_tag']);item.setText(model['ollama_tag']+' · '+'Starting…');self.current_download_item=item
        self.progress.show();self.progress.setRange(0,0);self.downloader.progress.connect(self.download_progress);self.downloader.done.connect(self.download_done);self.downloader.failed.connect(self.download_failed);self.downloader.finished.connect(lambda:QTimer.singleShot(50,self.start_next_download));self.downloader.start()
    def download_progress(self,status,completed,total):
        if total:self.progress.setRange(0,100);self.progress.setValue(min(100,round(completed/total*100)))
        self.current_download_item.setText(self.downloader.tag+' · '+status+(f' · {completed/1e9:.2f}/{total/1e9:.2f} GB' if total else ''));self.status.setText(status)
    def download_done(self,tag):
        model=self.current_download_item.data(Qt.ItemDataRole.UserRole) or {}
        if model.get('activate_after'):self._activate_tags[canonical(tag)]=model.get('task','chat')
        self.progress.hide();self.current_download_item.setText(tag+' · Installed')
        if self.model_worker and self.model_worker.isRunning():
            self.model_worker.finished.connect(lambda:QTimer.singleShot(25,self.refresh_models))
        else:self.refresh_models()
        self.scan_device()
    def download_failed(self,message):self.progress.hide();self.current_download_item.setText(self.downloader.tag+' · '+message);self.error(message)
    def cancel_download(self):
        if self.downloader and self.downloader.isRunning():self.downloader.stop()
    def retry_download(self):
        item=self.download_list.currentItem()
        if item:self.queue_model_entry(item.data(Qt.ItemDataRole.UserRole))
    def cancel_queued(self):
        item=self.download_list.currentItem()
        if not item:return
        tag=item.data(Qt.ItemDataRole.UserRole)['ollama_tag']
        if tag in self.download_rows and self.download_rows[tag] is item:
            self.download_queue=[model for model in self.download_queue if model['ollama_tag']!=tag];self.download_rows.pop(tag);item.setText(tag+' · '+'Cancelled')
    def remove_model(self,tag):
        if QMessageBox.question(self,'EVO AI',f'Delete {tag} from the local model service? This removes its model files.')==QMessageBox.StandardButton.Yes:self.run_task(lambda:OllamaBackend().delete_model(tag,confirmed_by_user=True),lambda _:self.refresh_models())
    def open_setup(self):
        if self.data_protection:
            from ui.first_run import FirstRunWizard
            FirstRunWizard(self,self.data_protection,self).exec();self.settings_changed()
    def _maybe_show_first_run(self):
        if self.data_protection and self.store.get_setting('first_run_complete','0')!='1':self.open_setup()
    def open_privacy_settings(self):
        if not self.data_protection:return
        from ui.advanced_dialogs import PrivacyDataDialog
        dialog=PrivacyDataDialog(self.data_protection,self.lang,self)
        if dialog.exec() and dialog.delete_requested:self.delete_all_requested=True;self.close()
    def save_current_editor(self):
        page=self.pages.get(getattr(self,'current_page',''))
        if page and hasattr(page,'save'):page.save()
    def closeEvent(self,event):
        for name in ('notes','tasks'):
            if name in self.pages and not self._close_pending and not self.pages[name].maybe_save():event.ignore();return
        code=self.pages.get('code')
        if code and not self._close_pending and any(e.document().isModified() for e in code.tabs_state):
            if QMessageBox.question(self,'EVO AI','Close with unsaved code editor changes?')!=QMessageBox.StandardButton.Yes:event.ignore();return
        self.status_timer.stop()
        if 'images' in self.pages and self.pages['images'].busy:self.pages['images'].cancel()
        active=[worker for worker in self._threads if worker.isRunning()]
        if active:
            self._close_pending=True
            for worker in active:
                if hasattr(worker,'stop'):worker.stop()
            self.status.setText('Finishing local background work before closing…');event.ignore();return
        if self.runtime_manager:self.runtime_manager.stop()
        event.accept()


from ui.premium_shell import PremiumShell

class ProductWindow(PremiumShell, CoreWindow):
    """Current product presentation with retained backend/service ownership."""
    pass
