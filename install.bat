@echo off
setlocal
cd /d "%~dp0"
py -3 -m venv .venv
if errorlevel 1 exit /b 1
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt
if errorlevel 1 exit /b 1
if not exist data mkdir data
python -c "from backend.hardware import detect; print('EVO AI setup OK —', detect().get('os'))"
python -m pytest -q
if errorlevel 1 exit /b 1
where ollama >nul 2>nul
if errorlevel 1 echo Ollama was not found. Install it separately from https://ollama.com/download. Nothing was downloaded automatically.
echo Setup complete. Run run.bat
