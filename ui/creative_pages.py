"""Optional real ComfyUI generation and isolated, persistent roleplay characters."""
from __future__ import annotations
import json,random,shutil,uuid
from pathlib import Path
from threading import Event
from PySide6.QtCore import Qt,QUrl
from PySide6.QtGui import QPixmap,QDesktopServices
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QLineEdit,QPlainTextEdit,QComboBox,QSpinBox,QDoubleSpinBox,QLabel,QListWidget,QListWidgetItem,QSplitter,QCheckBox,QFileDialog,QMessageBox,QProgressBar,QDialog
from backend.workspace import Workspace
from backend.comfy import ComfyClient
from ui.components import text_label,button

class ImagePage(QWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.store=owner.store;self.cancel_event=Event();self.busy=False;self.current_image=None;self.client=None
        outer=QVBoxLayout(self);outer.setContentsMargins(28,24,28,24);outer.addWidget(text_label('Image studio','Title'))
        outer.addWidget(text_label('Optional local ComfyUI backend. Supports its standard checkpoint workflow (such as SDXL). Split-loader FLUX and custom workflows are not advertised as configured.','Muted'))
        row=QHBoxLayout();self.endpoint=QLineEdit(self.store.get_setting('comfy_url','http://127.0.0.1:8188'));row.addWidget(self.endpoint,1);row.addWidget(button('Setup guide',self.setup_guide));row.addWidget(button('Detect local backend',self.detect));outer.addLayout(row)
        self.status=text_label('Not configured. Start a local ComfyUI instance, then Detect. EVO AI remains fully usable without it.','Muted');outer.addWidget(self.status)
        self.checkpoint=QComboBox();self.checkpoint.setPlaceholderText('Installed ComfyUI checkpoints');outer.addWidget(self.checkpoint)
        self.prompt=QPlainTextEdit();self.prompt.setPlaceholderText('Describe your image…');self.prompt.setMaximumHeight(105);outer.addWidget(self.prompt)
        self.negative=QLineEdit();self.negative.setPlaceholderText('Negative prompt (optional)');outer.addWidget(self.negative)
        settings=QHBoxLayout();self.width=QComboBox();self.height=QComboBox()
        for widget in (self.width,self.height):
            for value in (512,768,1024):widget.addItem(str(value),value)
            widget.setCurrentText('1024')
        self.steps=QSpinBox();self.steps.setRange(1,100);self.steps.setValue(24);self.cfg=QDoubleSpinBox();self.cfg.setRange(1,20);self.cfg.setValue(7)
        for name,widget in [('W',self.width),('H',self.height),('Steps',self.steps),('CFG',self.cfg)]:settings.addWidget(text_label(name));settings.addWidget(widget)
        outer.addLayout(settings);buttons=QHBoxLayout();self.generate=button('Generate locally',self.start,True);self.generate.setEnabled(False);buttons.addWidget(self.generate);self.cancel_button=button('Cancel this job',self.cancel);self.cancel_button.setEnabled(False);buttons.addWidget(self.cancel_button);buttons.addWidget(button('Save image…',self.save));outer.addLayout(buttons)
        self.progress=QProgressBar();self.progress.hide();outer.addWidget(self.progress);split=QSplitter();self.history=QListWidget();self.history.setMaximumWidth(280);split.addWidget(self.history);self.preview=QLabel('Your generated image appears here');self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter);self.preview.setMinimumSize(300,200);split.addWidget(self.preview);split.setStretchFactor(1,1);outer.addWidget(split,1);self.history.currentItemChanged.connect(self.select)
    def refresh(self):
        with self.store.connect() as db:rows=[dict(r) for r in db.execute('SELECT * FROM generations ORDER BY id DESC LIMIT 200')]
        self.history.clear()
        for row in rows:
            item=QListWidgetItem(row['prompt'][:65]);item.setData(Qt.ItemDataRole.UserRole,row['path']);self.history.addItem(item)
    def setup_guide(self):
        dialog=QDialog(self);dialog.setWindowTitle('Optional local image backend');dialog.resize(650,370);layout=QVBoxLayout(dialog)
        layout.addWidget(text_label('1. Follow the official ComfyUI Portable Windows guide and choose the build for your hardware.\n\n2. Add a licensed standard SD/SDXL checkpoint to ComfyUI/models/checkpoints and start ComfyUI on a loopback address. Custom nodes, cloud nodes and split-loader workflows are not required by EVO.\n\n3. Return here, Detect local backend, choose the checkpoint and Generate. EVO does not install ComfyUI or download image weights automatically.'))
        layout.addWidget(button('Open official setup guide in browser (internet)',lambda:QDesktopServices.openUrl(QUrl('https://docs.comfy.org/installation/comfyui_portable_windows'))));layout.addWidget(button('Close',dialog.accept));dialog.exec()
    def detect(self):
        if self.busy:return
        url=self.endpoint.text().strip()
        def work():
            candidates=list(dict.fromkeys([url,'http://127.0.0.1:8188','http://127.0.0.1:8000']))
            for endpoint in candidates:
                try:
                    client=ComfyClient(endpoint,timeout=2);result=client.discover();return endpoint,result
                except Exception:continue
            raise RuntimeError('No compatible local ComfyUI instance found on the configured endpoint or local ports 8188/8000. Install/run it separately with a compatible checkpoint; no backend or model is downloaded silently.')
        self.owner.run_task(work,self.detected,self.failure)
    def detected(self,result):
        url,info=result;self.endpoint.setText(url);self.store.set_setting('comfy_url',url);self.client=ComfyClient(url);self.checkpoint.clear();self.checkpoint.addItems(info['checkpoints']);self.generate.setEnabled(bool(info['checkpoints']));self.status.setText('Local ComfyUI connected. Choose an installed checkpoint.' if info['checkpoints'] else 'ComfyUI found, but no standard checkpoints are installed.')
    def failure(self,message):self.busy=False;self.progress.hide();self.generate.setEnabled(bool(self.checkpoint.count()));self.cancel_button.setEnabled(False);self.status.setText(message)
    def start(self):
        if self.busy or not self.client or not self.prompt.toPlainText().strip():return
        prompt=self.prompt.toPlainText();settings=dict(checkpoint=self.checkpoint.currentText(),prompt=prompt,negative=self.negative.text(),width=self.width.currentData(),height=self.height.currentData(),steps=self.steps.value(),seed=random.randrange(2**32),cfg=self.cfg.value());client=self.client
        self.cancel_event=Event();self.busy=True;self.generate.setEnabled(False);self.cancel_button.setEnabled(True);self.progress.setRange(0,0);self.progress.show();self.status.setText('Rendering in your local ComfyUI. Progress is indeterminate until the workflow completes.')
        def work():
            graph=client.workflow(**settings);prompt_id=client.submit(graph);self.prompt_id=prompt_id
            images=client.wait(prompt_id,self.cancel_event);folder=self.store.path.parent/'images';folder.mkdir(exist_ok=True);paths=[]
            for descriptor in images[:8]:
                raw=client.image(descriptor)
                if not raw.startswith((b'\x89PNG\r\n\x1a\n',b'\xff\xd8',b'RIFF')):raise ValueError('ComfyUI returned an unsupported image payload.')
                suffix='.png' if raw.startswith(b'\x89PNG') else '.jpg' if raw.startswith(b'\xff\xd8') else '.webp'
                path=folder/(uuid.uuid4().hex+suffix);path.write_bytes(raw);paths.append(str(path))
                with self.store.connect() as db:db.execute('INSERT INTO generations(prompt,path,settings_json) VALUES(?,?,?)',(prompt,str(path),json.dumps(settings)))
            return paths
        self.owner.run_task(work,self.completed,self.failure)
    def completed(self,paths):self.busy=False;self.progress.hide();self.generate.setEnabled(True);self.cancel_button.setEnabled(False);self.status.setText('Saved to local image history.');self.refresh();self.show_image(paths[0])
    def cancel(self):self.cancel_event.set();self.status.setText('Cancelling this job only…')
    def select(self,item,previous=None):
        if item:self.show_image(item.data(Qt.ItemDataRole.UserRole))
    def show_image(self,path):
        pixmap=QPixmap(path)
        if not pixmap.isNull():self.current_image=path;self.preview.setPixmap(pixmap.scaled(max(300,self.preview.width()),max(200,self.preview.height()),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
    def save(self):
        if not self.current_image:return
        suffix=Path(self.current_image).suffix;path,_=QFileDialog.getSaveFileName(self,'Save image','EVO-image'+suffix,f'Image (*{suffix})')
        if path:
            try:shutil.copy2(self.current_image,path)
            except OSError as exc:self.owner.error(str(exc))

class RoleplayPage(QWidget):
    def __init__(self,owner):
        super().__init__();self.owner=owner;self.workspace=Workspace(owner.store);self.rows=[];self.character_id=None
        outer=QVBoxLayout(self);outer.setContentsMargins(28,24,28,24);outer.addWidget(text_label('Roleplay Studio','Title'));outer.addWidget(text_label('Create a character and continue its own conversations. Character memory is off by default and isolated from assistant memory.','Muted'))
        split=QSplitter();left=QWidget();ll=QVBoxLayout(left);self.list=QListWidget();ll.addWidget(self.list);ll.addWidget(button('New character',self.new));ll.addWidget(button('Import character',self.import_));ll.addWidget(button('Export character',self.export));split.addWidget(left)
        right=QWidget();layout=QVBoxLayout(right);form=QFormLayout();layout.addLayout(form);self.fields={}
        for key,en,ar in [('name','Name','الاسم'),('description','Description','الوصف'),('personality','Personality','الشخصية'),('background','Background','الخلفية'),('scenario','Scenario','السيناريو')]:
            widget=QLineEdit() if key=='name' else QPlainTextEdit();widget.setMaximumHeight(75);form.addRow(en,widget);self.fields[key]=widget
        self.portrait=QLineEdit();row=QHBoxLayout();row.addWidget(self.portrait);row.addWidget(button('…',self.choose_portrait));self.portrait_preview=QLabel();self.portrait_preview.setFixedSize(64,64);row.addWidget(self.portrait_preview);self.portrait.textChanged.connect(self.show_portrait);form.addRow('Portrait (optional)',row)
        self.creativity=QDoubleSpinBox();self.creativity.setRange(0,2);self.creativity.setSingleStep(.1);self.creativity.setValue(.8);self.length=QSpinBox();self.length.setRange(64,4096);self.length.setValue(512);form.addRow('Creativity',self.creativity);form.addRow('Response tokens',self.length)
        self.memory=QCheckBox('Use isolated character memory');form.addRow(self.memory)
        actions=QHBoxLayout();actions.addWidget(button('Save character',self.save));actions.addWidget(button('Start / continue conversation',self.start,True));layout.addLayout(actions);split.addWidget(right);split.setStretchFactor(1,1);outer.addWidget(split,1);self.list.currentRowChanged.connect(self.select)
    def refresh(self):
        self.rows=self.workspace.characters();self.list.blockSignals(True);self.list.clear();self.list.addItems([row['name'] for row in self.rows]);self.list.blockSignals(False)
    def new(self):
        self.character_id=None
        for widget in self.fields.values():widget.clear()
        self.portrait.clear();self.memory.setChecked(False)
    def select(self,index):
        if not 0<=index<len(self.rows):return
        row=self.rows[index];self.character_id=row['id']
        for key,widget in self.fields.items():widget.setText(row[key]) if isinstance(widget,QLineEdit) else widget.setPlainText(row[key])
        self.portrait.setText(row['portrait']);self.memory.setChecked(bool(row['use_memory']));self.creativity.setValue(row['creativity']);self.length.setValue(row['response_tokens'])
    def values(self):return {**{key:(widget.text() if isinstance(widget,QLineEdit) else widget.toPlainText()) for key,widget in self.fields.items()},'portrait':self.portrait.text(),'use_memory':self.memory.isChecked(),'creativity':self.creativity.value(),'response_tokens':self.length.value()}
    def show_portrait(self,path):
        self.portrait_preview.clear()
        if not path:return
        from PySide6.QtGui import QImageReader
        reader=QImageReader(path);size=reader.size()
        if not size.isValid() or size.width()*size.height()>16_000_000:return
        reader.setScaledSize(size.scaled(64,64,Qt.AspectRatioMode.KeepAspectRatio));image=reader.read()
        if not image.isNull():self.portrait_preview.setPixmap(QPixmap.fromImage(image))
    def save(self):
        try:self.character_id=self.workspace.save_character(self.values(),self.character_id);self.refresh();return True
        except Exception as exc:self.owner.error(str(exc));return False
    def start(self):
        if self.save():self.owner.start_roleplay(next(row for row in self.workspace.characters() if row['id']==self.character_id))
    def choose_portrait(self):
        path,_=QFileDialog.getOpenFileName(self,'Choose portrait','','Images (*.png *.jpg *.jpeg *.webp)')
        if path and Path(path).stat().st_size<=20_000_000:self.portrait.setText(path)
    def export(self):
        if not self.character_id:return
        path,_=QFileDialog.getSaveFileName(self,'Export character','','JSON (*.json)')
        if path:
            try:self.workspace.export_character(self.character_id,path)
            except Exception as exc:self.owner.error(str(exc))
    def import_(self):
        path,_=QFileDialog.getOpenFileName(self,'Import character','','JSON (*.json)')
        if path:
            try:self.workspace.import_character(path);self.refresh()
            except Exception as exc:self.owner.error(str(exc))
