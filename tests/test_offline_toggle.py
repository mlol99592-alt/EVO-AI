from __future__ import annotations

import os
from PySide6.QtWidgets import QApplication
from backend.runtime_manager import RuntimeStatus
from backend.storage import LocalStore
from backend import network_guard
from ui.main_window import MainWindow


class _NoRuntime:
    def ensure_running(self):
        return RuntimeStatus(False, False, "test runtime unavailable")
    def stop(self):
        pass


def test_ui_offline_switch_controls_python_network_guard(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    store = LocalStore(tmp_path / "evo_ai.sqlite3")
    window = MainWindow(store, runtime_manager=_NoRuntime())
    worker = window.runtime_worker
    if worker and worker.isRunning():
        worker.wait(5000)
    app.processEvents()

    assert window.offline is True
    assert network_guard.is_enabled()
    window.toggle_offline()
    assert window.offline is False
    assert not network_guard.is_enabled()
    window.toggle_offline()
    assert window.offline is True
    assert network_guard.is_enabled()

    window.close()
    app.processEvents()
