# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller onedir bundle. Run from the repository root on Windows."""
from pathlib import Path
import os
from PyInstaller.utils.hooks import collect_all

ROOT = Path(os.environ.get("EVO_AI_PROJECT_ROOT", Path(SPECPATH).resolve().parents[1])).resolve()
RUNTIME = ROOT / "build" / "windows" / "runtime" / "ollama"
if not (RUNTIME / "ollama.exe").is_file():
    raise SystemExit(f"Expected the verified Ollama sidecar at {RUNTIME / 'ollama.exe'}")

# PyInstaller's Qt hooks gather the matching PySide6/Qt binaries; explicit
# hidden imports cover modules used through Qt's plugin loading.
crypto_datas, crypto_binaries, crypto_hiddenimports = collect_all("cryptography")
datas = [
    (str(ROOT / "models.json"), "."),
    (str(ROOT / "assets" / "hf-metadata.json"), "assets"),
    (str(ROOT / "version.json"), "."),
    (str(ROOT / "update-source.json"), "."),
    (str(ROOT / "assets" / "evo-ai-icon-512.png"), "assets"),
    (str(ROOT / "assets" / "fonts"), "assets/fonts"),
    (str(ROOT / "LICENSE"), "licenses"),
    (str(ROOT / "THIRD_PARTY_NOTICES.md"), "licenses"),
    (str(ROOT / "third_party" / "OLLAMA-LICENSE.txt"), "licenses"),
    (str(ROOT / "third_party" / "python"), "licenses/python"),
] + crypto_datas
hiddenimports = [
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "shiboken6",
] + crypto_hiddenimports

analysis = Analysis(
    [str(ROOT / "backend" / "main.py")],
    pathex=[str(ROOT)],
    binaries=crypto_binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["tkinter", "unittest", "pydoc_data"],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(analysis.pure)
exe = EXE(
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="EVO AI",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    icon=str(ROOT / "assets" / "evo-ai.ico"),
    version=str(Path(os.environ.get("EVO_AI_VERSION_FILE", ROOT / "build" / "windows" / "version_info.txt"))),
)
coll = COLLECT(
    exe,
    analysis.binaries,
    analysis.datas,
    # Keep the independently built sidecar intact. Passing its GPU DLLs through
    # Analysis reclassifies them as application dependencies and duplicates
    # more than a gigabyte of libraries at the Qt/Python bundle root.
    Tree(str(RUNTIME), prefix="runtime/ollama", typecode="DATA"),
    strip=False,
    upx=False,
    upx_exclude=[],
    name="EVO AI",
)
