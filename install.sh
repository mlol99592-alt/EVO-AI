#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
mkdir -p data
python -c 'from backend.hardware import detect; print("EVO AI setup OK —", detect().get("os"))'
python -m pytest -q
if ! command -v ollama >/dev/null 2>&1; then echo 'Ollama was not found. Install it separately from https://ollama.com/download; no software or model was downloaded automatically.'; fi
echo 'Setup complete. Run ./run.sh'
