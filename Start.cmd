@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PY=.venv\Scripts\python.exe"
set "UV=.atlas-tools\uv\uv.exe"
set "UV_PYTHON_INSTALL_DIR=%CD%\.atlas-tools\python"
set "UV_CACHE_DIR=%CD%\.atlas-tools\cache"
set "UV_NO_PROGRESS=1"
if exist "%PY%" goto setup
where py >nul 2>nul && py -3.13 -c "import struct; assert struct.calcsize('P')==8" >nul 2>nul && goto pylauncher
where python >nul 2>nul && python -c "import sys,struct; assert sys.version_info[:2]==(3,13) and struct.calcsize('P')==8" >nul 2>nul && goto python
echo No x64 Python 3.13 found. Fetching verified uv and private Python into .atlas-tools ...
if not exist ".atlas-tools" mkdir ".atlas-tools"
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; function ReadDigest($path){[BitConverter]::ToString([System.Security.Cryptography.SHA256]::Create().ComputeHash([IO.File]::ReadAllBytes($path))).Replace('-','')}; $d=Join-Path (Get-Location).Path '.atlas-tools'; $z=Join-Path $d 'uv.zip'; $h='28cbe5d30907a774bfe27a517a39b494ec6f7d3816bda8bbf6f9645490449182'; if(!(Test-Path -LiteralPath $z) -or (ReadDigest $z) -ne $h){Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/astral-sh/uv/releases/download/0.9.18/uv-x86_64-pc-windows-msvc.zip' -OutFile $z}; if((ReadDigest $z) -ne $h){throw 'uv checksum mismatch'}; Add-Type -AssemblyName System.IO.Compression.FileSystem; $dst=Join-Path $d 'uv'; [void][IO.Directory]::CreateDirectory($dst); $a=[IO.Compression.ZipFile]::OpenRead($z); try{[IO.Compression.ZipFileExtensions]::ExtractToFile($a.GetEntry('uv.exe'),(Join-Path $dst 'uv.exe'),$true)}finally{$a.Dispose()}" || goto fail
"%UV%" --no-config venv --managed-python --python 3.13.11 .venv || goto fail
goto setup
:pylauncher
py -3.13 -m venv .venv || goto fail
goto setup
:python
python -m venv .venv || goto fail
:setup
if exist ".venv\atlas-390.ready" if exist "src\nightreign_overlay\plugins\map_detect\detector.py" goto run
echo Preparing Atlas 3.9.0 ...
if exist "%UV%" (
    "%UV%" --no-config pip install --python "%PY%" --only-binary :all: -r requirements.txt || goto fail
) else (
    "%PY%" -m pip install --only-binary=:all: -r requirements.txt || goto fail
)
if exist "upstream.zip" (
    "%PY%" -E -s setup_assets.py --archive upstream.zip || goto fail
) else (
    "%PY%" -E -s setup_assets.py || goto fail
)
"%PY%" -E -s -c "from atlas_core import Reader; Reader(); import atlas_coop, atlas_hall" || goto fail
echo ready>".venv\atlas-390.ready"
:run
if /i "%~1"=="--check" (
    "%PY%" -E -s -c "from atlas_core import Reader; from atlas_vision import Banner; import atlas_coop,atlas_hall; assert len(Reader().det.info.patterns)>0 and Banner().templates; print('Atlas 3.9.0 OK')" || goto fail
    exit /b 0
)
start "" ".venv\Scripts\pythonw.exe" -E -s "atlas.pyw"
exit /b 0
:fail
echo Setup failed. Check GitHub, PyPI and write access. See README.md.
if /i not "%~1"=="--check" pause
exit /b 1
