"""English-only presentation over the existing local application services.

History queries and message reads run off the GUI thread. Request generations
discard stale results; only the selected conversation is rendered.
"""
from __future__ import annotations
import json,re
from PySide6.QtCore import Qt,QTimer,QPropertyAnimation,QEasingCurve,QSize
from PySide6.QtWidgets import QWidget,QFrame,QVBoxLayout,QHBoxLayout,QStackedWidget,QToolButton,QMenu,QLineEdit,QListWidget,QListWidgetItem,QComboBox,QProgressBar,QInputDialog,QMessageBox,QSizePolicy,QAbstractItemView
from backend.preferences import MemoryPreferences
from ui.components import text_label,button,ChatFeed
from ui.chat_controls import Composer,ElidedLabel,ModelSelector,StatusLabel
from ui.design import icon,stylesheet
from ui.workers import MemoryLearningWorker

def descriptive_title(text):
    title=re.sub(r'^\s*(?:#+|[-*>])\s*','',text.strip().splitlines()[0])
    title=re.sub(r'^(?:please\s+)?(?:help me\s+|can you\s+)', '',title,flags=re.I).strip()
    if len(title)>64:
        title=title[:64]
        if ' ' in title[-18:]:title=title.rsplit(' ',1)[0]
        title+='…'
    return title or 'New chat'

class PremiumShell:
    HISTORY_PAGE=60
    def build_shell(self):
        self._metadata={};self._history_rows=[];self._history_offset=0;self._history_request=0;self._chat_request=0
        self._startup_pending=True;self._scroll_positions={};self._loading_chat=False;self._history_more=False
        self._last_chat=int(self.store.get_setting('last_conversation_id','0') or 0)
        try:
            saved=json.loads(self.store.get_setting('last_chat_scroll','{}'))
            if saved:self._scroll_positions[int(saved['cid'])]=(saved['value'],saved['follow'])
        except (ValueError,KeyError,TypeError):pass
        root=QWidget();root.setObjectName('AppRoot');self.setCentralWidget(root)
        outer=QHBoxLayout(root);outer.setContentsMargins(0,0,0,0);outer.setSpacing(0)
        self.sidebar=QFrame();self.sidebar.setObjectName('Sidebar');self.sidebar.setFixedWidth(264)
        side=QVBoxLayout(self.sidebar);side.setContentsMargins(12,18,12,14);side.setSpacing(6)
        brandrow=QHBoxLayout();self.brand=text_label('EVO AI','Brand');brandrow.addWidget(self.brand,1)
        self.collapse=QToolButton();self.collapse.setIcon(icon('sidebar'));self.collapse.setToolTip('Collapse sidebar');self.collapse.clicked.connect(self.toggle_sidebar);brandrow.addWidget(self.collapse);side.addLayout(brandrow)
        self.brand_subtitle=text_label('Private by design','Muted');self.brand_subtitle.hide()
        self.nav_buttons={};self.nav_groups=[]
        def nav(key,label,callback):
            widget=button(label,callback);widget.setObjectName('Nav');widget.setIcon(icon(key));widget.setToolTip(label);widget.setCheckable(key not in ('new','history','tools'))
            side.addWidget(widget);self.nav_buttons[key]=(widget,label,label);return widget
        nav('chat','Chat',lambda:self.navigate('chat'))
        nav('missions','Missions',lambda:self.navigate('missions'))
        nav('workspace','Workspace',lambda:self.navigate('projects'))
        self.new_btn=nav('new','New chat',self.new_conversation)
        nav('history','Search chats',self.focus_history)
        side.addSpacing(6)
        self.history_panel=QWidget();history=QVBoxLayout(self.history_panel);history.setContentsMargins(0,0,0,0);history.setSpacing(6)
        self.history_search=QLineEdit();self.history_search.setPlaceholderText('Search chats…');self.history_search.setClearButtonEnabled(True);self.history_search.hide();history.addWidget(self.history_search)
        self.recent_label=text_label('Recent conversations','Section');history.addWidget(self.recent_label)
        self.chat_list=QListWidget();self.chat_list.setObjectName('ConversationList');self.chat_list.setUniformItemSizes(True);self.chat_list.setTextElideMode(Qt.TextElideMode.ElideRight);self.chat_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);self.chat_list.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel);self.chat_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.chat_list.customContextMenuRequested.connect(self.history_menu);self.chat_list.currentItemChanged.connect(self.select_conversation);self.chat_list.itemClicked.connect(self.select_conversation);history.addWidget(self.chat_list,1)
        self.history_state=text_label('Loading chats…','Muted');history.addWidget(self.history_state)
        self.more_chats=button('Load more chats',lambda:self.refresh_conversations(append=True));self.more_chats.setObjectName('Quiet');self.more_chats.hide();history.addWidget(self.more_chats)
        side.addWidget(self.history_panel,1)
        workspace=nav('tools','Tools',lambda:None);workspace.clicked.disconnect()
        menu=QMenu(self)
        for label,page in [('Model Library','models'),('Memory Center','memory'),('Documents','documents'),('Notes','notes'),('Tasks','tasks'),('Coding assistant','code'),('Roleplay Studio','roleplay'),('Image Generation · optional','images'),('Downloads','downloads')]:menu.addAction(label,lambda checked=False,key=page:self.navigate(key))
        workspace.clicked.connect(lambda:menu.exec(workspace.mapToGlobal(workspace.rect().topRight())))
        nav('settings','Settings',lambda:self.navigate('settings'))
        self.local_pill=text_label('Local workspace','Muted');side.addWidget(self.local_pill);outer.addWidget(self.sidebar)
        content=QWidget();content.setObjectName('MainSurface');area=QVBoxLayout(content);area.setContentsMargins(0,0,0,0);area.setSpacing(0)
        self.stack=QStackedWidget();area.addWidget(self.stack,1);self.status=StatusLabel();self.status.setObjectName('Status');self.status.setWordWrap(False);self.status.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed);self.status.setMinimumHeight(22);self.status.hide();area.addWidget(self.status);outer.addWidget(content,1)
        self._collapsed=False;self.pages['chat']=self.make_chat();self.stack.addWidget(self.pages['chat'])
        self.progress=QProgressBar();self.progress.hide();self.statusBar().hide();self.statusBar().addPermanentWidget(self.progress,1)
        self.history_debounce=QTimer(self);self.history_debounce.setSingleShot(True);self.history_debounce.setInterval(180);self.history_search.textChanged.connect(lambda:self.history_debounce.start());self.history_debounce.timeout.connect(self.refresh_conversations)
        self.rename_btn=button('Rename',self.rename_conversation);self.delete_btn=button('Delete',self.delete_conversation);self.rename_btn.hide();self.delete_btn.hide()

    def make_chat(self):
        page=QWidget();page.setObjectName('Page');layout=QVBoxLayout(page);layout.setContentsMargins(24,16,24,10);layout.setSpacing(8)
        header=QHBoxLayout();self.model_box=ModelSelector();self.model_box.setMinimumWidth(180);self.model_box.setMaximumWidth(300);self.model_box.currentTextChanged.connect(self.model_changed);header.addWidget(self.model_box)
        self.download_btn=QToolButton();self.download_btn.setIcon(icon('models'));self.download_btn.setToolTip('Open Model Library');self.download_btn.clicked.connect(lambda:self.navigate('models'));header.addWidget(self.download_btn)
        self.heading=ElidedLabel('New chat');self.heading.setObjectName('ChatTitle');self.heading.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred);header.addWidget(self.heading,1)
        self.project_box=QComboBox();self.project_box.setMaximumWidth(180);self.project_box.setToolTip('Conversation project');self.project_box.currentIndexChanged.connect(self.project_changed);header.addWidget(self.project_box)
        self.history_toggle=QToolButton();self.history_toggle.setIcon(icon('more'));self.history_toggle.setToolTip('Conversation actions');self.history_toggle.clicked.connect(self.current_chat_menu);header.addWidget(self.history_toggle);layout.addLayout(header)
        self.connection=text_label('Connecting to your local engine…','Muted',False);self.connection.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Fixed);layout.addWidget(self.connection)
        self.older_btn=button('Load earlier messages',self.load_earlier);self.older_btn.setObjectName('Quiet');self.older_btn.hide();layout.addWidget(self.older_btn,0,Qt.AlignmentFlag.AlignHCenter)
        self.welcome=QWidget();welcome=QVBoxLayout(self.welcome);welcome.setContentsMargins(8,0,8,0);welcome.addStretch(2)
        title=text_label('What would you like to explore?','Title');title.setAlignment(Qt.AlignmentFlag.AlignCenter);welcome.addWidget(title)
        subtitle=text_label('A little clarity. A new idea. Your next step.','Muted');subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter);welcome.addWidget(subtitle)
        suggestions=QHBoxLayout();suggestions.addStretch()
        for text in ('Plan a project','Explain an idea','Help me write'):
            item=button(text,lambda checked=False,value=text:self.fill_prompt(value));item.setObjectName('Suggestion');suggestions.addWidget(item)
        suggestions.addStretch();welcome.addSpacing(18);welcome.addLayout(suggestions);welcome.addStretch(3);layout.addWidget(self.welcome,1)
        self.feed=ChatFeed();self.feed.action.connect(self.message_action);self.feed.hide();layout.addWidget(self.feed,1)
        holder=QHBoxLayout();holder.addStretch();self.composer_frame=QFrame();self.composer_frame.setObjectName('Composer');self.composer_frame.setMaximumWidth(880)
        composer=QVBoxLayout(self.composer_frame);composer.setContentsMargins(14,8,12,10);composer.setSpacing(4);self.input=Composer();self.input.setPlaceholderText('Message EVO AI');self.input.submitted.connect(self.send_message);composer.addWidget(self.input)
        controls=QHBoxLayout();self.attach_btn=QToolButton();self.attach_btn.setIcon(icon('attach'));self.attach_btn.setToolTip('Attach an image');self.attach_btn.clicked.connect(self.attach_image);self.attach_btn.hide();controls.addWidget(self.attach_btn)
        self.system_btn=QToolButton();self.system_btn.setIcon(icon('tune'));self.system_btn.setToolTip('Conversation instructions');self.system_btn.clicked.connect(self.edit_system_prompt);controls.addWidget(self.system_btn)
        self.history_hint=text_label('','Muted');self.history_hint.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred);controls.addWidget(self.history_hint,1)
        self.stop_btn=button('Stop',self.stop_generation);self.stop_btn.setIcon(icon('stop'));self.stop_btn.hide();controls.addWidget(self.stop_btn)
        self.send_btn=button('Send',self.send_message,True);self.send_btn.setIcon(icon('send'));self.send_btn.setToolTip('Send message · Enter');self.send_btn.setEnabled(False);controls.addWidget(self.send_btn);composer.addLayout(controls)
        holder.addWidget(self.composer_frame,1);holder.addStretch();layout.addLayout(holder)
        self.input.textChanged.connect(self.update_composer);return page

    def model_changed(self,tag):
        if tag:self.store.set_setting('chat_model',tag)
        selected=next((entry for entry in self.inventory if entry['name']==tag),{})
        self.attach_btn.setVisible('vision' in selected.get('capabilities',[]));self.update_composer()
    def make_downloads(self):
        page=super().make_downloads();self.statusBar().removeWidget(self.progress);page.layout().insertWidget(2,self.progress);return page
    def models_loaded(self,models):
        super().models_loaded(models)
        labels={'completion':'Chat','embedding':'Embeddings','vision':'Vision','thinking':'Reasoning','tools':'Tools'}
        for index in range(self.model_box.count()):
            tag=self.model_box.itemText(index);entry=next((row for row in self.inventory if row['name']==tag),{});catalog=entry.get('catalog') or self.registry.lookup(tag) or {}
            caps=[labels.get(cap,cap.title()) for cap in entry.get('capabilities',[])];info={'label':catalog.get('name',tag),'capabilities':caps}
            self.model_box.setItemData(index,info);self.model_box.setItemData(index,tag+'\n'+', '.join(caps),Qt.ItemDataRole.ToolTipRole)
        self.model_changed(self.model_box.currentText());self.model_box.update()
    def update_composer(self):
        if not hasattr(self,'send_btn'):return
        running=self.worker_running();mission=bool(self.mission_worker and self.mission_worker.isRunning());self.send_btn.setEnabled(bool(self.input.toPlainText().strip()) and not running and not mission and not self._loading_chat)
        self.send_btn.setVisible(not running);self.stop_btn.setVisible(running);self.stop_btn.setEnabled(running)
    def _set_chat_controls(self,enabled):
        self.model_box.setEnabled(enabled);self.update_composer()
    def _thread_finished(self,worker):
        super()._thread_finished(worker)
        if not self._close_pending:self.update_composer()
    def apply_appearance(self):
        self.lang='en';super().apply_appearance();self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        self.history_hint.setText('Enter to send · Shift+Enter for a new line' if MemoryPreferences.read(self.store).save_history else 'Temporary messages · history saving is off')
    def language_changed(self):self.lang='en';self.apply_appearance()
    def refresh_projects(self):
        super().refresh_projects();self.project_box.setVisible(self.project_box.count()>1)
    def project_changed(self):
        if self.active_id in self._metadata and not self._loading_chat:
            scope=self.project_box.currentData() or '';self._metadata[self.active_id]['project']=scope
            if self.active_id>0:self.store.move_conversation(self.active_id,scope)
            self.refresh_conversations()
    def toggle_sidebar(self):
        self._collapsed=not self._collapsed;end=76 if self._collapsed else 264;self.sidebar.setMinimumWidth(76);self.sidebar.setMaximumWidth(max(end,self.sidebar.width()))
        self._sidebar_animation=QPropertyAnimation(self.sidebar,b'maximumWidth',self);self._sidebar_animation.setDuration(140);self._sidebar_animation.setStartValue(self.sidebar.width());self._sidebar_animation.setEndValue(end);self._sidebar_animation.setEasingCurve(QEasingCurve.Type.OutCubic);self._sidebar_animation.finished.connect(lambda:self.sidebar.setFixedWidth(end));self._sidebar_animation.start()
        self.brand.setVisible(not self._collapsed);self.history_panel.setVisible(not self._collapsed);self.local_pill.setVisible(not self._collapsed)
        self.collapse.setToolTip('Expand sidebar' if self._collapsed else 'Collapse sidebar')
        for widget,en,_ in self.nav_buttons.values():widget.setText('' if self._collapsed else en)
    def focus_history(self):
        if self._collapsed:self.toggle_sidebar()
        self.history_search.show();self.history_search.setFocus();self.history_search.selectAll()
    def navigate(self,name):
        if name=='history':self.focus_history();return
        if getattr(self,'current_page',None)!=name:self.status.clear();self.status.hide()
        super().navigate(name)
        self.nav_buttons['workspace'][0].setChecked(name=='projects')
        self.nav_buttons['tools'][0].setProperty('active',name in ('models','memory','documents','notes','tasks','code','roleplay','images','downloads'))
        from PySide6.QtWidgets import QTableWidget
        for table in self.pages.get(name,self.pages['chat']).findChildren(QTableWidget):table.setShowGrid(False);table.verticalHeader().hide();table.verticalHeader().setDefaultSectionSize(42)

    def refresh_conversations(self,select_id=None,*,append=False):
        self._history_request+=1;request=self._history_request;query=self.history_search.text();kind=None;character=None
        offset=self._history_offset if append else 0;self.history_state.setText('Searching…' if query else 'Loading chats…');self.history_state.show()
        def loaded(rows):
            if request!=self._history_request:return
            self._history_rows=(self._history_rows+rows) if append else rows;self._history_offset=offset+len(rows);self._history_more=len(rows)==self.HISTORY_PAGE
            for row in rows:self._metadata[row['id']]={**self._metadata.get(row['id'],{}),**row}
            self.render_history();self.history_state.setVisible(self.chat_list.count()==0);self.history_state.setText('No matching chats' if query else 'Your conversations will appear here')
            if self._startup_pending:
                self._startup_pending=False;cid=self._last_chat or (rows[0]['id'] if rows else None)
                if cid:self.open_conversation(cid,navigate=False)
        self.run_task(lambda:self.store.conversation_page(query,kind,character,limit=self.HISTORY_PAGE,offset=offset),loaded)
    def render_history(self):
        value=self.chat_list.verticalScrollBar().value();self.chat_list.blockSignals(True);self.chat_list.clear();rows=list(self._history_rows);query=self.history_search.text().casefold()
        temporary=[row for row in self.sessions.temporary.values() if query in row['title'].casefold() or any(query in message['content'].casefold() for message in self.sessions.items.get(row['id'],[]))]
        rows=temporary+rows
        current=self._metadata.get(self.active_id)
        if current and not query and current['id'] not in {row['id'] for row in rows}:rows.insert(0,current)
        for row in rows:
            item=QListWidgetItem(row['title']);item.setData(Qt.ItemDataRole.UserRole,row['id']);item.setToolTip(row['title']+('\nPinned' if row.get('pinned') else ''));item.setSizeHint(QSize(100,38))
            if row.get('pinned'):item.setIcon(icon('pin'))
            elif row.get('kind')=='roleplay':item.setIcon(icon('roleplay'))
            self.chat_list.addItem(item)
            if row['id']==self.active_id:self.chat_list.setCurrentItem(item)
        self.chat_list.blockSignals(False);self.chat_list.verticalScrollBar().setValue(value);self.more_chats.setVisible(self._history_more)
    def conversation(self):return self._metadata.get(self.active_id,self.sessions.temporary.get(self.active_id,{}))
    def new_conversation(self):
        self.remember_scroll();self._startup_pending=False;self._chat_request+=1;self._loading_chat=False;self._stream_bubble=None
        scope=self.project_box.currentData() or '';self.active_kind='chat';self.active_character=None;self.active_id=self.sessions.create('New chat',scope)
        self._metadata[self.active_id]=dict(id=self.active_id,title='New chat',project=scope,kind='chat',character_id=None,pinned=0,auto_title=1,system_prompt='')
        if self.active_id>0:self.store.set_setting('last_conversation_id',self.active_id)
        if self.active_id<0:
            self.sessions.temporary[self.active_id].update(self._metadata[self.active_id]);self._metadata[self.active_id]=self.sessions.temporary[self.active_id]
        self.render_conversation();self.refresh_conversations();self.navigate('chat');self.input.setFocus()
    def select_conversation(self,item,previous=None):
        if item:
            cid=item.data(Qt.ItemDataRole.UserRole)
            if cid==self.active_id:
                if getattr(self,'current_page',None)!='chat':self.navigate('chat')
                return
            self.open_conversation(cid)
    def open_conversation(self,cid,navigate=True):
        if cid is None:return
        self.remember_scroll();self._startup_pending=False;self._chat_request+=1;request=self._chat_request;self._stream_bubble=None;self._loading_chat=True;self.active_id=cid
        if navigate:self.navigate('chat')
        self.heading.setText(self._metadata.get(cid,{}).get('title','Loading chat…'));self.update_composer()
        cached=self.sessions.items.get(cid)
        if cached is not None and cid in self._metadata:self._loaded_conversation(request,cid,self._metadata[cid],cached);return
        self.feed.hide();self.welcome.hide();self.older_btn.hide()
        def load():
            meta=self.store.conversation(cid);messages=self.store.message_page(cid,limit=100) if meta else []
            if meta and meta.get('kind')=='roleplay':meta['_character']=next((row for row in self.workspace.characters() if row['id']==meta['character_id']),None)
            for row in messages:row['attachments']=json.loads(row.get('images_json','[]'))
            return meta,messages
        revision=len(cached or [])
        def loaded(result):
            meta,messages=result
            if len(self.sessions.items.get(cid,[]))!=revision:messages=self.sessions.items[cid]
            self._loaded_conversation(request,cid,meta,messages)
        self.run_task(load,loaded)
    def _loaded_conversation(self,request,cid,meta,messages):
        if request!=self._chat_request or self._close_pending:return
        self._loading_chat=False
        if not meta:self.active_id=None;self.feed.clear();self.feed.hide();self.welcome.show();self.update_composer();return
        self._metadata[cid]=meta;self.sessions.items[cid]=messages;self.active_kind=meta.get('kind','chat')
        self.active_character=meta.get('_character') if self.active_kind=='roleplay' else None
        if cid>0:self.store.set_setting('last_conversation_id',cid)
        self.render_conversation();self.render_history();self.update_composer();self.prune_chat_cache()
    def prune_chat_cache(self):
        inflight=self._request_context[0] if self.worker_running() and self._request_context else None
        for cid in list(self.sessions.items):
            if len(self.sessions.items)<=8:break
            if cid>0 and cid not in (self.active_id,inflight) and all(row['id']>0 for row in self.sessions.items[cid]):self.sessions.items.pop(cid)
    def remember_scroll(self):
        if self.active_id is None or self._loading_chat:return
        bar=self.feed.verticalScrollBar();self._scroll_positions[self.active_id]=(bar.value(),self.feed.follow)
    def render_conversation(self):
        messages=self.sessions.items.get(self.active_id,[]);self.feed.clear();self.feed.follow=True
        for row in messages[-40:]:self.feed.add(dict(row),'en')
        running=self.worker_running() and not getattr(self,'_response_done',False) and self._request_context and self._request_context[0]==self.active_id
        if running:
            self._stream_bubble=self.feed.add({'id':None,'role':'assistant','content':self._stream_text},'en');self._stream_bubble.render(self._stream_text,streaming=True)
        self.feed.setVisible(bool(messages) or bool(running));self.welcome.setVisible(not messages and not running);self.heading.setText(self.conversation().get('title','New chat'))
        self.history_toggle.setVisible(bool(self.conversation()))
        self.older_btn.setVisible(len(messages)>40);self.project_box.blockSignals(True);self.project_box.setCurrentIndex(max(0,self.project_box.findData(self.conversation().get('project',''))));self.project_box.blockSignals(False)
        position=self._scroll_positions.get(self.active_id)
        if position:
            self.feed.follow=position[1]
            QTimer.singleShot(0,lambda:self.feed.scroll_bottom() if position[1] else self.feed.verticalScrollBar().setValue(position[0]))
        else:QTimer.singleShot(0,self.feed.scroll_bottom)
        self.update_composer()
    def load_earlier(self):
        if not self.feed.bubbles or not self.active_id or self.active_id<0:return
        cid=self.active_id;request=self._chat_request;oldest=next((bubble.message['id'] for bubble in self.feed.bubbles if (bubble.message['id'] or 0)>0),None)
        if oldest is None:return
        self.older_btn.setEnabled(False)
        def loaded(rows):
            self.older_btn.setEnabled(True)
            if request!=self._chat_request:return
            bar=self.feed.verticalScrollBar();maximum=bar.maximum();value=bar.value();self.feed.follow=False
            for row in reversed(rows):self.feed.add(dict(row),'en',prepend=True)
            QTimer.singleShot(30,lambda:bar.setValue(value+bar.maximum()-maximum));self.older_btn.setVisible(len(rows)==40)
        self.run_task(lambda:self.store.message_page(cid,before_id=oldest,limit=40),loaded)

    def send_message(self):
        if self._loading_chat or self.worker_running():return
        if self.mission_worker and self.mission_worker.isRunning():self.status.setText('Pause the active mission before starting chat inference.');self.status.show();return
        text=self.input.toPlainText().strip()
        if not text:return
        if not self.model_box.currentText():self.navigate('models');self.status.setText('Choose an installed chat model first.');return
        if self.active_id is None:self.new_conversation()
        cid=self.active_id;meta=self.conversation();self.sessions.append(cid,'user',text,self.pending_images);self.pending_images=[];self.input.clear()
        if meta.get('auto_title'):
            title=descriptive_title(text);meta['title']=title;meta['auto_title']=0
            if cid>0:
                if MemoryPreferences.read(self.store).save_history:self.store.auto_title(cid,title)
            else:self.sessions.temporary[cid]['title']=title
        self._scroll_positions.pop(cid,None);self.render_conversation();self.refresh_conversations();self.begin_response()
    def flush_stream(self):
        if self.stack.currentWidget() is not self.pages['chat']:return
        if self._stream_bubble and self._request_context and self._request_context[0]==self.active_id:
            if self._stream_bubble._text!=self._stream_text:self._stream_bubble.render(self._stream_text,streaming=True)
            if self.feed.follow:QTimer.singleShot(0,self.feed._follow_growth)
    def begin_response(self,regenerate_target=None):
        self._response_done=False;super().begin_response(regenerate_target)
    def chat_done(self,text):
        self.stream_timer.stop();self._response_done=True;cid,user_text,scope,roleplay,use_memory=self._request_context
        if self._regenerate_target and text:self.sessions.edit(cid,self._regenerate_target['id'],text)
        elif text:self.sessions.append(cid,'assistant',text)
        self._stream_bubble=None;self._regenerate_target=None
        if cid==self.active_id:self.remember_scroll();self.render_conversation()
        self._set_chat_controls(True);self.refresh_conversations()
        if not self._close_pending and text and MemoryPreferences.read(self.store).automatic_learning and use_memory:
            learner=MemoryLearningWorker(self.store,self.worker.model,user_text,cid if cid>0 else None,scope);self._proposal_workers.append(learner);self.retain_worker(learner);learner.failed.connect(self.status.setText);learner.start()
    def chat_failed(self,message):
        self._response_done=True
        if self._request_context and self._request_context[0]!=self.active_id:self._stream_bubble=None
        super().chat_failed(message);self.update_composer()
    def current_chat_menu(self):self.show_chat_menu(self.active_id,self.history_toggle.mapToGlobal(self.history_toggle.rect().bottomRight()))
    def history_menu(self,position):
        item=self.chat_list.itemAt(position)
        if item:self.show_chat_menu(item.data(Qt.ItemDataRole.UserRole),self.chat_list.viewport().mapToGlobal(position))
    def show_chat_menu(self,cid,position):
        meta=self._metadata.get(cid,self.sessions.temporary.get(cid,{}))
        if not meta:return
        menu=QMenu(self);menu.addAction('Rename',lambda:self.rename_chat(cid));menu.addAction('Unpin' if meta.get('pinned') else 'Pin',lambda:self.pin_chat(cid))
        projects=menu.addMenu('Move to project');projects.addAction('Personal',lambda:self.move_chat(cid,''))
        for row in self.workspace.projects():projects.addAction(row['name'],lambda checked=False,name=row['name']:self.move_chat(cid,name))
        menu.addSeparator();menu.addAction('Conversation instructions',lambda:self.edit_chat_instructions(cid));menu.addAction('Delete chat',lambda:self.delete_chat(cid));menu.exec(position)
    def rename_conversation(self):self.rename_chat(self.active_id)
    def rename_chat(self,cid):
        meta=self._metadata.get(cid,self.sessions.temporary.get(cid,{}))
        if not meta:return
        title,ok=QInputDialog.getText(self,'Rename chat','Chat title',text=meta['title'])
        if not ok or not title.strip():return
        title=title.strip()[:100];meta.update(title=title,auto_title=0)
        if cid>0:self.store.rename_conversation(cid,title)
        else:self.sessions.temporary[cid].update(title=title,auto_title=0)
        if cid==self.active_id:self.heading.setText(title)
        self.refresh_conversations()
    def pin_chat(self,cid):
        meta=self._metadata.get(cid,self.sessions.temporary.get(cid,{}));meta['pinned']=not meta.get('pinned')
        if cid>0:self.store.pin_conversation(cid,meta['pinned'])
        self.refresh_conversations()
    def move_chat(self,cid,project):
        meta=self._metadata.get(cid,self.sessions.temporary.get(cid,{}));meta['project']=project
        if cid>0:self.store.move_conversation(cid,project)
        if cid==self.active_id:self.render_conversation()
        self.refresh_conversations()
    def delete_conversation(self):self.delete_chat(self.active_id)
    def delete_chat(self,cid):
        if cid is None:return
        if self.worker_running() and self._request_context and self._request_context[0]==cid:self.status.setText('Stop generation before deleting this chat.');return
        if QMessageBox.question(self,'Delete chat','Delete this chat and its messages? This cannot be undone.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)!=QMessageBox.StandardButton.Yes:return
        self._chat_request+=1
        if cid>0:self.store.delete_conversation(cid)
        else:self.sessions.temporary.pop(cid,None)
        self.sessions.items.pop(cid,None);self._metadata.pop(cid,None);self._scroll_positions.pop(cid,None)
        if cid==self.active_id:self.active_id=None;self._loading_chat=False;self.render_conversation()
        self.refresh_conversations()
    def message_action(self,action,message):
        if action=='edit' and message['role']=='user' and not self.worker_running():
            value,ok=QInputDialog.getMultiLineText(self,'Edit and resend','Edit your message',message['content'])
            if ok and value.strip():
                self.sessions.edit(self.active_id,message['id'],value);self._scroll_positions.pop(self.active_id,None);self.render_conversation();self.resend_from(message['id'])
            return
        super().message_action(action,message)
    def resend_from(self,message_id):
        # Keep later records intact; regenerate a response from the edited prefix.
        messages=self.sessions.messages(self.active_id)
        if not any(row['id']==message_id for row in messages):
            cid=self.active_id
            def lookup():
                with self.store.connect() as db:
                    row=db.execute("SELECT * FROM messages WHERE conversation_id=? AND id>? AND role='assistant' ORDER BY id LIMIT 1",(cid,message_id)).fetchone()
                    return dict(row) if row else None
            self.run_task(lookup,lambda row:self.begin_response(row) if row and cid==self.active_id else None);return
        index=next(i for i,row in enumerate(messages) if row['id']==message_id)
        following=next((row for row in messages[index+1:] if row['role']=='assistant'),None)
        if following:self.begin_response(dict(following))
        else:self.begin_response()
    def edit_system_prompt(self):
        if self.active_id is None:self.new_conversation()
        self.edit_chat_instructions(self.active_id)
    def edit_chat_instructions(self,cid):
        meta=self._metadata.get(cid,self.sessions.temporary.get(cid,{}));value,ok=QInputDialog.getMultiLineText(self,'Conversation instructions','Instructions for this chat',meta.get('system_prompt',''))
        if ok:
            meta['system_prompt']=value
            if cid>0:
                with self.store.connect() as db:db.execute('UPDATE conversations SET system_prompt=? WHERE id=?',(value,cid))
            else:self.sessions.temporary[cid]['system_prompt']=value
    def download_progress(self,status,completed,total):
        self._download_status_message=status;super().download_progress(status,completed,total)
    def download_done(self,tag):
        self._download_status_message=tag+' installed';super().download_done(tag)
    def download_failed(self,message):
        self._download_status_message=message;super().download_failed(message)
    def start_roleplay(self,character):
        self.remember_scroll();self.active_kind='roleplay';self.active_character=character;self._startup_pending=False
        def loaded(rows):
            cid=rows[0]['id'] if rows else self.sessions.create(character['name'],kind='roleplay',character_id=character['id'])
            self.open_conversation(cid);self.refresh_conversations()
        self.run_task(lambda:self.store.conversation_page(kind='roleplay',character_id=character['id'],limit=1),loaded)
    def closeEvent(self,event):
        self.remember_scroll()
        if self.active_id and self.active_id>0 and self.active_id in self._scroll_positions:
            value,follow=self._scroll_positions[self.active_id];self.store.set_setting('last_chat_scroll',json.dumps(dict(cid=self.active_id,value=value,follow=follow)))
        super().closeEvent(event)
