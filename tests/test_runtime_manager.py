from __future__ import annotations

from pathlib import Path

from backend.paths import model_catalog_path, resource_dir, user_data_dir
from backend.runtime_manager import OllamaRuntimeManager


class _FakeProcess:
    def __init__(self, **kwargs):
        self.kwargs = kwargs
        self.returncode = None
        self.terminated = False
    def poll(self):
        return self.returncode
    def terminate(self):
        self.terminated = True
        self.returncode = 0
    def wait(self, timeout=None):
        return self.returncode
    def kill(self):
        self.returncode = -9


def test_resources_are_project_resources(monkeypatch):
    monkeypatch.delenv("EVO_AI_DATA_DIR", raising=False)
    assert resource_dir().name == "EVO-AI"
    assert model_catalog_path().is_file()


def test_user_data_uses_per_user_windows_location(monkeypatch, tmp_path):
    monkeypatch.setattr("backend.paths.sys.platform", "win32")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.delenv("EVO_AI_DATA_DIR", raising=False)
    assert user_data_dir() == tmp_path / "Local" / "EVO AI"


def test_user_data_override_is_explicit_and_expandable(monkeypatch, tmp_path):
    destination = tmp_path / "custom-data"
    monkeypatch.setenv("EVO_AI_DATA_DIR", str(destination))
    assert user_data_dir() == destination.resolve()


def test_existing_ollama_is_used_without_starting_or_stopping_it(tmp_path):
    starts = []
    class ExistingAPI:
        def __init__(self, **kwargs): pass
        def list_models(self): return ["local-model"]
    manager = OllamaRuntimeManager(tmp_path / "runtime", tmp_path / "models", api_factory=ExistingAPI, process_factory=lambda **kwargs: starts.append(kwargs), platform_name="win32")
    result = manager.ensure_running()
    assert result.available and not result.managed
    assert starts == []
    manager.stop()
    assert manager.process is None


def test_managed_runtime_is_loopback_only_and_stops_its_child(tmp_path):
    runtime = tmp_path / "runtime"
    runtime.mkdir()
    (runtime / "ollama.exe").write_bytes(b"test placeholder")
    process_holder = []
    class API:
        def __init__(self, **kwargs): pass
        def list_models(self):
            if not process_holder:
                raise OSError("not running yet")
            return []
    def spawn(**kwargs):
        process = _FakeProcess(**kwargs)
        process_holder.append(process)
        return process
    manager = OllamaRuntimeManager(runtime, tmp_path / "models", api_factory=API, process_factory=spawn, platform_name="win32", startup_timeout=0.5)
    manager._port_is_in_use = lambda: False
    result = manager.ensure_running()
    assert result.available and result.managed
    process = process_holder[0]
    env = process.kwargs["env"]
    assert env["OLLAMA_HOST"] == "127.0.0.1:11434"
    assert env["OLLAMA_MODELS"] == str((tmp_path / "models").resolve())
    assert env["OLLAMA_NO_CLOUD"] == "1"
    assert process.kwargs["args"] == [str(runtime / "ollama.exe"), "serve"]
    manager.stop()
    assert process.terminated
    assert not manager.managed


def test_unknown_service_on_port_is_not_replaced(tmp_path):
    class BrokenAPI:
        def __init__(self, **kwargs): pass
        def list_models(self): raise OSError("not Ollama")
    starts = []
    manager = OllamaRuntimeManager(tmp_path / "runtime", tmp_path / "models", api_factory=BrokenAPI, process_factory=lambda **kwargs: starts.append(kwargs), platform_name="win32")
    manager._port_is_in_use = lambda: True
    result = manager.ensure_running()
    assert not result.available
    assert starts == []


def test_runtime_manager_rejects_non_loopback_host(tmp_path):
    import pytest
    with pytest.raises(ValueError, match="loopback"):
        OllamaRuntimeManager(tmp_path / "runtime", tmp_path / "models", host="192.0.2.10")
