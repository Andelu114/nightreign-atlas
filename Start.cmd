@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto setup
where py >nul 2>nul
if not errorlevel 1 (
    py -3.13 -m venv .venv
) else (
    python -m venv .venv
)
if errorlevel 1 goto fail
:setup
if not exist ".venv\atlas-38.ready" (
    "%PY%" -m pip install --only-binary=:all: -r requirements.txt || goto fail
    "%PY%" setup_assets.py || goto fail
    "%PY%" -E -s -c "from atlas_core import Reader; Reader()" || goto fail
    echo ready>".venv\atlas-38.ready"
)
start "" ".venv\Scripts\pythonw.exe" -E -s "atlas.pyw"
exit /b 0
:fail
echo Setup failed. Check Python 3.13 x64 and network access. See README.md.
pause
exit /b 1
