# Windows installation QA status

See RELEASE_VERIFICATION.md for current source, runtime and real-model evidence. Old Manus/Linux-only status reports have been superseded.

Confirmed before installation QA: native x64 bundle built; bundled Ollama starts; Qt window opens/closes; icon loads; wizard pages exist; temporary SQLite integrity passes; real inference/embeddings/RAG/approved memory run separately; desktop chat response observed.

Installation, same-version reinstall and profile-preservation results are recorded in the final delivery's verification report/evidence after execution. Do not infer those results from compilation alone.

A clean VM without development dependencies, genuinely older-version upgrade, failed-upgrade rollback, publisher signing, multiple GPU vendors and full OS-disconnected network QA remain unverified.


## Installation attempt result

The final installer was run silently into a dedicated workspace test directory. File extraction succeeded, but Windows denied creating the Start Menu shortcut (IPersistFile::Save 0x80070005) and writing the HKCU uninstall registry key (RegCreateKeyEx code 5). Setup exited 4 and rolled back its files. This is **not a successful installation**. See evidence/installation-results.json. Same-version reinstall, preservation across installer updates/uninstall and a clean Windows installation remain untested. The bundled executable itself was independently launched and tested through the native desktop UI, and its chat survived a close/reopen.
