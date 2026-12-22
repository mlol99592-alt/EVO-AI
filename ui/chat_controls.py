"""Small native controls for an English shell and multilingual conversations."""
from PySide6.QtCore import Qt,Signal,QSize,Slot
from PySide6.QtGui import QKeyEvent,QPainter,QPalette,QTextOption
from PySide6.QtWidgets import QPlainTextEdit,QLabel,QComboBox,QStylePainter,QStyleOptionComboBox,QStyle,QStyledItemDelegate

class Composer(QPlainTextEdit):
    submitted=Signal()
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setObjectName('ComposerInput');self.setTabChangesFocus(False)
        self.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        option=self.document().defaultTextOption();option.setTextDirection(Qt.LayoutDirection.LayoutDirectionAuto);self.document().setDefaultTextOption(option)
        self.textChanged.connect(self.fit_height);self.setFixedHeight(48)
    def fit_height(self):
        rows=0;block=self.document().begin()
        while block.isValid() and rows<8:
            rows+=max(1,block.layout().lineCount());block=block.next()
        self.setFixedHeight(min(178,max(48,rows*self.fontMetrics().lineSpacing()+18)))
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded if rows>=8 else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    def resizeEvent(self,event):super().resizeEvent(event);self.fit_height()
    def keyPressEvent(self,event):
        if event.key() in (Qt.Key.Key_Return,Qt.Key.Key_Enter) and not event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
            self.submitted.emit();return
        super().keyPressEvent(event)

class ElidedLabel(QLabel):
    def __init__(self,text='',parent=None):
        self.full_text='';super().__init__('',parent);self.setTextFormat(Qt.TextFormat.PlainText);self.setText(text)
    def setText(self,text):
        self.full_text=str(text);self.setToolTip(self.full_text);self.update_text()
    def update_text(self):super().setText(self.fontMetrics().elidedText(self.full_text,Qt.TextElideMode.ElideRight,max(40,self.width())))
    def resizeEvent(self,event):super().resizeEvent(event);self.update_text()
    def minimumSizeHint(self):return QSize(40,super().minimumSizeHint().height())

class StatusLabel(QLabel):
    @Slot(str)
    def setText(self,value):
        self.setTextFormat(Qt.TextFormat.PlainText)
        if value=='No relevant memory or document sources retrieved.':value=''
        super().setText(value);self.setToolTip(value);self.setVisible(bool(value))

class ModelDelegate(QStyledItemDelegate):
    def initStyleOption(self,option,index):
        super().initStyleOption(option,index)
        info=index.data(Qt.ItemDataRole.UserRole) or {}
        if info:option.text=info.get('label',option.text)+'  ·  '+', '.join(info.get('capabilities',[]))
    def sizeHint(self,option,index):
        size=super().sizeHint(option,index);size.setHeight(max(40,size.height()));return size

class ModelSelector(QComboBox):
    """Friendly rendering while currentText remains the exact backend tag."""
    def __init__(self,parent=None):
        super().__init__(parent);self.setItemDelegate(ModelDelegate(self));self.setObjectName('ModelSelector');self.setMinimumContentsLength(12)
    def paintEvent(self,event):
        option=QStyleOptionComboBox();self.initStyleOption(option);info=self.currentData() or {}
        option.currentText=info.get('label',self.currentText()) if isinstance(info,dict) else self.currentText()
        if not option.currentText:option.currentText='Choose a model'
        painter=QStylePainter(self);painter.drawComplexControl(QStyle.ComplexControl.CC_ComboBox,option);painter.drawControl(QStyle.ControlElement.CE_ComboBoxLabel,option)
