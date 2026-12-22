# Product development milestones

Existing Python/PySide6, SQLite, Ollama, RAG, encryption and Windows packaging are retained. No real user profiles are used for development tests. Previous 0.3.0 outputs remain available. No GitHub uploads are authorized.

1. [x] Audit and preservation: source snapshot, migration/retention tests, baseline.
2. [x] UI and memory: modern shell, collapsible navigation, themes/RTL, independent history/personal memory/opt-in learning, no response popups.
3. [x] Chat: Markdown bubbles, code highlighting, copy/edit/regenerate/delete, search, respectful scrolling, shortcuts and bounded rendering.
4. [x] Model library: evidence-based structured metadata, backend capabilities, discovery/installed/favorites, compatibility, download queue.
5. [x] Workspace: projects, notes/Markdown, tasks, document import/search/indexing and project context.
6. [x] Coding: native multi-tab editor, project files, local AI assistance, conflict-aware diff/apply, no execution.
7. [ ] Creative: local ComfyUI adapter/workflow UI and scoped cancellation; roleplay characters and isolated conversations.
8. [x] Onboarding/settings: language/model/privacy flow, storage/backend/diagnostics/updates sections.
9. [ ] QA/release: regression and real-model checks, visual validation, source/package artifacts, explicit external-integration limitations.

Installer registration/shortcut QA was blocked by the execution environment in 0.3.0. Compilation alone will not be reported as successful installation. Signed automatic updates and a live ComfyUI model must be independently validated.

Milestone 7: roleplay and the ComfyUI adapter/UI are implemented; live ComfyUI generation remains unverified. Milestone 9 requires the current build reports plus clean Windows installation QA; signed updates remain unavailable. See TODO.md for explicit release gates.
