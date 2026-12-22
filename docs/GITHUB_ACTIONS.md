# Windows build automation

The private repository https://github.com/theoriginaloguricap/EVO-AI exists but is deliberately empty. The user asked to finish local verification before any upload. No workflow has run and no remote artifact/release has been published.

The local .github/workflows/windows-release.yml selects Windows and CPython 3.12, installs Inno Setup if needed, invokes build/windows/build.ps1, runs pytest, verifies the pinned Ollama runtime SHA-256, performs frozen executable diagnostics and uploads the installer, SHA256SUMS.txt, build manifest and smoke report. It does not download model weights, publish releases, sign executables or enable automatic updates.

After the user authorizes a future upload, commit the source and workflow, open Actions → Windows installer build → Run workflow with version 0.3.0 (or later), or push a semantic version tag. The pinned official action refs are retained from the supplied project. Their referenced upstream revisions and the actual workflow run still need live CI validation before relying on hosted distribution.

The Updates dialog opens the repository Releases page only on an explicit user action, through the browser. No credentials are bundled. Private-repository releases require browser authentication. Signed automatic update/rollback needs additional implementation and QA.
