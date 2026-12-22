"""Organized, explicit local preferences; history and personal memory differ."""
from __future__ import annotations
import json,shutil
from PySide6.QtCore import Signal,Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QTabWidget,QFormLayout,QComboBox,QCheckBox,QSpinBox,QDoubleSpinBox,QLineEdit,QFileDialog,QMessageBox,QPlainTextEdit,QScrollArea
from backend.preferences import enable_automatic_learning
from backend.version import app_version
from ui.components import text_label,button
from ui.update_dialog import UpdateDialog

class SettingsPage(QWidget):
    changed=Signal();appearance_changed=Signal();language_changed=Signal();setup_requested=Signal();retry_requested=Signal();privacy_requested=Signal();diagnostic_requested=Signal()
    def __init__(self,store,lang='en',parent=None):
        super().__init__(parent);self.store=store;self.lang='en';self.setObjectName('Page')
        layout=QVBoxLayout(self);layout.setContentsMargins(28,24,28,24);layout.addWidget(text_label('Settings','Title'))
        self.tabs=QTabWidget();layout.addWidget(self.tabs)
        self.general();self.ai();self.memory();self.storage();self.advanced();self.updates()
    def tr(self,en,ar):
        from ui.i18n import text
        return text(en,ar,self.lang)
    def form(self,en,ar):
        page=QWidget();layout=QVBoxLayout(page);layout.setContentsMargins(22,24,22,24);form=QFormLayout();form.setSpacing(18);form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows);layout.addLayout(form);layout.addStretch();scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(page);self.tabs.addTab(scroll,en.replace('&','&&'));return page,layout,form
    def combo(self,values,current,callback):
        widget=QComboBox()
        for label,value in values:widget.addItem(label,value)
        index=widget.findData(current);widget.setCurrentIndex(max(0,index));widget.currentIndexChanged.connect(lambda _:callback(widget.currentData()));return widget
    def general(self):
        page,layout,form=self.form('General','عام')
        form.addRow('Interface language',text_label('English. Your chats can use any language supported by the model.','Muted'))
        form.addRow('Theme',self.combo([('Dark','dark'),('Light','light')],self.store.get_setting('theme','dark'),lambda v:self._appearance('theme',v)))
        form.addRow('Interface scale',self.combo([(f'{v}%',str(v)) for v in (90,100,110,125,150)],self.store.get_setting('interface_scale','100'),lambda v:self._appearance('interface_scale',v)))
        form.addRow('Open on launch',self.combo([('Chat','chat'),('Projects','projects'),('Model library','models')],self.store.get_setting('startup_page','chat'),lambda v:self.store.set_setting('startup_page',v)))
        form.addRow(button('Run setup again',self.setup_requested.emit))
    def _language(self,value):self.store.set_setting('language',value);self.language_changed.emit()
    def _appearance(self,key,value):self.store.set_setting(key,value);self.appearance_changed.emit()
    def ai(self):
        page,layout,form=self.form('AI','الذكاء الاصطناعي')
        self.default_model=QLineEdit(self.store.get_setting('chat_model',''));self.default_model.setPlaceholderText('Choose in the chat header or model library');form.addRow('Default model',self.default_model)
        self.temperature=QDoubleSpinBox();self.temperature.setRange(0,2);self.temperature.setSingleStep(.1);self.temperature.setValue(float(self.store.get_setting('temperature','.7')));form.addRow('Creativity',self.temperature)
        self.context=QSpinBox();self.context.setRange(1024,131072);self.context.setSingleStep(1024);self.context.setValue(int(self.store.get_setting('num_ctx','8192')));form.addRow('Context tokens',self.context)
        self.predict=QSpinBox();self.predict.setRange(64,8192);self.predict.setValue(int(self.store.get_setting('num_predict','1024')));form.addRow('Response limit',self.predict)
        self.embedding=QLineEdit(self.store.get_setting('embedding_model','bge-m3'));form.addRow('Embedding model',self.embedding)
        def save():
            for key,value in [('chat_model',self.default_model.text().strip()),('temperature',self.temperature.value()),('num_ctx',self.context.value()),('num_predict',self.predict.value()),('embedding_model',self.embedding.text().strip())]:self.store.set_setting(key,value)
            self.changed.emit()
        form.addRow(button('Save AI preferences',save,True))
    def memory(self):
        page,layout,form=self.form('Memory and Privacy','الذاكرة والخصوصية')
        self.history=QCheckBox('Automatically save conversations');self.history.setChecked(self.store.get_setting('save_history','1')=='1');form.addRow(self.history)
        form.addRow(text_label('Chat history is independent from personal memory. Turning this off stops future automatic message saves; existing history is retained. Temporary chats remain session-only.','Muted'))
        self.long_term=QCheckBox('Use long-term AI memory');self.long_term.setChecked(self.store.get_setting('long_term_memory','1')=='1');form.addRow(self.long_term)
        form.addRow(text_label('Turning memory off stops personal-memory retrieval and learning. It never deletes saved memories. Documents and chat history have separate controls.','Muted'))
        self.learning=QCheckBox('Automatic memory learning — opt in');self.learning.setChecked(self.store.get_setting('automatic_memory_learning','0')=='1' and self.store.get_setting('automatic_memory_consent','0')=='1');self.learning.setEnabled(self.long_term.isChecked());form.addRow(self.learning)
        form.addRow(text_label('Optional: extract a small number of durable, non-sensitive preferences locally, without interrupting chat. Conservative filters may miss useful facts; review learned items in Memory Center. Manual Save to memory always remains available.','Muted'))
        self.history.toggled.connect(lambda value:self._toggle('save_history',value))
        self.long_term.toggled.connect(self._long_term)
        self.learning.toggled.connect(self._learning)
        self.offline=QCheckBox('Offline network guard (loopback only)');self.offline.setChecked(self.store.get_setting('offline','1')=='1');self.offline.toggled.connect(lambda value:self._toggle('offline',value));form.addRow(self.offline)
        form.addRow(text_label('The guard blocks external connections from EVO AI Python code. Local Ollama/ComfyUI processes and browser actions run separately; model downloads still require explicit selection.','Muted'))
        form.addRow(button('Encryption and delete all data…',self.privacy_requested.emit))
    def _toggle(self,key,value):self.store.set_setting(key,'1' if value else '0');self.changed.emit()
    def _long_term(self,value):self._toggle('long_term_memory',value);self.learning.setEnabled(value)
    def _learning(self,value):
        if value:
            answer=QMessageBox.question(self,'Enable automatic learning?','EVO AI will automatically save conservatively filtered personal preferences from your own messages using local rules for answer style, language, theme and units. Nothing is sent to a cloud service. This is optional and can be disabled anytime. Enable?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)
            if answer!=QMessageBox.StandardButton.Yes:self.learning.blockSignals(True);self.learning.setChecked(False);self.learning.blockSignals(False);return
            enable_automatic_learning(self.store,explicitly_consented=True)
        else:self.store.set_setting('automatic_memory_learning','0')
        self.changed.emit()
    def storage(self):
        page,layout,form=self.form('Models and Storage','النماذج والتخزين')
        self.model_dir=QLineEdit(self.store.get_setting('model_dir',str(self.store.path.parent/'models')))
        row=QHBoxLayout();row.addWidget(self.model_dir);row.addWidget(button('…',self._choose_model_dir));form.addRow('Managed model folder',row)
        def save():
            from pathlib import Path
            path=Path(self.model_dir.text()).expanduser()
            if not path.is_absolute():QMessageBox.warning(self,'EVO AI','Select an absolute folder.');return
            self.store.set_setting('model_dir',str(path));self.changed.emit();QMessageBox.information(self,'EVO AI','Saved. Restart EVO AI to use this folder. Existing model files have not been moved or deleted. External Ollama services keep their own storage location.')
        form.addRow(button('Use folder after restart',save))
        free=shutil.disk_usage(self.store.path.parent).free/1024**3;form.addRow(text_label(f'{free:.1f} GB '+'available on the profile drive','Muted'))
        form.addRow(text_label('Remove models individually in the model library. Cleanup never deletes model weights or user records without an explicit action.','Muted'))
    def _choose_model_dir(self):
        path=QFileDialog.getExistingDirectory(self,'Model storage')
        if path:self.model_dir.setText(path)
    def advanced(self):
        page,layout,form=self.form('Advanced','متقدم')
        form.addRow('Managed engine compute (restart required)',self.combo([('Automatic GPU/CPU','auto'),('CPU compatibility mode','cpu')],self.store.get_setting('compute_mode','auto'),lambda value:self.store.set_setting('compute_mode',value)))
        form.addRow(text_label('If local inference hangs with a GPU driver, try CPU mode and restart EVO AI. Applies to the bundled runtime; an existing external Ollama service keeps its own configuration.','Muted'))
        self.ollama_url=QLineEdit(self.store.get_setting('ollama_url','http://127.0.0.1:11434'));form.addRow('Ollama',self.ollama_url)
        self.comfy_url=QLineEdit(self.store.get_setting('comfy_url','http://127.0.0.1:8188'));form.addRow('ComfyUI',self.comfy_url)
        def save():
            from backend.ollama import OllamaBackend
            try:
                for widget in (self.ollama_url,self.comfy_url):OllamaBackend(widget.text().strip())
                self.store.set_setting('ollama_url',self.ollama_url.text().strip());self.store.set_setting('comfy_url',self.comfy_url.text().strip());self.changed.emit()
                QMessageBox.information(self,'EVO AI','Local backend settings saved. Restart to change the managed inference endpoint.')
            except Exception as exc:QMessageBox.warning(self,'EVO AI',str(exc))
        form.addRow(button('Save local endpoints',save))
        form.addRow(button('Retry inference engine',self.retry_requested.emit))
        self.diagnostics=QPlainTextEdit(json.dumps({'version':app_version(),'profile':str(self.store.path.parent),'network':'Loopback-only Python guard by default; explicit model pulls use the local daemon.'},indent=2));self.diagnostics.setReadOnly(True);self.diagnostics.setMaximumHeight(240);form.addRow(self.diagnostics)
        form.addRow(button('Check database integrity',self.diagnostic_requested.emit))
        form.addRow(text_label('No conversation text is written to diagnostic logs. Remote backends are not supported. ComfyUI is optional and managed separately.','Muted'))
    def updates(self):
        page,layout,form=self.form('Updates','التحديثات')
        form.addRow(text_label('EVO AI '+app_version(),'Title'))
        form.addRow(button('Check releases…',lambda:UpdateDialog(self.lang,self).exec()))
        automatic=QCheckBox('Automatic updates — unavailable until signed distribution is configured');automatic.setEnabled(False);form.addRow(automatic)
        form.addRow(text_label('This release adds the redesigned workspace, model library and independent memory controls. Update checks are manual; no background internet connection is made.','Muted'))
