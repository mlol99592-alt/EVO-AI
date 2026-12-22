# Native Windows build

The continuation built the actual Windows x64 executable and installer locally. This replaces the inherited claim that the environment was Linux-only. See RELEASE_VERIFICATION.md and WINDOWS_TEST_REPORT.md for the precise scope.

The application checks loopback port 11434 for an existing service. Otherwise its bundled Ollama child uses OLLAMA_HOST=127.0.0.1:11434, OLLAMA_MODELS inside the user profile and OLLAMA_NO_CLOUD=1. It installs no Windows service and does not change global environment variables or stop external Ollama.

## Build prerequisites

- Windows x64 with CPython 3.12 x64.
- Inno Setup 7.1.1 was used in this continuation. Specify its compiler path.
- Several GB of free disk for dependencies, verified runtime, bundle and installer.
- Internet access for build dependencies and the pinned official Ollama archive; no model weights are required for packaging.

```powershell
.\build\windows\build.ps1 -AppVersion 0.3.0 -PythonExe C:\Python312\python.exe -InnoCompiler C:\Tools\InnoSetup\ISCC.exe
```

Output: dist/installer/EVO-AI-Setup.exe and SHA256SUMS.txt. dist/frozen-smoke.json records the packaged smoke test. The executable supports --self-test --report C:\Path\To\report.json, using temporary synthetic data without model downloads.

The runtime-lock.json pins Ollama 0.40.16 and SHA-256 50fcf5ad54277f2fa5d173ebfc93bcb017adbc0c9ef2314daabc96ca9e6aa64e. This was independently compared to official release metadata and the downloaded archive was hashed. GPU DLL layout is retained without running PyInstaller dependency analysis on the sidecar.

The installer uses a stable AppId and per-user install directory. User data is stored separately via LocalAppData. It does not delete personal data on upgrade/uninstall. Test cross-version upgrades and rollback separately before a production release.

The source ZIP excludes virtual environments, runtime downloads, compiled output, model weights and personal data. The end-user installer includes runtime/dependencies but no models. It is unsigned; a SHA-256 manifest is not publisher authentication.
