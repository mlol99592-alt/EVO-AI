# Windows packaging research (12 Nov 2026)

## Architecture decision

Keep the current Ollama API adapter and package Ollama's official Windows standalone ZIP as a managed sidecar. This reuses the existing chat, embedding, model pull, and model-manager integration. On startup EVO AI should probe `127.0.0.1:11434` first and attach to an existing service when present; only if no service is active should it launch its bundled `ollama.exe serve` child. It must not install a Windows service, change global environment variables, or terminate an external Ollama process. For a process it owns, pass a private per-user `OLLAMA_MODELS` directory, `OLLAMA_HOST=127.0.0.1:11434`, and `OLLAMA_NO_CLOUD=1`; terminate only that child tree on app exit.

The official Ollama repository is MIT-licensed. The stable v0.40.16 release page publishes `ollama-windows-amd64.zip` at 1.51 GB with SHA-256 `50fcf5ad54277f2fa5d173ebfc93bcb017adbc0c9ef2314daabc96ca9e6aa64e`. This is a substantial installer-size cost, but it avoids asking end users to install Ollama or requiring a separate runtime download after installing EVO AI. The build script should fetch this pinned artifact only when a developer explicitly builds the Windows package, verify its digest, include the upstream license/notices, and never fetch it at app runtime.

`llama.cpp` is also MIT-licensed and publishes Windows CPU/CUDA/Vulkan/ROCm binaries. It is a viable future alternative, but switching now would require replacing the current Ollama API/model lifecycle, revisiting embeddings and model-management behavior, and qualifying several architecture-specific runtime bundles. `llama-cpp-python` documents separate CPU/CUDA/Vulkan/HIP Windows wheels and can require a Windows C/C++ toolchain when building from source. Keeping Ollama is the lower-risk path for this existing project; revisit a llama.cpp backend if installer size, GGUF import, or avoiding a separate model server becomes the higher priority.

## Windows packaging constraints

PyInstaller bundles the active Python runtime and dependencies, but builds are platform-specific. A Windows application must be built on Windows. Use one-folder mode for reliable diagnosis and package that folder into the requested single installer with Inno Setup; one-file PyInstaller mode would unpack to a temp directory, start more slowly, and complicate Qt/native runtime handling. Inno Setup can produce a single EXE installer, Start Menu/desktop shortcuts, 64-bit installation, and standard uninstall. The app database and Ollama models must live outside `{app}` under per-user Local AppData so updates/uninstall do not overwrite user data.

## References

[1]: https://github.com/ollama/ollama/releases/expanded_assets/v0.40.16 "Official Ollama v0.40.16 release assets and checksums"
[2]: https://github.com/ollama/ollama/blob/v0.40.16/LICENSE "Ollama MIT license"
[3]: https://docs.ollama.com/faq "Ollama environment variables, local-only mode and model path"
[4]: https://pyinstaller.org/en/stable/operating-mode.html "PyInstaller operating modes and platform-specific builds"
[5]: https://pyinstaller.org/en/stable/spec-files.html "PyInstaller spec files and bundled resources"
[6]: https://jrsoftware.org/isinfo.php "Inno Setup features"
[7]: https://jrsoftware.org/ishelp/topic_compilercmdline.htm "Inno Setup command-line compiler"
[8]: https://github.com/ggml-org/llama.cpp "llama.cpp official project and MIT license"
[9]: https://github.com/ggml-org/llama.cpp/releases "llama.cpp official release binaries"
[10]: https://github.com/abetlen/llama-cpp-python "llama-cpp-python installation and Windows backend wheels"
[11]: https://doc.qt.io/qtforpython-6/commercial/index.html "Qt for Python community and commercial licensing"
[12]: https://pyinstaller.org/en/stable/license.html "PyInstaller GPL exception and bundle terms"
[13]: https://github.com/giampaolo/psutil/blob/master/LICENSE "psutil BSD-3-Clause license"
[14]: https://jrsoftware.org/files/is/license.txt "Inno Setup redistribution terms"
