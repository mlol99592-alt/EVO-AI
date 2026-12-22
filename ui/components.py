"""Reusable native cards, safe Markdown bubbles and syntax-highlighted editors."""
from __future__ import annotations
import re
from PySide6.QtCore import Qt,Signal,QTimer,QUrl
from PySide6.QtGui import QSyntaxHighlighter,QTextCharFormat,QColor,QFont,QTextCursor,QDesktopServices
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,QFrame,QTextBrowser,QPlainTextEdit,QToolButton,QMenu,QApplication,QScrollArea,QSizePolicy,QMessageBox

def text_label(text,object_name='',wrap=True):
    label=QLabel(text);label.setTextFormat(Qt.TextFormat.PlainText);label.setObjectName(object_name);label.setWordWrap(wrap);return label

def button(text,callback=None,primary=False):
    result=QPushButton(text)
    if primary:result.setObjectName('Primary')
    if callback:result.clicked.connect(callback)
    return result

def clear_layout(layout):
    while layout.count():
        item=layout.takeAt(0)
        if item.widget():item.widget().hide();item.widget().deleteLater()
        elif item.layout():clear_layout(item.layout());item.layout().deleteLater()

class CodeHighlighter(QSyntaxHighlighter):
    def highlightBlock(self,text):
        from ui.design import ACTIVE_THEME
        light_colors={'#bca6ff':'#6850cc','#80dce2':'#146f7c','#93cda2':'#2c7441','#8b91ab':'#65708a'}
        rules=[(r'\b(?:class|def|return|if|else|elif|for|while|import|from|as|try|except|with|async|await|yield|raise|pass|True|False|None|function|const|let|var|new|export|interface|public|private|void|int|float|bool|using|namespace|local|end|then|do|not|and|or|in|self)\b','#bca6ff'),
               (r'\b\d+(?:\.\d+)?\b','#80dce2'),(r'"(?:[^"\\]|\\.)*"|\x27(?:[^\x27\\]|\\.)*\x27','#93cda2'),(r'#[^\n]*|//[^\n]*','#8b91ab')]
        for pattern,color in rules:
            if ACTIVE_THEME=='light':color=light_colors[color]
            fmt=QTextCharFormat();fmt.setForeground(QColor(color))
            for match in re.finditer(pattern,text):self.setFormat(match.start(),len(match.group()),fmt)

class CodeEditor(QPlainTextEdit):
    def __init__(self,parent=None):
        super().__init__(parent);self.setObjectName('CodeEditor');font=QFont('Noto Sans Mono',11);font.setStyleHint(QFont.StyleHint.Monospace);self.setFont(font)
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight);self.setTabStopDistance(self.fontMetrics().horizontalAdvance(' ')*4)
        self.highlighter=CodeHighlighter(self.document())
    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Tab:self.insertPlainText('    ');return
        super().keyPressEvent(event)

class SafeMarkdown(QTextBrowser):
    """Do not load a model-supplied image, file or network URL."""
    def __init__(self,text='',parent=None):
        super().__init__(parent);self.setOpenLinks(False);self.setOpenExternalLinks(False)
        self.anchorClicked.connect(self.open_link)
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        option=self.document().defaultTextOption();option.setTextDirection(Qt.LayoutDirection.LayoutDirectionAuto);self.document().setDefaultTextOption(option)
        self.document().setDefaultStyleSheet('p { margin-top:0; margin-bottom:12px; } h1,h2,h3 { margin-top:14px; margin-bottom:8px; } td,th { padding:7px; } a { text-decoration:underline; }')
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);self.setMarkdown(text)
        self.document().contentsChanged.connect(self.fit)
    def fit(self):
        height=min(2200,max(30,int(self.document().size().height()+12)))
        if height!=self.height():self.setFixedHeight(height)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded if height==2200 else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    def loadResource(self,kind,url):return None
    def open_link(self,url):
        if url.scheme() not in ('http','https') or not url.host() or url.userInfo():
            QMessageBox.information(self,'Link not opened','Only HTTP and HTTPS web links without embedded credentials can be opened.');return
        if QMessageBox.question(self,'Open web link',f'Open this link in your browser?\n\n{url.toDisplayString()}\n\nThis uses a network connection outside EVO AI.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.Cancel,QMessageBox.StandardButton.Cancel)==QMessageBox.StandardButton.Yes:QDesktopServices.openUrl(url)
    def resizeEvent(self,event):
        super().resizeEvent(event);self.document().setTextWidth(max(120,self.viewport().width()))
        self.fit()

class MessageBubble(QFrame):
    action=Signal(str,object)
    def __init__(self,message,lang='en',parent=None):
        super().__init__(parent);lang='en';self.message=message;self.lang='en';self._text=message.get('content','')
        self.setObjectName('UserBubble' if message['role']=='user' else 'AssistantBubble')
        self.layout=QVBoxLayout(self);self.layout.setContentsMargins(*( (18,12,18,12) if message['role']=='user' else (4,10,4,14)));self.layout.setSpacing(6)
        row=QHBoxLayout();row.addWidget(text_label(('You') if message['role']=='user' else 'EVO AI','Muted'),1)
        self.menu_button=QToolButton();self.menu_button.setText('···');self.menu_button.setToolTip('Message actions');self.menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu=QMenu(self)
        for key,ar,en in [('copy','نسخ','Copy'),('edit','تعديل','Edit'),('regenerate','إعادة التوليد','Regenerate'),('memory','حفظ في الذاكرة','Save to memory'),('delete','حذف الرسالة','Delete message')]:
            if key=='regenerate' and message['role']!='assistant':continue
            menu.addAction(en,lambda checked=False,k=key:self.invoke(k))
        self.menu_button.setMenu(menu)
        if message['role']=='assistant':row.addWidget(self.menu_button);self.layout.addLayout(row)
        else:
            self.menu_button.hide();self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu);self.customContextMenuRequested.connect(lambda point:menu.exec(self.mapToGlobal(point)));self.setToolTip('Right-click for message actions')
        self.body=QWidget();self.body_layout=QVBoxLayout(self.body);self.body_layout.setContentsMargins(0,0,0,0);self.layout.addWidget(self.body)
        self.render(self._text)
    def invoke(self,key):
        if key=='copy':QApplication.clipboard().setText(self._text)
        else:self.action.emit(key,self.message)
    def render(self,text,streaming=False):
        self._text=text;self.message['content']=text
        if streaming and hasattr(self,'live'):
            self.live.setPlainText(text or 'Generating…');return
        clear_layout(self.body_layout)
        if streaming:
            self.live=SafeMarkdown(parent=self);self.live.setPlainText(text or 'Generating…');self.body_layout.addWidget(self.live);return
        if hasattr(self,'live'):del self.live
        parts=re.split(r'```([^\n`]*)\n([\s\S]*?)(?:```|$)',text)
        for index in range(0,len(parts),3):
            if parts[index].strip():self.body_layout.addWidget(SafeMarkdown(parts[index],self))
            if index+2<len(parts):
                code=parts[index+2].rstrip();row=QHBoxLayout();row.addWidget(text_label(parts[index+1] or 'code','Muted'),1)
                row.addWidget(button('Copy code',lambda checked=False,value=code:QApplication.clipboard().setText(value)))
                self.body_layout.addLayout(row);editor=CodeEditor(self);editor.setProperty('codeBlock',True);editor.setPlainText(code);editor.setReadOnly(True);editor.setFixedHeight(min(380,max(65,(code.count('\n')+2)*editor.fontMetrics().lineSpacing()+28)));self.body_layout.addWidget(editor)
        if not text.strip():self.body_layout.addWidget(text_label('···','Muted'))

class ChatFeed(QScrollArea):
    action=Signal(str,object)
    def __init__(self,parent=None):
        super().__init__(parent);self.setWidgetResizable(True);self.setAlignment(Qt.AlignmentFlag.AlignHCenter|Qt.AlignmentFlag.AlignTop);self.content=QWidget();self.content.setMaximumWidth(880);self.layout=QVBoxLayout(self.content);self.layout.setContentsMargins(8,16,12,20);self.layout.setSpacing(24);self.layout.addStretch();self.setWidget(self.content)
        self.bubbles=[];self.follow=True;self.verticalScrollBar().valueChanged.connect(self._scrolled)
        self.verticalScrollBar().rangeChanged.connect(lambda *_:QTimer.singleShot(0,self._follow_growth))
    def _follow_growth(self):
        if self.follow:self.scroll_bottom()
    def _scrolled(self,value):self.follow=self.verticalScrollBar().maximum()-value<70
    def clear(self):
        for bubble in self.bubbles:self.layout.removeWidget(bubble);bubble.hide();bubble.deleteLater()
        self.bubbles=[]
    def add(self,message,lang='en',prepend=False):
        bubble=MessageBubble(message,lang,self);bubble.action.connect(self.action.emit)
        self.layout.insertWidget(0 if prepend else self.layout.count()-1,bubble)
        if prepend:self.bubbles.insert(0,bubble)
        else:self.bubbles.append(bubble)
        if message['role']=='user':self.layout.setAlignment(bubble,Qt.AlignmentFlag.AlignRight);self.size_user_message(bubble)
        if self.follow and not prepend:QTimer.singleShot(0,self._follow_growth)
        return bubble
    def scroll_bottom(self):self.verticalScrollBar().setValue(self.verticalScrollBar().maximum());self.follow=True
    def size_user_message(self,bubble):
        sample=max(bubble._text.splitlines()[:12] or [''],key=len)[:180]
        width=max(140,min(700,int(self.viewport().width()*.84),bubble.fontMetrics().horizontalAdvance(sample)+42))
        bubble.setFixedWidth(width)
    def resizeEvent(self,event):
        super().resizeEvent(event)
        for bubble in self.bubbles:
            if bubble.message['role']=='user':self.size_user_message(bubble)
