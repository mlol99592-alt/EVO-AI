# Third-party notices

- Noto Sans, Noto Sans Arabic and Noto Sans Mono are bundled from the official Google Fonts repository under the SIL Open Font License 1.1. The license is included at `assets/fonts/NotoSans-OFL.txt`, `NotoSansArabic-OFL.txt` and `NotoSansMono-OFL.txt`. Source: https://github.com/google/fonts/tree/main/ofl

EVO AI is MIT-licensed. This notice lists runtime/build components currently selected for the Windows release configuration; it does not replace upstream license texts or model-specific licenses.

- **Ollama v0.40.16 Windows runtime** — upstream source is MIT licensed by Ollama. The Windows package is retrieved from the official GitHub release and SHA-256 verified during the Windows build. Preserve any upstream `LICENSE`/`NOTICE` files found in the archive and include the upstream license text in the installer. The standalone package may contain backend/vendor binaries with separate terms; inspect the archive's notices before any public/commercial redistribution.
- **Qt for Python / PySide6 6.8.3** — Community Edition is offered under LGPLv3/GPLv3; a commercial Qt license is a separate option. The application uses the published PySide6 wheels and dynamically loads Qt libraries. Include the applicable upstream notices and preserve the ability to replace compatible LGPL libraries. Review Qt's current compliance guide before commercial distribution.
- **PyInstaller 6.22.3** — GPLv2-or-later with a bootloader exception for generated bundles, plus Apache-2.0 for certain files. Its exception permits packaging applications under a different license subject to dependency licenses.
- **psutil 6.1.1** — BSD 3-Clause.
- **pypdf 7.0.1** — BSD 3-Clause.
- **Inno Setup** — installer compiler, not a Python runtime dependency; its binary redistribution terms require retaining the upstream notices/website addresses.
- **Models** — every model has an independent license and terms in `models.json`; the user must review those terms before use or redistribution.

- **Noto Sans CJK SC Regular** — bundled under SIL Open Font License 1.1 from the official Noto CJK repository. Full CJK character coverage supports Japanese, Chinese and Korean content; regional glyph variants may follow the SC default. License: `assets/fonts/NotoSansCJK-OFL.txt`. Source: https://github.com/notofonts/noto-cjk/tree/main/Sans

## Upstream references

- Ollama MIT license: https://github.com/ollama/ollama/blob/v0.40.16/LICENSE
- Ollama v0.40.16 Windows archive/checksum: https://github.com/ollama/ollama/releases/expanded_assets/v0.40.16
- Qt for Python licensing: https://doc.qt.io/qtforpython-6/commercial/index.html
- PyInstaller licensing: https://pyinstaller.org/en/stable/license.html
- psutil license: https://github.com/giampaolo/psutil/blob/master/LICENSE
- Inno Setup license: https://jrsoftware.org/files/is/license.txt
