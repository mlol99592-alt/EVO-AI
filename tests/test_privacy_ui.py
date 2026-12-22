import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from backend.data_protection import DataProtection
from backend.runtime_manager import RuntimeStatus
from backend.storage import LocalStore
from ui.advanced_dialogs import PrivacyDataDialog
from ui.first_run import FirstRunWizard
from ui.main_window import MainWindow


class _NoRuntime:
    def ensure_running(self):
        return RuntimeStatus(False, False, "test runtime unavailable")

    def stop(self):
        pass


def _app():
    return QApplication.instance() or QApplication([])


def test_first_run_wizard_has_hardware_model_privacy_pages_and_skip(tmp_path):
    app = _app()
    profile = tmp_path / "profile"
    store = LocalStore(profile / "evo_ai.sqlite3")
    protection = DataProtection(profile)
    window = MainWindow(store, runtime_manager=_NoRuntime(), data_protection=protection)
    if window.runtime_worker and window.runtime_worker.isRunning():
        window.runtime_worker.wait(5000)
    app.processEvents()
    wizard = FirstRunWizard(window, protection)
    assert len(wizard.pageIds()) == 3
    wizard.reject()
    assert store.get_setting("first_run_complete") == "1"
    assert store.get_setting("first_run_skipped") == "1"
    window.close()
    app.processEvents()


def test_privacy_dialog_shows_protection_and_delete_controls(tmp_path):
    app = _app()
    profile = tmp_path / "profile"
    protection = DataProtection(profile)
    dialog = PrivacyDataDialog(protection, "en")
    assert not dialog.encrypt.isChecked()
    assert dialog.delete_requested is False
    assert dialog.delete_button.isEnabled()
    dialog.reject()
    app.processEvents()


def test_setup_wizard_accepts_encryption_only_with_matching_passphrase(tmp_path):
    app = _app()
    profile = tmp_path / "profile"
    store = LocalStore(profile / "evo_ai.sqlite3")
    protection = DataProtection(profile)
    window = MainWindow(store, runtime_manager=_NoRuntime(), data_protection=protection)
    if window.runtime_worker and window.runtime_worker.isRunning():
        window.runtime_worker.wait(5000)
    app.processEvents()
    wizard = FirstRunWizard(window, protection)
    wizard.show()
    app.processEvents()
    wizard.next()
    wizard.next()
    assert wizard.currentId() == 2
    wizard.encrypt_check.setChecked(True)
    wizard.passphrase.setText("correct horse battery staple")
    wizard.passphrase_confirm.setText("correct horse battery staple")
    wizard.accept()
    assert protection.enabled
    assert protection.marker_path.exists()
    assert store.get_setting("first_run_complete") == "1"
    window.close()
    app.processEvents()
