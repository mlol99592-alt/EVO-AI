"""Explicit, browser-based updates for the private development repository.

No credentials are embedded and no installer is downloaded or executed by EVO.
Signed automatic installation remains a separate release milestone.
"""
import json
import re
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QLabel, QPushButton, QVBoxLayout, QMessageBox
from backend.paths import resource_dir
from backend.version import app_version

def release_page() -> str:
    config = json.loads((resource_dir() / 'update-source.json').read_text(encoding='utf-8'))
    repository = config.get('repository', '')
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository):
        raise ValueError('The release repository has not been configured correctly.')
    return 'https://github.com/' + repository + '/releases'

class UpdateDialog(QDialog):
    def __init__(self, lang, parent=None):
        super().__init__(parent)
        ar = False
        self.setWindowTitle('Update EVO AI')
        self.setMinimumWidth(520)
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(('Installed version: ') + app_version()))
        note = QLabel(
            'Updates are currently manual and optional. Open Releases in your browser and sign in if required by the private repository. When a newer installer is available, close EVO AI and install it over this version. Personal data is stored separately. No automatic network checks or silent installation occur. Signed automatic updates are not enabled yet.'
        )
        note.setWordWrap(True)
        layout.addWidget(note)
        button = QPushButton('Open releases page…')
        def open_page():
            try:
                url = release_page()
                question = ('Open GitHub in your browser? This action requires internet access.')
                if QMessageBox.question(self, self.windowTitle(), question) == QMessageBox.StandardButton.Yes:
                    if not QDesktopServices.openUrl(QUrl(url)):
                        raise RuntimeError('The browser could not be opened. Visit ' + url)
            except Exception as exc:
                QMessageBox.warning(self, self.windowTitle(), str(exc))
        button.clicked.connect(open_page)
        layout.addWidget(button)
        close = QPushButton('Close')
        close.clicked.connect(self.accept)
        layout.addWidget(close)
