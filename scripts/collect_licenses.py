"""Retain installed dependency notices alongside the dynamically linked bundle."""
from __future__ import annotations
import importlib.metadata as metadata
import json
import shutil
import sys
from pathlib import Path

def collect(destination: Path):
    destination.mkdir(parents=True, exist_ok=True)
    manifest = []
    packages = ('PySide6','PySide6_Essentials','PySide6_Addons','shiboken6','cryptography','cffi','pycparser','psutil','pypdf')
    for package in packages:
        distribution = metadata.distribution(package)
        manifest.append({'name':package,'version':distribution.version,'license':distribution.metadata.get('License-Expression') or distribution.metadata.get('License')})
        for entry in distribution.files or []:
            name = Path(entry).name.lower()
            if any(word in name for word in ('license','copying','notice')):
                original = Path(distribution.locate_file(entry))
                if original.is_file():
                    target = destination/package/Path(entry).name
                    target.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copy2(original,target)
    python_license = Path(sys.base_prefix)/'LICENSE.txt'
    if python_license.is_file():
        shutil.copy2(python_license,destination/'CPython-LICENSE.txt')
    (destination/'components.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')

if __name__ == '__main__':
    collect(Path(__file__).resolve().parents[1]/'third_party/python')
