# EVO AI 0.6.0 usage and boundaries

## Missions and navigation

The three primary destinations are Chat, Missions and Workspace. Workspace currently opens the existing project manager; Tools contains Model Library, Memory Center and the secondary tools below. Missions saves separate task records and runs only its five foundation tools after plan/scope review. See [MISSIONS.md](MISSIONS.md) for output approval, pause/cancel and crash recovery. The broad professional workspace and Computer Pilot are future milestones.

## Navigation and chat

The application interface is English and left-to-right. Your messages and model responses can use Arabic, Japanese, Chinese, Korean or other supported languages, including mixed-direction text. Changing the interface does not translate existing user data or force English answers.

New chat and Search chats sit above recent conversations. Chat, Missions and Workspace are primary destinations; Tools opens secondary tools and Settings stays directly accessible. The sidebar button reduces navigation to essential icons. Long titles are elided and available in tooltips. Select any recent chat to return to it, including the already-selected chat from another screen.

Right-click a conversation to rename, pin/unpin, move it to a project, edit its instructions or delete it with confirmation. Recent activity and pins determine ordering. Titles are created from the first prompt; explicit renames are retained. Search is debounced and performed in the background; Load more chats retrieves the next page of 60. The last opened chat and its latest recorded scroll state are restored. Scroll positions for other chats are remembered during the session.

Choose an installed local chat model in the header; the adjacent library action opens Model Library. Advanced generation settings stay in Settings. Enter sends, Shift+Enter inserts a line; Ctrl+N starts a chat, Ctrl+K searches history, Ctrl+, opens settings, Ctrl+S saves the current workspace editor, Escape stops chat generation. The input grows to a bounded height and Send is disabled when empty. While a response streams you can switch chats; it finishes in its original conversation. One chat generation runs at a time.

Each message has a menu for copy, edit, delete and manual Save to memory. Assistant messages add Regenerate. Regeneration replaces that response while retaining later messages; it does not silently delete the conversation branch. Previous stored content is retained in message_revisions until the message is explicitly deleted. The last 40 messages render initially; Load earlier fetches older messages. Manual scrolling suspends following the stream until you return near its bottom. HTTP(S) links in generated Markdown require explicit confirmation before opening the external browser. Other schemes and URLs containing credentials are refused. Model-supplied images and local file resources are never loaded through Markdown.

The Image attachment button accepts an explicitly selected PNG/JPEG/WebP revision only for an inspected vision model. A changed/missing original must be explicitly attached again. Paths and hashes are saved with history; image originals are not copied. No live vision-model QA was performed in this milestone.

## Three independent privacy controls

Automatically save conversations defaults ON. Turning it off preserves existing records but stops future automatic messages and automatic private titles being written. A new temporary chat stays temporary for its lifetime, even if saving is switched back on. Explicit edits/deletions still change records selected by the user.

Long-term memory controls retrieval and automatic learning, independently of chat history. Manual Save to memory remains an explicit user action. Automatic learning defaults OFF, requires explicit consent, and can be revoked. It recognizes a small allowlist of nonsensitive answer-style/language/theme/units preferences. It does not run a model over arbitrary personal details or create recurring approval dialogs. False negatives are expected; use manual memory for other durable information. Known response-style preferences can remain relevant across topic changes; retrieved memories remain fenced as untrusted reference data.

Memory Center supports search, editing, individual deletion, confirmed scope clearing, import/export and local re-embedding. Its scope selector isolates character memories from ordinary personal/project memories. Imports go into the explicitly selected scope, rather than trusting scope labels in imported JSON. Clearing current rows does not erase old migration backups or filesystem snapshots.

## Models and storage

Discover uses an evidence-linked catalog. Runtime /show capabilities override catalog assumptions for installed models; custom models with no capability evidence are not guessed from their name. Models may belong to multiple categories. Remote-backed models reported by the daemon are refused for chat. Exact tags, backend, estimates and limitations are in model cards/details. Hardware estimates are approximate total-memory estimates, not speed guarantees or current free-memory guarantees.

Select Install and approve the model download. Downloads shows queued/running items, cancellation and retry; Ollama manages reusable cached blobs. Cancelling the local stream may not stop an independent daemon pull. Weights are excluded from the installer. Model-folder changes take effect after restart and never move or delete existing weights. Existing external Ollama services retain their own folders and networking settings. Favorites and preferences persist locally.

## Workspace and code

Create projects, optionally select a folder, add Markdown notes and tasks, and select that project in chat for bounded notes/tasks/description context. Archiving hides project metadata without touching its folder or records; recreating the same project name restores it. Notes and tasks require Save; dirty drafts are checked before record switches or closing. Task due dates are text, not a background notification scheduler.

Import supported UTF-8 documents and text PDFs with a selected local embedding model. Originals are not changed. Re-index after changing embedding models. Per-document model identity prevents cross-model vector comparisons after partial failures. PDF source page numbers are retained. Scanned PDFs need OCR, which is not included; DOCX is not supported. RAG is an exact local scan of SQLite vectors and is intended for modest personal collections, not a million-document vector service.

Code uses a native highlighted editor, bounded file scan and multiple tabs. Ask local AI to explain, debug, refactor or generate a replacement. Suggestions require a single complete fenced code file. Review diff, then Apply explicitly. Edits require the original disk revision still matching; changes made in the editor while AI was working also block applying the old suggestion. Files up to 2 MB and UTF-8 text are supported. Backups are written under the selected project root in .evo-backups. Generated code is never executed. Source formatting, correctness and security still require human review and project-specific tests.

## Creative tools

Roleplay characters have description, personality, background, scenario, portrait, response length and creativity. Import/export uses evo-character-v1; imported memory consent and portrait paths are cleared. Chat histories are keyed to each character. Recent conversations can display character chats too, while their roleplay profile and memory scope remain distinct from ordinary assistant chats. Character memory is OFF by default, must be explicitly enabled and still respects the global memory switch. Memory Center can manage that character scope independently.

Image Studio is optional. Follow the in-app guide, run ComfyUI locally and install a licensed standard SD/SDXL checkpoint. Detect checks the configured URL and local ports 8188/8000. Set prompt/negative prompt, dimensions, steps and CFG, then Generate. Progress is indeterminate while waiting for a finished workflow; a step-by-step WebSocket progress monitor is not implemented. Cancellation deletes only this queued job; interrupt is sent only when this prompt appears to be running (the backend interrupt route is global, so do not share that instance with concurrent unrelated clients). History and Save work for returned PNG/JPEG/WebP outputs. Direct FLUX split-loader workflows, arbitrary custom workflows and automatic ComfyUI installation/model downloads are not supported.

Official setup: https://docs.comfy.org/installation/comfyui_portable_windows
ComfyUI HTTP routes: https://docs.comfy.org/development/comfyui-server/comms_routes
Ollama hardware and CPU compatibility selection: https://docs.ollama.com/gpu

## Onboarding, updates and installation

The three-page English onboarding wizard inspects hardware locally, offers model/runtime setup and explains separate privacy controls. It can be skipped with Set up later and reopened from Settings. Automatic learning starts OFF and requires an explicit choice. Device details are collapsed by default. Initial downloads require approval; after weights are available, ordinary chat and local retrieval need no cloud service.

Settings groups General, AI, Memory & Privacy, Models & Storage, Advanced and Updates. Themes and interface scale apply across the application. The interface-language label is English-only; the legacy language setting is retained but no longer changes the application layout.


The installer bundles Python, Qt and the managed inference runtime. It is an unsigned preview. Test install/upgrade/uninstall in a normal Windows account before redistribution; this managed execution session cannot complete registry/shortcut installation QA. The application and data folders are separate, and the Inno script does not delete the profile on uninstall.

Updates shows the current version and offers an explicit browser link to the private repository's Releases page. The repository remains empty; no hosted updates exist. Automatic update controls are visibly unavailable until signed distribution and a verifiable manifest are implemented. No tokens are embedded and no installer is silently downloaded or executed.

If GPU inference stalls, try Settings → Advanced → CPU compatibility mode and restart. It changes only the owned runtime's environment; external Ollama must be configured separately. GPU execution on this session did not complete reliably and is not claimed as verified.
