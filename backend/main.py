"""EVO AI desktop application entry point."""
from backend.privacy import set_privacy_env
set_privacy_env()
from backend import network_guard
network_guard.enable()

import sys
from PySide6.QtCore import QLockFile,QLocale,Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit, QMessageBox
from backend.data_protection import DataProtection, DataProtectionError
from backend.paths import user_data_dir, bundled_ollama_dir, resource_dir
from backend.runtime_manager import OllamaRuntimeManager
from backend.storage import LocalStore
from ui.main_window import MainWindow
from backend.version import app_version


def _unlock_or_prepare_protection(app, profile):
    protection = DataProtection(profile)
    if protection.archive_path.is_file():
        while True:
            password, ok = QInputDialog.getText(
                None, "EVO AI — Unlock data",
                "Enter the passphrase for your encrypted local data:",
                QLineEdit.EchoMode.Password,
            )
            if not ok:
                return None
            try:
                protection.unlock(password)
                return protection
            except DataProtectionError as exc:
                if "Wrong password" not in str(exc):
                    QMessageBox.critical(None, "EVO AI — Unlock failed", str(exc))
                    return None
                QMessageBox.warning(None, "EVO AI — Unlock failed", str(exc))
    elif protection.interrupted:
        QMessageBox.warning(
            None, "EVO AI — Encryption recovery",
            "The previous session ended before encryption finished. Your personal data is present but currently unencrypted. Set a new passphrase now; you can disable encryption later in Privacy & data.",
        )
        while True:
            password, ok = QInputDialog.getText(
                None, "EVO AI — Resume encryption",
                "Set a new passphrase (at least 12 characters):",
                QLineEdit.EchoMode.Password,
            )
            if not ok:
                return None
            confirmation, confirmed = QInputDialog.getText(
                None, "EVO AI — Confirm passphrase",
                "Re-enter the new passphrase:",
                QLineEdit.EchoMode.Password,
            )
            if not confirmed:
                return None
            try:
                if password != confirmation:
                    raise DataProtectionError("Passphrases do not match.")
                protection.enable(password)
                return protection
            except DataProtectionError as exc:
                QMessageBox.warning(None, "EVO AI — Encryption setup", str(exc))
    return protection


def main():
    QLocale.setDefault(QLocale(QLocale.Language.English,QLocale.Country.UnitedStates))
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_DontUseNativeDialogs,True)
    app = QApplication(sys.argv)
    app.setLayoutDirection(Qt.LayoutDirection.LeftToRight)
    from ui.design import ensure_fonts
    ensure_fonts()
    app.setApplicationName("EVO AI")
    app.setApplicationVersion(app_version())
    app.setOrganizationName("EVO AI")
    app.setWindowIcon(QIcon(str(resource_dir() / "assets" / "evo-ai-icon-512.png")))

    data = user_data_dir()
    data.mkdir(parents=True, exist_ok=True)
    # Keep the lock outside the profile so sealing/deleting data cannot remove
    # it while another process is still using the same SQLite/encrypted files.
    profile_lock = QLockFile(str(data) + '.lock')
    profile_lock.setStaleLockTime(0)
    if not profile_lock.tryLock(0):
        QMessageBox.warning(None, 'EVO AI', 'This EVO AI data folder is already in use. Close the other instance before opening it again.')
        network_guard.disable()
        return 1
    protection = _unlock_or_prepare_protection(app, data)
    if protection is None:
        network_guard.disable()
        return 0

    runtime = None
    window = None
    try:
        store = LocalStore(data / "evo_ai.sqlite3")
        from backend.ollama import configure_local_endpoint
        from urllib.parse import urlparse
        from pathlib import Path
        endpoint=store.get_setting('ollama_url','http://127.0.0.1:11434')
        configure_local_endpoint(endpoint);parsed=urlparse(endpoint)
        runtime=OllamaRuntimeManager(bundled_ollama_dir(),Path(store.get_setting('model_dir',str(data/'models'))),host=parsed.hostname,port=parsed.port or 11434,compute_mode=store.get_setting('compute_mode','auto'))
        window = MainWindow(store, runtime_manager=runtime, data_protection=protection, run_first_run_wizard=True)
        window.show()
        return app.exec()
    finally:
        if runtime:runtime.stop()
        error = protection.finish(delete_all=bool(window and window.delete_all_requested))
        if error:
            QMessageBox.critical(None, "EVO AI — Data protection", error)
        network_guard.disable()
        profile_lock.unlock()


if __name__ == "__main__":
    if '--self-test' in sys.argv:
        import argparse
        from backend.diagnostics import run_self_test
        parser = argparse.ArgumentParser()
        parser.add_argument('--self-test', action='store_true')
        parser.add_argument('--report', required=True)
        args = parser.parse_args()
        raise SystemExit(run_self_test(args.report))
    raise SystemExit(main())
