# EVO Missions — foundation (0.6)

Missions turn a goal into a reviewed local plan, run supported tools, record evidence and deliver files. This is Milestone 1 of the agentic-workspace roadmap. Existing chat, models, RAG, memories, workspace tools and the managed runtime remain available.

## Start a mission

1. Open Missions → New mission. Describe the goal and input filenames in any supported language, choose a specific working folder, optionally associate a project, and choose an installed local model.
2. AI planning uses Ollama structured output and a validated allowlist. It uses declarative plans rather than model-specific native function calls; native tool-calling support is not assumed. The structured-output request must succeed and pass validation. It does not inspect the folder while planning. Trusted policy adds visible mandatory file checks to a valid model proposal when omitted; it never adds file writes, input paths, permissions or unsupported tools. Other invalid proposals get at most one repair attempt, then fail visibly. If input filenames or capabilities are missing, the plan should ask questions. Update goal lets you answer questions and replan before any steps have executed. An invalid plan fails visibly and never executes.
3. Review the summary and steps. Plan details exposes the declarative JSON for advanced users. The File inventory recipe is a deterministic built-in plan, explicitly labeled as requiring no model.
4. Select Read files and, when needed, Create new files. Approve plan & run applies exactly those scope choices to this task. It grants no shell, network, application or credential capability.
5. Execution runs in a Qt worker. Before each new file, select its pending step to inspect its exact path, content and SHA-256, then Approve output & continue. Existing files are never overwritten.
6. Completed means all approved steps and declared file checks passed. Inspect the actual results and expandable activity log. Export evidence saves the full history and stored excerpts to a new JSON file chosen by you.

The primary destinations are Chat, Missions and Workspace (the existing project manager). Secondary tools are under Tools; Settings remains accessible. The broader split-screen project workspace is the next milestone, not a completed feature.

## Supported tools

| Tool | Real behavior | Limits |
| --- | --- | --- |
| list_files | List visible entries of one authorized directory | Nonrecursive; at most 200 results and 500 scanned entries; linked/hidden/protected entries excluded |
| read_text | Read authorized UTF-8 text/code | Regular files only; at most 256 KB; known credential names/patterns excluded |
| draft_text | Draft using the selected local model and prior step results | Up to six prior sources; bounded context and 64 KB output; reference text is untrusted |
| create_text | Preview then create a new text artifact | Existing parent directory; 1–64,000 UTF-8 bytes; exclusive creation; no overwrite, deletion or execution |
| verify_file | Reopen/check an artifact, record size/hash and required text | Nonempty UTF-8, JSON syntax for .json, approved-write hash and literal text checks |

Supported outputs: TXT, Markdown, CSV, JSON, Python, JavaScript, TypeScript, HTML and CSS. Generated code is text only. Program tests, factual correctness, document rendering and other semantic claims are not verified by the generic file checker. Every created output must have a later verify_file step, and created revisions are checked again before completion.

Excel/PDF extraction, images, browsers, Windows applications, arbitrary commands, packages, downloads, file replacement and deletion are unavailable as mission tools. The existing Documents, Code and Image Studio features keep their own capabilities; Missions does not pretend to orchestrate them yet.

## State, limits and recovery

States: Planning, Ready, Running, Waiting for Approval, Paused, Completed, Failed and Cancelled. A validated plan still needs explicit approval before running. Plans with unanswered questions cannot run. Pause/Cancel stop local generation and are observed at tool boundaries; an in-progress small file write finishes or retains an uncertain durable intent. Cancel retains already-created outputs and their history.

- Up to 12 linear steps, two execution attempts per step, one bounded retry for a transient local drafting error, 20 explicit runs per mission and a 10-minute run deadline. Local HTTP requests also have bounded timeouts and cancellation.
- One process-owned mission slot covers planning and execution. A second executor cannot take over a live owner. Roles use the selected model sequentially; this is not a parallel agent team.
- SQLite records a write intent and approved hash before exclusive file creation. If the process dies before the result is committed, recovery pauses the mission and revokes task grants. It never retries that write automatically.
- Verify interrupted output explicitly compares the existing file to the recorded hash without writing. A matching file can be reconciled and remaining checks resumed. Missing/changed uncertain outputs remain blocked; review manually or create a new mission. There is no universal rollback promise.
- Executed plans are immutable. Changing an unexecuted plan invalidates its approval and grants. Failed checks remain visible; a failed check never produces Completed.

## Permissions and private data

Read/create grants apply only to one mission and selected directory, expire after at most eight hours, and can be revoked immediately. They are revoked at completion, cancellation or crash recovery. Each UI run replaces old grants with the checked choices. Drive roots, the home directory, the EVO profile, hidden/known credential directories, linked paths, traversal, Windows alternate streams and reserved filenames are refused. Replacing the granted root invalidates its recorded filesystem identity.

These are application capability checks, **not an OS sandbox**. A malicious concurrent process running as the same user is outside this boundary; filesystem checks are not a claim of protection against every path race. Credential detection is conservative and incomplete; choose folders that are appropriate for the task. No third-party scripts are loaded.

Mission goals, plans, file excerpts, drafts, write intents, hashes and events persist in the local profile independently of Automatically save conversations. This is disclosed at mission creation. Personal-memory learning is not invoked by Missions. Existing clean-close profile encryption includes these SQLite records; plaintext/crash/backup limitations remain. Exports and generated files outside the profile are not removed by profile deletion. Evidence exports can contain private excerpts.

User instructions determine the objective. Retrieved file text and tool output cannot add tools, grant permissions, change the plan or execute commands. Local model capability/remote metadata is checked; unsupported structured output fails visibly. Independent Ollama networking and OS-disconnected verification retain the existing documented limitations.

## Architecture and QA

backend/missions separates schema, plan validation, repository/state, capabilities, local model planning, file tools and orchestration. The public application architecture remains Python/PySide6 with SQLite and Ollama. No orchestration framework or additional dependency was required for this bounded foundation. Schema v6 adds mission tables and takes backups/before-v6.sqlite3 before upgrading an older profile; old chat/memory/settings are retained.

ui/missions_page.py owns native presentation and uses the window's existing worker lifecycle. Database reads and execution run in workers; UI controls and previews stay on the Qt thread. Closing the window pauses active mission work before runtime/data cleanup. Chat and mission inference are gated against each other. Broader scheduling across all optional tools is future resource-manager work.

Regression tests cover real filesystem writes, preview approval, missing/revoked grants, concurrent execution, migration retention, write/crash reconciliation, path restrictions, bounded retries, failed verification, multilingual data, worker cleanup and native UI responsiveness. scripts/validate_missions.py exercises actual local planning/drafting with preinstalled weights and a disposable Qt profile. See RELEASE_VERIFICATION.md for results and limitations; fixture tests alone do not establish genuine inference or desktop automation.
