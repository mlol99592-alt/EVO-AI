# EVO AI 0.7.0

Open Tools → Model Library. Select a task and choose Balanced, Quick setup or Quality. Scan device checks CPU, RAM, GPU, compute mode and free space on the model drive. For a first download, choose Install and use, then confirm the source and size. Installed models can be selected directly. Quick setup favors an installed compatible model. Estimates do not guarantee throughput. Re-index documents if you switch embedding models.

The catalog includes 13 Hugging Face GGUF downloads and local Ollama tags including Qwen4 and Nemotron 3.5. Model weights are separate. Selected metadata layers are packaged to handle registries that return small blobs without a redirect. All model pulls are handled by the local engine. Source links and licenses are listed in models.json. The bundled Windows engine is Ollama 0.40.26.

The catalog has 32 entries, including two external image models.

## Background from version 0.6.0

An offline-first Python/PySide6 assistant with SQLite, a managed local Ollama runtime, document retrieval and workspace tools. This release refines the existing application; it preserves its services, data location and installer identity.

## New in 0.6 — EVO Missions

Create a goal-oriented local task, review its plan, grant read/create access to a selected folder, run supported tools, approve exact output previews and inspect verification evidence. Goals, steps and activity persist separately from chat history. Pause, resume, cancel and crash recovery are implemented; uncertain writes are never automatically replayed.

The five foundation tools list a bounded folder, read UTF-8 text/code, draft through a local model, create a reviewed new text file and verify its declared file checks. Trusted policy adds visible mandatory file checks to model proposals; unsupported tools, path escapes and unknown arguments are rejected. Existing files are never overwritten, generated code is never automatically executed, and the tool set contains no shell, browser or desktop control. Small models can still produce poor plans/content; completion refers to approved steps and declared checks.

Primary navigation is Chat, Missions and Workspace. Workspace currently opens the retained project manager; the unified split-screen workspace is Milestone 2. Model Library, Memory Center and other existing tools remain available under Tools and the chat header.

Read [Missions usage, architecture and safety boundaries](docs/MISSIONS.md) and the [six-milestone roadmap](docs/AGENTIC_ROADMAP.md). Computer Pilot, Skills Hub, Teach EVO, scheduler, screen awareness, Live Canvas and resource-aware scheduling remain future milestones; no placeholder screens advertise them as working.

## Try the preview

1. Run `EVO-AI-Setup-0.7.0.exe`, or extract the entire standalone ZIP and open `EVO AI.exe`. Python, Qt and the managed inference runtime are bundled. End users do not need a terminal or development tools.
2. The interface is English. Chats can use any language supported by the selected model; no English-only response instruction is added. Arabic and mixed-direction text retain their own text direction.
3. In onboarding or Model Library, choose a suitable model and explicitly approve its download. Weights are separate from the installer and require internet for the initial download. A local embedding model is also needed for semantic document search.
4. Select an installed chat model in the header and send a message. For a stalled managed GPU runtime, select Settings → Advanced → CPU compatibility mode, then restart EVO AI.

**Release boundary:** Windows compilation and frozen startup passed. Complete installation, upgrade and uninstall on an unrestricted Windows account remain unverified. The installer is unsigned. See the [verification report](docs/RELEASE_VERIFICATION.md) before relying on this preview.

## Retained 0.5 interface improvements

- A restrained dark/light design system, collapsible sidebar, recent chats and contextual workspace menu. Model Library, Memory Center, projects, documents, notes, tasks, coding, roleplay, images, downloads, settings and onboarding share the same presentation.
- Background history loading, debounced search, pinned chats, project organization, rename/delete menus, activity sorting, last-chat restoration and session scroll restoration. History loads in pages of 60; messages render in batches of 40. A 4,200-conversation fixture exercises navigation without loading every conversation.
- A growing multiline composer, Enter/Shift+Enter, empty-input send protection, Stop, compact installed-model selector and vision attachments only for inspected vision models. Streaming leaves navigation responsive and saves to the originating chat.
- Selectable Markdown, highlighted code with copy, tables and bidirectional message text. External HTTP(S) links require confirmation; Markdown never fetches images or local resources. User-controlled labels are plain text.
- Bundled Latin, Arabic and CJK fonts; high-DPI icons; English application layout with multilingual content. Legacy language preferences and message content are preserved.
- Additive SQLite schema v6 adds pinning/title metadata. A before-v6 backup is taken before an older database is upgraded. Turning history off also prevents an automatically generated private title from being persisted.

## Existing features retained

- Conversation history and personal memory have independent controls. History defaults ON; automatic memory learning defaults OFF and requires explicit opt-in. There are no automatic memory approval popups after responses. Learning recognizes a small allowlist of nonsensitive preferences; manual memory management/import/export remains available.
- Evidence-linked model metadata, multiple categories, installed/discover views, favorites, hardware estimates, runtime capability inspection and explicit download queue with cancellation/retry. Embedding and image backends are distinct from ordinary chat.
- Projects, Markdown notes, tasks, project context, UTF-8/text-PDF import, local RAG and source references with per-document embedding identity.
- Native multi-tab code editor and file explorer, local explanation/debugging/refactoring assistance, explicit diff review/apply, revision checks and backups. Generated code is never automatically executed.
- Character creation/import/export/portraits, character histories and opt-in isolated character memory.
- Optional local ComfyUI integration for a standard checkpoint workflow, polling/cancel/history/save. HTTP fixture tests passed; live image generation has not been verified.
- Reopenable onboarding, organized settings, existing clean-close encryption, confirmed profile deletion, diagnostics and manual release-page links.

## Data and privacy

The normal Windows profile is `%LOCALAPPDATA%\EVO AI`; a packaged launch may redirect this location. `EVO_AI_DATA_DIR` selects a separate test profile. Models and data live outside the installation directory. Migration preserves existing conversations, memories and settings. Keep `backups/before-v6.sqlite3` for recovery; do not open an upgraded profile with an older application.

The existing AES-256-GCM/scrypt archive protects data after a clean close only. Data is plaintext during use and may remain so after a crash. Migration backups, edited-message revisions and exports can retain earlier content. Profile deletion includes backups inside that profile, but external exports, project `.evo-backups` and externally managed model folders are outside its scope. Secure forensic erasure on SSD is not guaranteed.

Core chat, memory and local retrieval work without cloud services after models are installed. The Python network guard is not an OS firewall and does not control independent Ollama/ComfyUI processes or browsers. OS-disconnected/packet-capture testing is still open. See [SECURITY.md](SECURITY.md).

## Verification and remaining work

The 0.7.0 Windows build passed **184 tests, with 4 skipped**, plus its frozen self-test. Genuine local mission planning/execution and reviewed Arabic drafting were tested separately on CPU. Separate genuine source-UI chat/RAG CPU inference passed with Qwen 2.5 0.5B and MiniLM, including an Arabic response. Native desktop interaction and real-widget visual review were performed using disposable profiles; screenshots are not inference evidence. GPU inference previously stalled and remains unverified. Live ComfyUI, vision-model quality, signing and clean-machine installation remain open.

Signed automatic updates, standalone llama.cpp/GGUF import, custom FLUX loaders, OCR, DOCX and training are not completed integrations. This is a product preview, not completion of every requested release gate.

Read the [product guide](docs/PRODUCT_GUIDE.md), [verification report](docs/RELEASE_VERIFICATION.md) and [remaining work](TODO.md).

## Development

Use Python 3.12 x64. Source archives exclude weights, profiles, credentials, the build venv and the large runtime.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m backend.main
.\.venv\Scripts\python.exe -m pytest -q
.\build\windows\build.ps1 -AppVersion 0.7.0 -PythonExe C:\Path\To\Python312\python.exe -InnoCompiler C:\Path\To\ISCC.exe
```

`scripts/validate_product.py --cpu` exercises the real UI and preinstalled weights in a disposable profile without downloading models. `scripts/preview_product.py` renders real widgets with synthetic data. The retained `.github/workflows/windows-release.yml` supports Windows builds when publishing is authorized. `ui/premium_shell.py` supplies presentation/history over the existing `CoreWindow` service ownership in `ui/product_window.py`.

