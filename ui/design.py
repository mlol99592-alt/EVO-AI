"""Shared native widget design tokens. No browser engine or remote assets."""
from __future__ import annotations
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap,QFontDatabase,QFont
from PySide6.QtCore import Qt

PALETTES={
 'dark':dict(bg='#1b1c22',panel='#14151a',surface='#292b34',hover='#31333e',border='#373944',text='#ededf3',muted='#a7a9ba',accent='#b3a3ff',cyan='#79c8d2'),
 'light':dict(bg='#ffffff',panel='#f5f5f8',surface='#eeeef4',hover='#e5e4ee',border='#dedfe8',text='#252631',muted='#626779',accent='#7560d5',cyan='#217e8b'),
}

_fonts_loaded=False
ACTIVE_THEME='dark'
def ensure_fonts():
    global _fonts_loaded
    if _fonts_loaded:return
    from backend.paths import resource_dir
    from PySide6.QtWidgets import QApplication
    folder=resource_dir()/'assets/fonts'
    for filename in ('NotoSans.ttf','NotoSansArabic.ttf','NotoSansMono.ttf','NotoSansCJKsc-Regular.otf'):
        path=folder/filename
        if path.is_file():QFontDatabase.addApplicationFont(str(path))
    font=QFont('Noto Sans',10);font.setFamilies(['Noto Sans','Noto Sans Arabic','Noto Sans CJK SC']);font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias);QApplication.instance().setFont(font)
    _fonts_loaded=True

def stylesheet(theme='dark',scale=100):
    global ACTIVE_THEME
    ACTIVE_THEME=theme
    p=PALETTES.get(theme,PALETTES['dark']);size=round(14*scale/100)
    return f"""
    QWidget {{color:{p['text']};font-family:'Noto Sans','Noto Sans Arabic','Noto Sans CJK SC';font-size:{size}px;}}
    QMainWindow,QDialog,QWizard,QWidget#AppRoot,QWidget#Page,QWidget#MainSurface {{background:{p['bg']};}}
    QFrame#Sidebar {{background:{p['panel']};border:0;border-right:1px solid {p['border']};}}
    QLabel#Brand {{font-size:19px;font-weight:700;letter-spacing:.4px;}}
    QLabel#Title {{font-size:{round(27*scale/100)}px;font-weight:650;}}
    QLabel#ChatTitle {{font-size:{size}px;color:{p['muted']};}}
    QLabel#Section {{font-size:{round(11*scale/100)}px;font-weight:600;color:{p['muted']};padding:10px 8px 4px;}}
    QLabel#Muted,QLabel#Status {{color:{p['muted']};}}
    QLabel#Status {{font-size:{round(11*scale/100)}px;padding:0 24px;}}
    QPushButton,QToolButton {{background:{p['surface']};border:1px solid transparent;border-radius:9px;padding:7px 11px;min-height:18px;}}
    QToolButton {{padding:6px;min-width:20px;}}
    QPushButton:hover,QToolButton:hover {{background:{p['hover']};}}
    QPushButton:focus,QToolButton:focus,QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus {{border:1px solid {p['accent']};}}
    QPushButton:disabled,QToolButton:disabled {{color:{p['muted']};background:transparent;}}
    QPushButton#Primary {{background:{p['accent']};color:{'#191522' if theme=='dark' else '#ffffff'};font-weight:650;}}
    QPushButton#Primary:disabled {{background:{p['surface']};color:{p['muted']};}}
    QPushButton#Nav {{background:transparent;text-align:left;border:0;padding:9px 10px;}}
    QPushButton#Nav:hover,QPushButton#Nav:checked {{background:{p['hover']};}}
    QPushButton#Quiet {{background:transparent;color:{p['muted']};padding:5px 9px;font-size:{round(12*scale/100)}px;}}
    QPushButton#Suggestion {{background:transparent;border:1px solid {p['border']};border-radius:15px;padding:10px 14px;}}
    QFrame#Composer {{background:{p['surface']};border:1px solid {p['border']};border-radius:22px;}}
    QPlainTextEdit#ComposerInput {{background:transparent;border:0;padding:4px 3px;font-size:{round(15*scale/100)}px;}}
    QFrame#AssistantBubble {{background:transparent;border:0;}}
    QFrame#UserBubble {{background:{p['surface']};border:0;border-radius:18px;}}
    QFrame#Card,QFrame#Panel {{background:{p['panel']};border:1px solid {p['border']};border-radius:12px;}}
    QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox,QPlainTextEdit,QTextEdit {{background:{p['panel']};border:1px solid {p['border']};border-radius:9px;padding:8px;selection-background-color:{p['accent']};}}
    QComboBox#ModelSelector {{background:transparent;border-color:transparent;font-weight:600;padding:6px;}}
    QComboBox QAbstractItemView {{background:{p['panel']};selection-background-color:{p['hover']};border:1px solid {p['border']};padding:5px;}}
    QTextBrowser {{background:transparent;border:0;padding:0;font-size:{round(15*scale/100)}px;selection-background-color:{p['accent']};}}
    QPlainTextEdit#CodeEditor {{font-family:'Noto Sans Mono';font-size:{size}px;}}
    QPlainTextEdit[codeBlock='true'] {{background:{p['panel']};border:1px solid {p['border']};padding:12px;}}
    QScrollArea {{background:transparent;border:0;}}
    QScrollArea>QWidget>QWidget {{background:transparent;}}
    QListWidget,QTreeWidget,QTableWidget {{background:{p['panel']};border:1px solid {p['border']};border-radius:10px;outline:0;}}
    QListWidget#ConversationList {{background:transparent;border:0;}}
    QListWidget#ConversationList::item {{padding:6px 9px;border-radius:8px;border:0;}}
    QListWidget::item,QTreeWidget::item {{padding:8px;}}
    QListWidget::item:selected,QTreeWidget::item:selected {{background:{p['hover']};color:{p['text']};}}
    QListWidget::item:hover {{background:{p['hover']};}}
    QHeaderView::section {{background:{p['panel']};color:{p['muted']};border:0;border-bottom:1px solid {p['border']};padding:9px;}}
    QHeaderView {{background:{p['panel']};}}
    QGroupBox {{border:1px solid {p['border']};border-radius:9px;margin-top:10px;padding:8px;}}
    QGroupBox::title {{subcontrol-origin:margin;left:10px;color:{p['muted']};}}
    QGroupBox::indicator {{width:15px;height:15px;background:{p['surface']};border:1px solid {p['border']};border-radius:4px;}}
    QGroupBox::indicator:checked {{background:{p['accent']};border-color:{p['accent']};}}
    QTabWidget::pane {{border:0;}}
    QTabBar::tab {{background:transparent;color:{p['muted']};padding:10px 12px;border-bottom:2px solid transparent;}}
    QTabBar::tab:selected {{color:{p['text']};border-bottom-color:{p['accent']};}}
    QProgressBar {{background:{p['surface']};border:0;border-radius:4px;min-height:7px;text-align:center;}}
    QProgressBar::chunk {{background:{p['accent']};border-radius:4px;}}
    QCheckBox {{spacing:9px;padding:4px;}}
    QCheckBox::indicator {{width:17px;height:17px;border:1px solid {p['border']};border-radius:4px;background:{p['surface']};}}
    QCheckBox::indicator:checked {{background:{p['accent']};border-color:{p['accent']};}}
    QMenu {{background:{p['panel']};border:1px solid {p['border']};padding:6px;}}
    QMenu::item {{padding:8px 22px;border-radius:6px;}}
    QMenu::item:selected {{background:{p['hover']};}}
    QScrollBar:vertical {{background:transparent;width:6px;margin:0;}}
    QScrollBar::handle:vertical {{background:{p['border']};border-radius:3px;min-height:30px;}}
    QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {{height:0;}}
    QScrollBar:horizontal {{background:transparent;height:6px;margin:0;}}
    QScrollBar::handle:horizontal {{background:{p['border']};border-radius:3px;min-width:30px;}}
    QScrollBar::add-line:horizontal,QScrollBar::sub-line:horizontal {{width:0;}}
    QScrollBar::add-page,QScrollBar::sub-page {{background:transparent;}}
    QSplitter::handle {{background:{p['border']};width:1px;}}
    QToolTip {{background:{p['surface']};color:{p['text']};border:1px solid {p['border']};padding:6px;}}
    """

def icon(name,theme='dark'):
    pix=QPixmap(48,48);pix.setDevicePixelRatio(2);pix.fill(Qt.GlobalColor.transparent)
    painter=QPainter(pix);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor(PALETTES.get(theme,PALETTES['dark'])['muted']),1.7,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap,Qt.PenJoinStyle.RoundJoin))
    if name=='sidebar':
        painter.drawRoundedRect(3,4,18,16,3,3);painter.drawLine(9,4,9,20)
    elif name=='send':
        painter.drawLine(12,19,12,5);painter.drawLine(6,11,12,5);painter.drawLine(12,5,18,11)
    elif name=='stop':painter.drawRoundedRect(6,6,12,12,2,2)
    elif name=='attach':
        painter.drawLine(12,5,12,19);painter.drawLine(5,12,19,12)
    elif name=='more':
        for x in (5,12,19):painter.drawEllipse(x-1,11,2,2)
    elif name=='tune':
        for y,x in ((6,8),(12,16),(18,10)):
            painter.drawLine(4,y,20,y);painter.drawEllipse(x-2,y-2,4,4)
    elif name=='pin':
        painter.drawLine(8,4,16,4);painter.drawLine(9,4,9,10);painter.drawLine(15,4,15,10);painter.drawLine(6,13,18,13);painter.drawLine(9,10,6,13);painter.drawLine(15,10,18,13);painter.drawLine(12,13,12,21)
    elif name in ('chat','notes','documents'):
        painter.drawRoundedRect(4,4,16,14,3,3);painter.drawLine(8,9,16,9);painter.drawLine(8,13,14,13)
        if name=='chat':painter.drawLine(7,18,7,21)
    elif name in ('models','projects','images','workspace','tools'):
        for x in (4,14):
            for y in (4,14):painter.drawRoundedRect(x,y,6,6,1,1)
    elif name=='code':
        painter.drawLine(8,6,3,12);painter.drawLine(3,12,8,18);painter.drawLine(16,6,21,12);painter.drawLine(21,12,16,18);painter.drawLine(14,4,10,20)
    elif name=='downloads':
        painter.drawLine(12,3,12,15);painter.drawLine(7,11,12,16);painter.drawLine(12,16,17,11);painter.drawLine(4,19,20,19)
    elif name=='tasks':
        painter.drawRoundedRect(4,3,16,18,3,3);painter.drawLine(7,11,10,14);painter.drawLine(10,14,17,7)
    elif name=='missions':
        painter.drawEllipse(4,4,16,16);painter.drawEllipse(8,8,8,8);painter.drawLine(12,12,21,3)
    elif name in ('memory','settings'):
        painter.drawEllipse(5,5,14,14);painter.drawEllipse(10,10,4,4)
        for x,y,a,b in ((12,2,12,5),(12,19,12,22),(2,12,5,12),(19,12,22,12)):painter.drawLine(x,y,a,b)
    elif name=='roleplay':
        painter.drawEllipse(8,3,8,8);painter.drawArc(4,12,16,14,0,180*16)
    elif name=='history':
        painter.drawEllipse(4,4,16,16);painter.drawLine(12,7,12,12);painter.drawLine(12,12,16,14)
    else:
        painter.drawLine(5,12,19,12);painter.drawLine(12,5,12,19)
    painter.end();return QIcon(pix)
