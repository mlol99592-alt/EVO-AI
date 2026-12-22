"""Native, metadata-driven model discovery cards and installed inventory."""
from __future__ import annotations
import shutil
from PySide6.QtCore import Qt,Signal,QTimer
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLineEdit,QComboBox,QTabBar,QScrollArea,QGridLayout,QFrame,QPushButton,QMessageBox,QProgressBar
from backend.model_registry import CATEGORIES
from backend.hardware import fit_model
from ui.components import text_label,button

class ModelLibraryPage(QWidget):
    install=Signal(object);remove=Signal(str);use=Signal(str);refresh_requested=Signal()
    def __init__(self,store,registry,hardware,lang='en',parent=None):
        super().__init__(parent);self.store=store;self.registry=registry;self.hw=hardware;self.lang='en';self.inventory=[];self.installed=[];self._columns=0
        outer=QVBoxLayout(self);outer.setContentsMargins(28,24,28,24);outer.setSpacing(17)
        head=QHBoxLayout();head.addWidget(text_label('Your local intelligence','Title'),1);head.addWidget(button('Refresh engine',self.refresh_requested.emit));outer.addLayout(head)
        outer.addWidget(text_label('Choose by purpose, capabilities and device fit. Downloads happen only when you choose Install.','Muted'))
        self.tabs=QTabBar();self.tabs.addTab('Discover');self.tabs.addTab('Installed');self.tabs.addTab('Favorites');self.tabs.currentChanged.connect(self.render);outer.addWidget(self.tabs)
        filters=QHBoxLayout();self.search=QLineEdit();self.search.setPlaceholderText('Search models, families or capabilities…');filters.addWidget(self.search,2)
        self.category=QComboBox();self.category.addItem('All categories','')
        for key,(en,ar) in CATEGORIES.items():self.category.addItem(en,key)
        filters.addWidget(self.category);self.sort=QComboBox()
        for en,ar,key in [('Size','الحجم','size'),('Requirements','المتطلبات','requirements'),('Name','الاسم','name'),('Capabilities','القدرات','capability')]:self.sort.addItem(en,key)
        filters.addWidget(self.sort);outer.addLayout(filters)
        self.search.textChanged.connect(self.render);self.category.currentIndexChanged.connect(self.render);self.sort.currentIndexChanged.connect(self.render)
        self.disk=text_label('','Muted');outer.addWidget(self.disk)
        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True);self.content=QWidget();self.grid=QGridLayout(self.content);self.grid.setContentsMargins(0,0,10,12);self.grid.setSpacing(14);self.scroll.setWidget(self.content);outer.addWidget(self.scroll,1)
        self.render()
    def tr(self,en,ar):
        from ui.i18n import text
        return text(en,ar,self.lang)
    def favorites(self):
        with self.store.connect() as db:return [r[0] for r in db.execute('SELECT tag FROM model_favorites')]
    def favorite(self,tag):
        with self.store.connect() as db:
            if db.execute('SELECT 1 FROM model_favorites WHERE tag=?',(tag,)).fetchone():db.execute('DELETE FROM model_favorites WHERE tag=?',(tag,))
            else:db.execute('INSERT INTO model_favorites(tag) VALUES(?)',(tag,))
        self.render()
    def set_inventory(self,inventory):self.inventory=inventory;self.installed=[m['name'] for m in inventory];self.render()
    def resizeEvent(self,event):
        super().resizeEvent(event);columns=2 if self.width()>=850 else 1
        if columns!=self._columns:self._columns=columns;QTimer.singleShot(0,self.render)
    def render(self,*args):
        if not hasattr(self,'grid'):return
        while self.grid.count():
            item=self.grid.takeAt(0)
            if item.widget():item.widget().hide();item.widget().deleteLater()
        for row in range(self.grid.rowCount()):self.grid.setRowStretch(row,0)
        for column in range(2):self.grid.setColumnStretch(column,1 if column<max(1,self._columns) else 0)
        tab=('discover','installed','favorites')[max(0,self.tabs.currentIndex())]
        rows=self.registry.search(self.search.text(),self.category.currentData(),self.sort.currentData(),self.installed,self.favorites(),tab)
        for model in rows:
            inspected=next((entry for entry in self.inventory if self.registry.lookup(entry['name']) is not None and self.registry.lookup(entry['name'])['id']==model['id']),None)
            if inspected:
                model['capabilities']=inspected['capabilities']
                if inspected.get('remote'):model['description']='Remote model refused. Local inference only.';model['categories']=[]
        if tab=='installed':
            known={m.get('ollama_tag') for m in rows}
            for entry in self.inventory:
                if self.registry.lookup(entry['name']) or self.category.currentData():continue
                if self.search.text().casefold() not in entry['name'].casefold():continue
                rows.append(dict(id=entry['name'],name=entry['name'],ollama_tag=entry['name'],backend='ollama',family=(entry.get('details') or {}).get('family','Custom'),capabilities=entry['capabilities'],categories=[],size_gb=entry.get('size',0)/1e9,min_ram_gb=0,min_vram_gb=0,description='Inspected local model. Hardware estimates are unavailable.',limitations='Remote/cloud model' if entry.get('remote') else 'Custom model; review its upstream documentation.',installed=True,favorite=False,evidence=[],license='Unknown'))
        free=shutil.disk_usage(self.store.path.parent).free/1024**3
        self.disk.setText(f'{len(rows)} '+'models'+f'  ·  {free:.1f} GB '+'free')
        columns=max(1,self._columns)
        for index,model in enumerate(rows):self.grid.addWidget(self.card(model),index//columns,index%columns)
        if not rows:self.grid.addWidget(text_label('No matching models. Try another category or search.','Muted'),0,0)
        self.grid.setRowStretch(len(rows)//columns+1,1)
    def card(self,model):
        card=QFrame();card.setObjectName('Card');layout=QVBoxLayout(card);layout.setContentsMargins(20,18,20,18);layout.setSpacing(10)
        top=QHBoxLayout();name=text_label(model['name']);name.setStyleSheet('font-size:18px;font-weight:650');top.addWidget(name,1)
        tag=model.get('ollama_tag') or model['id'];fav=button('Saved' if model.get('favorite') else '+',lambda:self.favorite(tag));fav.setToolTip('Toggle favorite');top.addWidget(fav);layout.addLayout(top)
        layout.addWidget(text_label(model.get('family','')+'  ·  '+model.get('backend','').upper(),'Muted'))
        categories=[self.tr(*CATEGORIES[c]) for c in model.get('categories',[]) if c in CATEGORIES]
        category_label=text_label(' · '.join(categories[:3])+(f' +{len(categories)-3}' if len(categories)>3 else ''),'Muted');category_label.setToolTip(', '.join(categories));layout.addWidget(category_label)
        layout.addWidget(text_label(model.get('description','')))
        requirements=f"~{model.get('size_gb',0):g} GB download"
        if model.get('min_ram_gb'):requirements+=f" · {model['min_ram_gb']} GB RAM"
        if model.get('min_vram_gb'):requirements+=f" · {model['min_vram_gb']} GB VRAM"
        layout.addWidget(text_label(requirements,'Muted'))
        fit=fit_model(model,self.hw) if model.get('min_ram_gb') else None
        suitability=text_label(('Fits estimated memory budget' if fit['fits'] else 'Exceeds estimated memory budget') if fit else 'Hardware requirements unavailable','Muted');suitability.setToolTip(fit['reason'] if fit else 'Review upstream model documentation.');layout.addWidget(suitability)
        actions=QHBoxLayout();info=button('Details',lambda:self.details(model));actions.addWidget(info)
        if model.get('installed'):
            if 'completion' in model.get('capabilities',[]):actions.addWidget(button('Use in chat',lambda:self.use.emit(model['ollama_tag']),True))
            if 'embedding' in model.get('capabilities',[]):actions.addWidget(button('Use for search',lambda:self._embedding(model['ollama_tag']),True))
            actions.addWidget(button('Uninstall',lambda:self.remove.emit(model['ollama_tag'])))
        elif model.get('backend')=='ollama' and model.get('install_supported',True):actions.addWidget(button('Install',lambda:self.install.emit(model),True))
        else:
            unavailable=button('Requires ComfyUI setup');unavailable.setEnabled(False);actions.addWidget(unavailable)
        layout.addLayout(actions);return card
    def _embedding(self,tag):self.store.set_setting('embedding_model',tag);QMessageBox.information(self,'EVO AI','Embedding model selected. Re-index existing documents if their embedding model differs.')
    def details(self,model):
        text='\n\n'.join([model.get('description',''),'Backend: '+model.get('backend','Unknown'),'Capabilities: '+', '.join(model.get('capabilities',[])),f"Estimated download: {model.get('size_gb','?')} GB; RAM: {model.get('min_ram_gb','?')} GB; VRAM: {model.get('min_vram_gb','?')} GB. Estimates vary with quantization and context.",fit_model(model,self.hw)['reason'] if model.get('min_ram_gb') else 'Hardware requirements are not verified.',model.get('limitations',''),'License: '+model.get('license','Unknown'),'Evidence:\n'+'\n'.join(model.get('evidence',[]))])
        QMessageBox.information(self,model['name'],text)
