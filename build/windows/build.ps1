[CmdletBinding()]
param(
    [string]$AppVersion = "0.6.0",
    [string]$PythonExe = "",
    [string]$InnoCompiler = "",
    [switch]$RefreshOllama
)
$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $Root
if ($AppVersion -notmatch '^\d+\.\d+\.\d+$') { throw "AppVersion must use MAJOR.MINOR.PATCH, for example 0.2.1." }

if ($env:OS -ne "Windows_NT") { throw "This script must run on Windows; PyInstaller does not cross-compile Windows binaries." }
if (-not $PythonExe) {
    $PythonExe = (Get-Command python -ErrorAction Stop).Source
}
$pythonVersion = & $PythonExe -c "import sys, struct; assert struct.calcsize('P') == 8; print(f'{sys.version_info.major}.{sys.version_info.minor}')" 2>$null
if ($LASTEXITCODE -ne 0 -or $pythonVersion.Trim() -ne "3.12") { throw "Use -PythonExe with CPython 3.12 x64 on the build machine." }

function Remove-BuildPath([string]$Target) {
    $resolved = [System.IO.Path]::GetFullPath($Target)
    if (-not $resolved.StartsWith($Root + [System.IO.Path]::DirectorySeparatorChar, [System.StringComparison]::OrdinalIgnoreCase)) { throw "Refusing cleanup outside project: $resolved" }
    if (Test-Path -LiteralPath $resolved) { Remove-Item -LiteralPath $resolved -Recurse -Force }
}

$Lock = Get-Content (Join-Path $PSScriptRoot "runtime-lock.json") -Raw | ConvertFrom-Json
$RuntimeRoot = Join-Path $PSScriptRoot "runtime\ollama"
$RuntimeExe = Join-Path $RuntimeRoot "ollama.exe"
$RuntimeMarker = Join-Path $RuntimeRoot ".release-version"
$runtimeMatchesLock = (Test-Path $RuntimeMarker) -and ((Get-Content $RuntimeMarker -Raw).Trim() -eq $Lock.version)
if ($RefreshOllama -or -not (Test-Path $RuntimeExe) -or -not $runtimeMatchesLock) {
    $RuntimeParent = Split-Path $RuntimeRoot -Parent
    New-Item -ItemType Directory -Force -Path $RuntimeParent | Out-Null
    $Archive = Join-Path $RuntimeParent $Lock.asset
    $Stage = Join-Path $RuntimeParent "ollama-extract"
    foreach ($target in @($Archive,$Stage,$RuntimeRoot)) { Remove-BuildPath $target }
    Write-Host "Downloading pinned Ollama $($Lock.version) Windows runtime (~1.51 GB)..."
    Invoke-WebRequest -Uri $Lock.download_url -OutFile $Archive
    $actual = (Get-FileHash -Algorithm SHA256 $Archive).Hash.ToLowerInvariant()
    if ($actual -ne $Lock.sha256) { Remove-BuildPath $Archive; throw "Ollama archive SHA-256 mismatch: $actual" }
    New-Item -ItemType Directory -Force -Path $Stage,$RuntimeRoot | Out-Null
    Expand-Archive -LiteralPath $Archive -DestinationPath $Stage -Force
    $candidate = Get-ChildItem -Path $Stage -Filter "ollama.exe" -File -Recurse | Select-Object -First 1
    if (-not $candidate) { throw "The verified archive did not contain ollama.exe; stop and review the upstream package layout." }
    # Keep the archive's relative directory layout intact. Runtime dependencies
    # may be beside ollama.exe or in sibling folders.
    Get-ChildItem -LiteralPath $Stage -Force | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination $RuntimeRoot -Recurse -Force
    }
    if (-not (Test-Path $RuntimeExe)) {
        Get-ChildItem -LiteralPath $candidate.Directory.FullName -Force | ForEach-Object {
            Copy-Item -LiteralPath $_.FullName -Destination $RuntimeRoot -Recurse -Force
        }
    }
    if (-not (Test-Path $RuntimeExe)) { throw "ollama.exe was not found at the expected runtime root after extraction." }
    Set-Content -Path $RuntimeMarker -Value $Lock.version -NoNewline -Encoding ascii
    foreach ($target in @($Archive,$Stage)) { Remove-BuildPath $target }
}

$Venv = Join-Path $Root ".build-windows-venv"
if (-not (Test-Path (Join-Path $Venv "Scripts\python.exe"))) { & $PythonExe -m venv $Venv; if ($LASTEXITCODE -ne 0) { throw "Creating build environment failed." } }
$Python = Join-Path $Venv "Scripts\python.exe"
& $Python -m pip install --disable-pip-version-check -r (Join-Path $Root "requirements-build-windows.txt")
if ($LASTEXITCODE -ne 0) { throw "Installing pinned build dependencies failed." }
& $Python (Join-Path $Root "scripts\collect_licenses.py")
if ($LASTEXITCODE -ne 0) { throw "Collecting dependency notices failed." }
& $Python -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed; refusing to package." }

$env:EVO_AI_PROJECT_ROOT = $Root
$Dist = Join-Path $Root "dist"
$Work = Join-Path $Root "build\pyinstaller-work"
New-Item -ItemType Directory -Force -Path $Work | Out-Null
$parts = @($AppVersion.Split('.') | ForEach-Object { [int]$_ })
while ($parts.Count -lt 4) { $parts += 0 }
$tuple = ($parts | Select-Object -First 4) -join ', '
$versionInfo = Get-Content (Join-Path $PSScriptRoot "version_info.txt") -Raw
$versionInfo = $versionInfo.Replace('filevers=(0, 2, 0, 0)', "filevers=($tuple)")
$versionInfo = $versionInfo.Replace('prodvers=(0, 2, 0, 0)', "prodvers=($tuple)")
$versionInfo = $versionInfo.Replace("'0.2.0'", "'$AppVersion'")
$env:EVO_AI_VERSION_FILE = Join-Path $Work "version_info.generated.txt"
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($env:EVO_AI_VERSION_FILE, $versionInfo, $utf8NoBom)
[System.IO.File]::WriteAllText((Join-Path $Root "version.json"), ('{"version":"' + $AppVersion + '"}'), $utf8NoBom)
& $Python -m PyInstaller --noconfirm --clean --distpath $Dist --workpath $Work (Join-Path $PSScriptRoot "EVO-AI.spec")
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }

$Bundle = Join-Path $Dist "EVO AI"
if (-not (Test-Path (Join-Path $Bundle "EVO AI.exe"))) { throw "PyInstaller bundle missing EVO AI.exe." }
$smokeReport = Join-Path $Dist "frozen-smoke.json"
$env:QT_QPA_PLATFORM = "offscreen"
$smoke = Start-Process -FilePath (Join-Path $Bundle "EVO AI.exe") -ArgumentList @('--self-test','--report',('"' + $smokeReport + '"')) -WindowStyle Hidden -PassThru
if (-not $smoke.WaitForExit(90000)) { Stop-Process -Id $smoke.Id; throw "Packaged application smoke test timed out." }
if ($smoke.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $smokeReport)) { throw "Packaged application smoke test failed." }
$smokeResult = Get-Content -LiteralPath $smokeReport -Raw | ConvertFrom-Json
if (-not $smokeResult.passed) { throw "Packaged application did not pass diagnostics." }
$env:EVO_AI_BUNDLE_DIR = $Bundle
$env:EVO_AI_OUTPUT_DIR = Join-Path $Dist "installer"
$env:EVO_AI_APP_VERSION = $AppVersion
$Iscc = $InnoCompiler
if (-not $Iscc) { $Iscc = (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source }
if (-not $Iscc) {
    $candidates = @("$env:ProgramFiles\Inno Setup 7\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 7\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe")
    $Iscc = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $Iscc) { throw "Install Inno Setup 7 (or 6) on the build machine; the end user only receives the generated setup EXE." }
& $Iscc (Join-Path $PSScriptRoot "EVO-AI.iss")
if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed." }
$Installer = Join-Path $env:EVO_AI_OUTPUT_DIR "EVO-AI-Setup.exe"
if (-not (Test-Path $Installer)) { throw "Expected setup file not found: $Installer" }
$hash = (Get-FileHash -Algorithm SHA256 $Installer).Hash.ToLowerInvariant()
Set-Content -LiteralPath (Join-Path $env:EVO_AI_OUTPUT_DIR "SHA256SUMS.txt") -Value "$hash  EVO-AI-Setup.exe" -Encoding ascii
Write-Host "Build complete: $Installer"
Write-Host "SHA-256: $hash"
Write-Host "The installer contains a large AI runtime; model weights are downloaded separately only after the user confirms in the app."
