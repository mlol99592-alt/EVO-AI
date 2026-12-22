"""Manage a private, loopback-only Ollama sidecar without changing system state."""
from __future__ import annotations

import os
import ipaddress
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from backend.ollama import OllamaBackend


@dataclass(frozen=True)
class RuntimeStatus:
    available: bool
    managed: bool
    message: str


class OllamaRuntimeManager:
    """Attach to existing loopback Ollama, else launch only a bundled child.

    The managed process is configured via its child environment; no global
    environment variables, service registry entries, or system services change.
    """

    def __init__(
        self,
        runtime_dir: Path,
        model_dir: Path,
        api_factory: Callable[..., object] = OllamaBackend,
        process_factory: Callable[..., object] = subprocess.Popen,
        platform_name: str | None = None,
        host: str = "127.0.0.1",
        port: int = 11434,
        startup_timeout: float = 18.0,
        compute_mode: str = 'auto',
    ):
        self.runtime_dir = Path(runtime_dir)
        self.model_dir = Path(model_dir)
        self.api_factory = api_factory
        self.process_factory = process_factory
        self.platform_name = platform_name or sys.platform
        if compute_mode not in ('auto','cpu'):raise ValueError('Compute mode must be auto or cpu.')
        self.compute_mode=compute_mode
        if host != "localhost":
            try:
                if not ipaddress.ip_address(host).is_loopback:
                    raise ValueError("OllamaRuntimeManager accepts only loopback hosts")
            except ValueError as exc:
                if str(exc) == "OllamaRuntimeManager accepts only loopback hosts":
                    raise
                raise ValueError("OllamaRuntimeManager accepts only loopback hosts") from exc
        self.host = host
        self.port = int(port)
        self.startup_timeout = float(startup_timeout)
        self.process = None
        self.managed = False

    def _api_ready(self) -> bool:
        try:
            host = f"[{self.host}]" if ":" in self.host else self.host
            self.api_factory(base_url=f"http://{host}:{self.port}", timeout=0.75).list_models()
            return True
        except Exception:
            return False

    def _port_is_in_use(self) -> bool:
        try:
            with socket.create_connection((self.host, self.port), timeout=0.35):
                return True
        except OSError:
            return False

    def executable(self) -> Path:
        name = "ollama.exe" if self.platform_name == "win32" else "ollama"
        return self.runtime_dir / name

    def ensure_running(self) -> RuntimeStatus:
        if self._api_ready():
            owned = bool(self.managed and self.process is not None and self.process.poll() is None)
            return RuntimeStatus(True, owned, "Bundled Ollama is running locally with cloud features disabled." if owned else "Using an existing local Ollama service; its storage and cloud settings are controlled outside EVO AI.")

        # Never start a second service over an occupied port whose API we do not
        # understand; this avoids interfering with another application.
        if self._port_is_in_use():
            return RuntimeStatus(False, False, f"{self.host}:{self.port} is occupied by a service that did not answer as Ollama.")

        executable = self.executable()
        if not executable.is_file():
            return RuntimeStatus(False, False, f"Bundled Ollama runtime is missing: {executable}")

        try:
            self.model_dir.mkdir(parents=True, exist_ok=True)
            env = os.environ.copy()
            env.update({
                "OLLAMA_HOST": f"{self.host}:{self.port}",
                "OLLAMA_MODELS": str(self.model_dir.resolve()),
                "OLLAMA_NO_CLOUD": "1",
            })
            if self.compute_mode=='cpu':
                env.update(CUDA_VISIBLE_DEVICES='-1',ROCR_VISIBLE_DEVICES='-1',GGML_VK_VISIBLE_DEVICES='-1',OLLAMA_VULKAN='0')
            kwargs = {
                "args": [str(executable), "serve"],
                "cwd": str(self.runtime_dir),
                "env": env,
                "stdin": subprocess.DEVNULL,
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
            }
            if self.platform_name == "win32":
                kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            else:
                kwargs["start_new_session"] = True
            self.process = self.process_factory(**kwargs)
            self.managed = True
        except Exception as exc:
            return RuntimeStatus(False, False, f"Could not start bundled Ollama: {exc}")

        deadline = time.monotonic() + self.startup_timeout
        while time.monotonic() < deadline:
            if self._api_ready():
                return RuntimeStatus(True, True, "Bundled Ollama is running locally with cloud features disabled.")
            if self.process is not None and self.process.poll() is not None:
                code = self.process.returncode
                self.process = None
                self.managed = False
                return RuntimeStatus(False, False, f"Bundled Ollama exited during startup (code {code}).")
            time.sleep(0.2)
        self.stop()
        return RuntimeStatus(False, False, "Bundled Ollama did not become ready before the startup timeout.")

    def stop(self) -> None:
        """Stop only the child process created by this manager."""
        process = self.process
        if process is None or not self.managed:
            return
        self.process = None
        self.managed = False

        # On Windows Ollama may spawn model-runner children. Terminate that tree
        # only when we hold the Popen handle created above; external services are
        # never discovered or killed here.
        try:
            import psutil
            if isinstance(process, subprocess.Popen):
                parent = psutil.Process(process.pid)
                children = parent.children(recursive=True)
                for child in children:
                    try:
                        child.terminate()
                    except psutil.Error:
                        pass
                try:
                    parent.terminate()
                except psutil.Error:
                    pass
                _, alive = psutil.wait_procs([*children, parent], timeout=5)
                for child in alive:
                    try:
                        child.kill()
                    except psutil.Error:
                        pass
            else:
                process.terminate()
        except Exception:
            try:
                process.terminate()
            except Exception:
                pass
        try:
            process.wait(timeout=5)
        except Exception:
            try:
                process.kill()
            except Exception:
                pass
