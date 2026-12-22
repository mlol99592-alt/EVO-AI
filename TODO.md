# EVO AI 0.6.0 remaining work

Current evidence: [RELEASE_VERIFICATION.md](docs/RELEASE_VERIFICATION.md). Product behavior: [PRODUCT_GUIDE.md](docs/PRODUCT_GUIDE.md).

## Agentic workspace roadmap

Milestone 1 foundation is implemented in source: durable missions, structured local planning, scoped grants, reviewed create-only tools, verification/evidence, pause/cancel and uncertain-write reconciliation. See [MISSIONS.md](docs/MISSIONS.md) and [AGENTIC_ROADMAP.md](docs/AGENTIC_ROADMAP.md). The remaining five milestones are open; no Computer Pilot/browser/Skills/scheduler capability is claimed.

## Implemented in the existing application

- [x] Native sidebar/navigation redesign, dark/light themes, bundled Arabic/Latin/CJK fonts, English/LTR shell with bidirectional message content and scale controls.
- [x] Streaming Markdown/code chat, copy/edit/regenerate/delete, history search/rename/pin/project organization, background paging/restoration and manual-scroll-aware following.
- [x] Independent history/personal-memory/explicit-opt-in learning controls, no automatic approval popup, manual scope management/import/export.
- [x] Structured evidence-based model catalog, runtime capability inspection, discover/installed/favorites, filtering/sorting, hardware estimates and queued explicit downloads.
- [x] Projects, notes/Markdown, tasks, document/PDF indexing/search/citations, per-document embedding identity and bounded project context.
- [x] Native multi-tab code editor/explorer, local AI assistance, reviewed diff/apply/backups and revision-conflict checks. No automatic code execution.
- [x] Roleplay character records/portraits/import/export, separate histories and opt-in isolated memory.
- [x] Optional loopback ComfyUI HTTP adapter and standard checkpoint workflow UI, scoped queue cancellation, image history/save. HTTP fixture tests pass; live image inference is not verified.
- [x] Reopenable first-run wizard, organized settings, owned Ollama runtime, CPU compatibility setting and responsive pre-token cancellation.
- [x] Additive schema v6 with before-migration backup, history/record retention tests and closed SQLite handles.
- [x] Existing clean-close encryption, explicit profile deletion, manual release-page updates and Windows packaging workflow retained.

## Release gates still open

- [ ] Complete install/upgrade/uninstall on a clean, unrestricted Windows account/VM without developer tools.
- [ ] GPU inference troubleshooting and genuine multi-vendor/low-memory QA. GPU stalled in this session; CPU integration passed.
- [ ] Authenticode signing, signed update manifests, verifiable automatic installation/rollback and update distribution. Private GitHub repository remains empty by user request.
- [ ] A live ComfyUI instance and licensed checkpoint for end-to-end image-generation/cancellation QA; WebSocket step progress and setup automation.
- [ ] Stronger-model Arabic/English answer-quality evaluation, genuine vision-model attachment QA and code-generation quality evaluation.
- [ ] Broader large-profile rendering/indexing benchmarks beyond the paginated 4,200-chat fixture, cancellable PDF/indexing jobs, scalable vector indexing and external-storage QA.
- [ ] OS-disconnected/packet capture verification, independent security review, and explicit control of externally managed daemon networking.
- [ ] macOS/Linux product and packaging QA; accessibility/screen-reader and multi-monitor and broader high-DPI review beyond Qt DPR 1.5 and interface scale 150%.
- [ ] Public/commercial redistribution review of Qt/runtime/vendor licensing obligations.

## Optional future integrations

- [ ] Standalone llama.cpp/GGUF import, OCR/DOCX/directory watching, custom ComfyUI/FLUX split-loader workflows.
- [ ] LoRA/QLoRA training with consent/evaluation/rollback.
- [ ] Branch-aware chat revisions UI, project archive browser and scheduled task reminders.

Do not advertise this preview as completion of every phase or as a tested clean Windows installation.
