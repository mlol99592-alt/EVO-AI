"""First-run setup wizard; all scanning and inference remain local."""
from __future__ import annotations

from PySide6.QtCore import QTimer, Qt
from PySide6.QtGui import QPalette,QColor,QPixmap
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QFormLayout, QLabel, QLineEdit, QMessageBox,
    QProgressBar, QPushButton, QVBoxLayout, QWizard, QWizardPage,
)

from backend.hardware import classify


class FirstRunWizard(QWizard):
    def __init__(self, owner, protection, parent=None):
        super().__init__(parent or owner)
        self.owner = owner
        self.protection = protection
        self.lang = 'en'
        self.setWizardStyle(QWizard.WizardStyle.ModernStyle)
        from ui.design import PALETTES
        colors=PALETTES.get(owner.store.get_setting('theme','dark'),PALETTES['dark']);palette=self.palette()
        for role,key in [(QPalette.ColorRole.Window,'bg'),(QPalette.ColorRole.Base,'panel'),(QPalette.ColorRole.WindowText,'text'),(QPalette.ColorRole.Text,'text'),(QPalette.ColorRole.ButtonText,'text'),(QPalette.ColorRole.Button,'surface')]:palette.setColor(role,QColor(colors[key]))
        self.setPalette(palette)
        banner=QPixmap(700,112 if int(owner.store.get_setting('interface_scale','100'))>=125 else 82);banner.fill(QColor(colors['panel']));self.setPixmap(QWizard.WizardPixmap.BannerPixmap,banner)
        self.setWindowTitle("Set up EVO AI")
        self.setMinimumWidth(700)
        self.setOption(QWizard.WizardOption.NoBackButtonOnStartPage, True)
        self.setButtonText(QWizard.WizardButton.CancelButton, "Set up later")
        self.setButtonText(QWizard.WizardButton.NextButton, "Next")
        self.setButtonText(QWizard.WizardButton.BackButton, "Back")
        self.setButtonText(QWizard.WizardButton.FinishButton, "Start using EVO AI")
        self._make_hardware_page()
        self._make_model_page()
        self._make_privacy_page()
        for label in self.findChildren(QLabel):
            label.setWordWrap(True)
        self.timer = QTimer(self)
        self.timer.setInterval(600)
        self.timer.timeout.connect(self._refresh_status)
        self.timer.start()
        self._refresh_status()

    def _text(self, ar, en):
        return en

    def _make_hardware_page(self):
        page = QWizardPage()
        page.setTitle("1 of 3 — Hardware and local engine")
        page.setSubTitle("Hardware is scanned locally. Device details are not sent to a cloud service.")
        layout = QVBoxLayout(page)
        layout.addWidget(QLabel('English interface. Chat in any language supported by your model.'))
        hw = self.owner.hw
        recommendation = self.owner.recommendations.get("chat", {})
        model = recommendation.get("model") or {}
        details = [
            f"OS: {hw.get('os')} ({hw.get('arch')})",
            f"CPU: {hw.get('cpu')} — {hw.get('cpu_cores')} cores",
            f"RAM: {hw.get('ram_gb', 0) or 0:.1f} GB",
            f"GPU: {(hw.get('gpu') or {}).get('name', 'not detected')}",
            f"Tier: {classify(hw)}",
        ]
        details.append(("Recommendation: ") + (model.get("name", "Unavailable")))
        if recommendation.get("reason"):
            details.append(recommendation["reason"])
        hardware_label = QLabel("\n".join(details))
        self.hardware_label=hardware_label
        hardware_label.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
        details=QPushButton('Device details');details.setCheckable(True);details.toggled.connect(hardware_label.setVisible);layout.addWidget(details);hardware_label.hide()
        layout.addWidget(hardware_label)
        self.recommendation_label=QLabel('');self.recommendation_label.setWordWrap(True);layout.addWidget(self.recommendation_label)
        self.engine_label = QLabel(self.owner.connection.text())
        layout.addWidget(self.engine_label)
        retry = QPushButton("Retry local engine check")
        retry.clicked.connect(self.owner.retry_runtime)
        layout.addWidget(retry)
        layout.addWidget(QLabel("If the engine is unavailable, you can finish setup and repair it later."))
        self.addPage(page)

    def _make_model_page(self):
        page = QWizardPage()
        page.setTitle("2 of 3 — Choose a model")
        page.setSubTitle("No download starts automatically. A separate click and confirmation are required.")
        layout = QVBoxLayout(page)
        self._manual_pick=False
        self._last_pick=None
        self.model_combo = QComboBox()
        self.model_combo.activated.connect(lambda *_:setattr(self,'_manual_pick',True))
        candidates = [m for m in self.owner.models if m.get("task") == "chat" and m.get("ollama_tag")]
        for model in candidates:
            self.model_combo.addItem(f"{model['name']} — ~{model.get('size_gb', '?')} GB", model)
        recommended = (self.owner.recommendations.get("chat") or {}).get("model")
        if recommended:
            index = next((i for i in range(self.model_combo.count()) if self.model_combo.itemData(i) == recommended), -1)
            if index >= 0:
                self.model_combo.setCurrentIndex(index)
        layout.addWidget(QLabel("Hardware-based recommendation; actual performance varies."))
        layout.addWidget(self.model_combo)
        self.download_button = QPushButton("Download selected model…")
        self.download_button.clicked.connect(self._download_selected)
        layout.addWidget(self.download_button)
        self.download_status = QLabel("")
        layout.addWidget(self.download_status)
        self.download_progress = QProgressBar()
        self.download_progress.setVisible(False)
        layout.addWidget(self.download_progress)
        layout.addWidget(QLabel("You may skip download and use Model Manager later. Model files can be large."))
        self.addPage(page)

    def _make_privacy_page(self):
        page = QWizardPage()
        page.setTitle("3 of 3 — Storage and privacy")
        page.setSubTitle("The local database is initialized. Review its location and protection options.")
        layout = QVBoxLayout(page)
        from backend.preferences import MemoryPreferences
        preferences=MemoryPreferences.read(self.owner.store)
        self.history_save=QCheckBox('Automatically save conversation history');self.history_save.setChecked(preferences.save_history);layout.addWidget(self.history_save)
        self.personal_memory=QCheckBox('Use long-term personal memory');self.personal_memory.setChecked(preferences.long_term_memory);layout.addWidget(self.personal_memory)
        self.automatic_learning=QCheckBox('I opt in to automatic learning of non-sensitive preferences');self.automatic_learning.setChecked(preferences.automatic_learning);layout.addWidget(self.automatic_learning)
        layout.addWidget(QLabel('History and memory are independent. Learning is optional and off by default; it saves recognized response-style, language and theme preferences without recurring popups. Review or disable it in Settings.'))
        folder_label = QLabel("Data folder:" + "\n" + str(self.protection.profile_dir))
        folder_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        folder_label.setMinimumWidth(0)
        layout.addWidget(folder_label)
        self.encrypt_check = QCheckBox("Encrypt my personal data when the app closes")
        self.encrypt_check.setChecked(self.protection.enabled)
        layout.addWidget(self.encrypt_check)
        self.passphrase = QLineEdit()
        self.passphrase.setEchoMode(QLineEdit.EchoMode.Password)
        self.passphrase_confirm = QLineEdit()
        self.passphrase_confirm.setEchoMode(QLineEdit.EchoMode.Password)
        self.passphrase_label = QLabel("Passphrase (at least 12 characters):")
        self.passphrase_confirm_label = QLabel("Confirm passphrase:")
        layout.addWidget(self.passphrase_label); layout.addWidget(self.passphrase)
        layout.addWidget(self.passphrase_confirm_label); layout.addWidget(self.passphrase_confirm)
        self.encrypt_check.toggled.connect(self._refresh_privacy_fields)
        self._refresh_privacy_fields()
        layout.addWidget(QLabel("When enabled, personal data is decrypted while the app runs and sealed after a clean close. Model files are not encrypted. Keep your passphrase safe."))
        self.addPage(page)

    def _refresh_privacy_fields(self, *_):
        show = self.encrypt_check.isChecked() and not self.protection.enabled
        for widget in (self.passphrase_label, self.passphrase, self.passphrase_confirm_label, self.passphrase_confirm):
            widget.setVisible(show)

    def _download_selected(self):
        model = self.model_combo.currentData()
        if model:
            installed=next((m for m in self.owner.inventory if m['name'].casefold()==model['ollama_tag'].casefold() and not m.get('remote') and 'completion' in m.get('capabilities',[])),None)
            if installed:
                self.owner.use_model(installed['name'])
                self.download_status.setText('Selected for chat.')
            else:self.owner.download_model_entry(dict(model,activate_after=True),parent=self)

    def _refresh_status(self):
        self.engine_label.setText(self.owner.connection.text())
        hw=self.owner.hw;gpu=(hw.get('gpu') or {}).get('name','Not detected')
        recommendation=self.owner.recommendations.get('chat') or {};model=recommendation.get('model') or {}
        self.recommendation_label.setText('Recommended starter: '+model.get('name','Choose a model in the next step')+'\n'+recommendation.get('reason','Actual performance varies by model and workload.'))
        self.hardware_label.setText(f"OS: {hw.get('os')} ({hw.get('arch')})\nCPU: {hw.get('cpu')}\nRAM: {hw.get('ram_gb') or 0:.1f} GB\nGPU: {gpu}\nFree disk: {hw.get('free_disk_gb') or 0:.1f} GB")
        if not self._manual_pick and model and self._last_pick!=model['id']:
            self._last_pick=model['id']
            idx=next((i for i in range(self.model_combo.count()) if self.model_combo.itemData(i)['id']==model['id']),-1)
            if idx>=0:self.model_combo.setCurrentIndex(idx)
        chosen=self.model_combo.currentData() or {}
        local=any(m['name'].casefold()==chosen.get('ollama_tag','').casefold() and 'completion' in m.get('capabilities',[]) and not m.get('remote') for m in self.owner.inventory)
        self.download_button.setText('Use installed model' if local else 'Install and use…')
        self.download_button.setEnabled(not (self.owner.downloader and self.owner.downloader.isRunning()))
        if self.owner.downloader and self.owner.downloader.isRunning():
            self.download_status.setText(getattr(self.owner,'_download_status_message','Downloading selected model…'))
            self.download_progress.setVisible(True)
            self.download_progress.setRange(self.owner.progress.minimum(), self.owner.progress.maximum())
            self.download_progress.setValue(self.owner.progress.value())
        else:
            self.download_status.setText(getattr(self.owner,'_download_status_message','Choose a model or continue without downloading.'))
            self.download_progress.setVisible(False)

    def accept(self):
        try:
            if self.encrypt_check.isChecked() and not self.protection.enabled:
                if self.passphrase.text() != self.passphrase_confirm.text():
                    raise ValueError("Passphrases do not match.")
                self.protection.enable(self.passphrase.text())
            elif not self.encrypt_check.isChecked() and self.protection.enabled:
                answer = QMessageBox.warning(self, self.windowTitle(), "Personal data will remain unencrypted after closing. Continue?", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
                if answer != QMessageBox.StandardButton.Yes:
                    return
                self.protection.disable()
            self.owner.store.set_setting('save_history',int(self.history_save.isChecked()))
            self.owner.store.set_setting('long_term_memory',int(self.personal_memory.isChecked()))
            if self.automatic_learning.isChecked() and self.personal_memory.isChecked():
                from backend.preferences import enable_automatic_learning
                enable_automatic_learning(self.owner.store,explicitly_consented=True)
            else:self.owner.store.set_setting('automatic_memory_learning','0')
            self.owner.store.set_setting("first_run_complete", "1")
            self.owner.store.set_setting("first_run_skipped", "0")
            selected = self.model_combo.currentData()
            if selected and self.owner.model_box.count() and not self.owner.store.get_setting("chat_model", ""):
                tag = selected.get("ollama_tag", "")
                if tag in self.owner.installed_models:
                    self.owner.store.set_setting("chat_model", tag)
                    self.owner.model_box.setCurrentText(tag)
            self.timer.stop()
            super().accept()
        except Exception as exc:
            QMessageBox.warning(self, self.windowTitle(), str(exc))

    def reject(self):
        self.timer.stop()
        self.owner.store.set_setting("first_run_complete", "1")
        self.owner.store.set_setting("first_run_skipped", "1")
        super().reject()
    def _change_language(self,language):
        if language==self.lang:return
        self.lang='en';self.owner.store.set_setting('language',language);self.owner.lang=language
        if hasattr(self.owner,'language_changed'):self.owner.language_changed()
        QTimer.singleShot(0,self._rebuild_pages)
    def _rebuild_pages(self):
        for page_id in self.pageIds():
            old=self.page(page_id);self.removePage(page_id);old.deleteLater()
        self.setWindowTitle('Set up EVO AI')
        for key,ar,en in [(QWizard.WizardButton.NextButton,'التالي','Next'),(QWizard.WizardButton.FinishButton,'ابدأ الاستخدام','Start using EVO AI'),(QWizard.WizardButton.CancelButton,'تهيئة لاحقاً','Set up later')]:self.setButtonText(key,en)
        self._make_hardware_page();self._make_model_page();self._make_privacy_page()
        for label in self.findChildren(QLabel):label.setWordWrap(True)
        self.restart()
