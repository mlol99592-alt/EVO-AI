# EVO AI 0.6.0 — Mission Foundation verification

Date: 2026-11-14. This report covers Milestone 1 of the new agentic-workspace request. The existing Python/PySide6 application, SQLite profile, Ollama runtime, RAG, memories, model library, workspace tools and Windows installer identity were extended. A source checkpoint of 0.5.0 and previous release artifacts were retained. All tests used synthetic/disposable profiles and explicitly selected test folders. No ordinary user profile was opened or migrated. Nothing was uploaded to GitHub.

## Results

- Final native Windows build test suite: **179 passed, 6 skipped**. This includes 50 passing mission/backend/UI cases and the retained application tests. Two skipped tests require a daemon at the default integration-test endpoint; genuine inference was run separately. Four skips require unavailable symlink/junction privileges, including the new mission-link test.
- Native Windows PyInstaller/Inno compilation and frozen self-test **passed**. The frozen 0.6.0 bundle started its managed local runtime, checked database integrity, loaded fonts/icon and all 13 pages, opened the three onboarding pages, executed an inventory mission with mandatory output review and verified file creation, then closed cleanly. This self-test does not run model inference; genuine source-UI inference is separate evidence.
- Real local mission integration passed with preinstalled **qwen2.5:0.5b** using the bundled managed runtime in **CPU compatibility mode**. The model proposed a folder-inventory plan; trusted EVO policy added a visible mandatory file check. Programmatic review actions in the real Qt interface granted task access, inspected the proposed output before it existed, approved it, then verified and delivered the inventory.
- A separate explicitly reviewed plan read an authorized observatory note, used genuine local inference to draft an Arabic report containing the declared opening time, waited for output approval, created the file and passed its file/hash/literal-text checks. The source stayed unchanged. The UI remained English and its timer continued running; the window closed with zero retained workers and SQLite integrity OK.
- The small model initially omitted mandatory verification and, with an English-language drafting instruction requesting Arabic, produced English text. Those failed evaluations were retained. Mandatory file checks now come from trusted policy and are shown/logged before approval; other invalid plans get at most one bounded repair attempt. A direct Arabic drafting instruction succeeded. This is not a claim that a 0.5B model reliably plans arbitrary complex tasks or obeys every language instruction.
- Genuine existing chat/RAG integration also passed again on 0.6: streaming/persistence, document retrieval and source references, explicitly opted-in safe preference learning, regeneration without duplication, temporary history excluded from SQLite, Arabic response with English UI, integrity after reopen and owned-runtime shutdown.
- Visual QA launched actual Qt application widgets, including a visible Windows mission test window. Dark/light output previews and completion views, a 960×720 mission view, responsive detail scrolling and fixed execution controls were inspected from saved real-widget captures. The integration drives Qt controls programmatically; it is not a claim of manual mouse testing or installed-application QA.
- Generic real-widget previews exercise all 13 pages, dark/light chat, multilingual content, collapsed navigation, 960×680 layout, interface scale 150% and Qt DPR 1.5. Synthetic screenshots are separate from genuine inference evidence. Existing tools were retained; no Computer Pilot, Skills, scheduler or other unavailable feature was disguised by a placeholder screen.

## Implemented foundation

| Area | Working behavior | Boundary |
| --- | --- | --- |
| Planning | Local structured output, model capability/remote-metadata check, strict tool/argument/path/reference validation, visible policy checks and bounded repair | One small inventory planning case tested live; arbitrary goal understanding and stronger-model quality remain open |
| Lifecycle | Planning, Ready, Running, Waiting for Approval, Paused, Completed, Failed, Cancelled; durable plans/steps/events; explicit replanning before execution | Linear plans with prior-step references; no autonomous rewriting of an executed plan |
| Tools | Bounded directory listing, UTF-8/code reading, local drafting, previewed exclusive new-text creation and mechanical verification | No overwrite/delete/move, arbitrary shell, code execution, browser, desktop, Excel/PDF or image tool orchestration |
| Permissions | Task-scoped read/create choices, expiry, revocation and recorded root identity; grants checked at file boundaries | Application capability checks, not an OS sandbox or protection against malicious concurrent same-user processes |
| Output review | Exact new-file content/path preview, recorded hash, explicit approval and no overwrite even when another file appears after preview | Existing diff/apply editor remains separate; mission replacements/checkpoints/Undo are later work |
| Verification | Nonempty UTF-8, file size/hash, JSON parsing when applicable, approved-write revision and declared literal strings; final revision check | Does not establish factual correctness, valid program behavior or general goal completeness |
| Recovery | Write-ahead intent, process-owned single runner, stale-owner recovery, explicit hash reconciliation without replay | Missing/changed uncertain writes remain blocked; produced files are retained on cancel |
| UI | Chat/Missions/Workspace primary navigation, secondary Tools menu, paged/debounced mission list, previews, fixed controls, expandable recent activity and full evidence export | Workspace is currently the retained project manager; unified professional panels are Milestone 2 |
| Privacy | Mission records separate from chat-history and personal-memory learning; creation disclosure and existing profile encryption/deletion lifecycle | Excerpts/drafts persist locally; external outputs/exports/backups retain their existing limitations |

A completed mission means its approved steps and declared checks passed. The UI explicitly asks the user to review content quality and requested behavior; it does not claim that generic file checks prove program correctness or factual accuracy.

## Regression and recovery evidence

Tests use actual temporary filesystem operations and SQLite transactions. They cover:

- No execution without plan approval/current grants; unchecked capabilities replace old grants.
- Windows path traversal, alternate streams, reserved/hidden names, known credential material, profile/drive/home restrictions and changed-root identity.
- Exclusive new-file creation; no generated-code execution; files appearing after preview are retained.
- Interrupted writes both after successful creation and after a simulated partial disk write. Automatic replay is refused; explicit reconciliation checks the existing bytes.
- A live process owner cannot be replaced or falsely crash-recovered; stale-owner recovery revokes grants.
- Pause/resume/cancel, revoked access during drafting, bounded retries/run limits, failed verification and sticky cancellation when window-close requests pause.
- Plan/compiler rejection of unknown commands/arguments and invalid references; trusted policy adds only mandatory checks, not permissions or writes.
- Additive v5-to-v6 migration preserving multilingual chat, memories and settings with before-v6 backup.
- Native UI timers, foreground/background worker cleanup, output approval before file creation, stale selection guards, permission-choice reset and English/LTR shell.

## Data and execution limits

Schema v6 adds mission tables. Older profiles receive backups/before-v6.sqlite3 before migration. Do not reopen an upgraded profile in an older app; retain the backup for separate recovery. Migration fixtures are not an installed-version upgrade test.

Missions persist goals, plans, authorized file excerpts, drafts, intents and events independently of chat history. Personal-memory learning is not invoked. Full-profile deletion includes mission database records but not externally generated files or exports. Existing encryption protects the profile after a clean close only; data is plaintext during use and may remain after a crash. Known credential-name/content filters are conservative, not comprehensive secret detection.

Runs are sequential, limited to 12 steps, two execution attempts per step, one transient drafting retry, 20 explicit runs and a 10-minute deadline per run. Pauses do not consume a failed-attempt allowance. Grants last at most eight hours and are revoked on completion, cancellation or crash recovery. UI runs replace grants with the displayed checked choices. No persistent scheduler/service was installed.

The Python loopback guard was used; legacy chat/RAG testing also uses invalid system HTTP proxies. The OS network adapter was not disconnected and no comprehensive packet capture was performed. Independently managed runtimes, browsers and ComfyUI remain outside the Python guard.

## Release limitations retained

Clean Windows installation, upgrade and uninstall of 0.6.0 on an unrestricted account/VM remain unverified. Compilation/frozen startup are distinct from installation QA. An earlier 0.3 attempt in this managed environment failed registry/shortcut registration and rolled back; no protection was bypassed. The installer is unsigned.

GPU inference stalled in earlier 0.4 trials on this RTX 5060 Ti system; successful GPU operation is not claimed. CPU compatibility mode passed. Live ComfyUI generation, genuine vision-model quality, comprehensive accessibility/multi-monitor testing, independent security review, signing and automatic update/install/rollback remain open.

No GitHub upload, Actions run or hosted update occurred. The broader split-screen workspace, Computer Pilot/Playwright/UI Automation, Skills Hub/agent-role configuration, enhanced project decisions, Smart Inbox, Teach EVO, scheduler, Private Screen Assistant, Live Canvas and resource manager are future milestones. See AGENTIC_ROADMAP.md. Only the foundation is delivered here.

## Delivered evidence

- EVO-AI-0.6.0-evidence/frozen-smoke.json
- EVO-AI-0.6.0-evidence/real-missions-cpu.json
- EVO-AI-0.6.0-evidence/real-product-cpu.json
- EVO-AI-0.6.0-evidence/small-model-initial-failure.json
- EVO-AI-0.6.0-evidence/small-model-before-policy-checks.json
- EVO-AI-0.6.0-evidence/visual-check.json and visual-check-hidpi.json
- EVO-AI-0.6.0-evidence/build-tests-summary.txt
- EVO-AI-0.6-mission-previews, EVO-AI-0.6-previews and EVO-AI-0.6-previews-hidpi
- EVO-AI-0.6.0-artifacts.json and SHA256SUMS-0.6.0.txt

Source and standalone archives are fully CRC-read by the packaging helper. The source allowlist excludes ordinary profiles, weights, build environments and credentials; exact sizes/hashes and the source inventory are recorded in the artifact manifest.

Ollama structured-output API reference: [official documentation](https://docs.ollama.com/capabilities/structured-outputs). Implementation tests and genuine local execution are the evidence for EVO's behavior, separately from API documentation.
