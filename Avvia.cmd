@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "PY=.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Creazione ambiente locale con Python 3.12 x64...
  py -3.12 -c "import sys" >nul 2>&1
  if errorlevel 1 (
    python -c "import sys; sys.exit(sys.version_info[:2]!=(3,12))" || goto :python
    python -m venv .venv || goto :error
  ) else (
    py -3.12 -m venv .venv || goto :error
  )
)
"%PY%" -c "import sys,struct; sys.exit(0 if sys.version_info[:2]==(3,12) and struct.calcsize('P')==8 else 1)" || goto :python
if not exist ".venv\lgs-1.5.0.ready" goto :setup
if not exist "lgs_audio.dll" goto :setup
goto :run

:setup
echo Installazione delle dipendenze in .venv e compilazione del motore audio...
"%PY%" -m pip install --only-binary=:all: -r requirements.txt ziglang==0.14.1 || goto :error
"%PY%" -m ziglang cc -std=c11 -O3 -s -Wall -Wextra -Werror -shared live.c -o lgs_audio.dll || goto :error
"%PY%" -c "import editor,studio_mcp; print('Litti Garage Studio pronto.')" || goto :error
echo 1.5.0>".venv\lgs-1.5.0.ready"

:run
if /i "%~1"=="--verifica" (
  "%PY%" -c "import editor,studio_mcp; print('Verifica completata.')" || goto :error
  exit /b 0
)
"%PY%" editor.py || goto :error
exit /b 0

:python
echo Installa Python 3.12 per Windows x64 con il launcher py e riprova.
:error
echo Avvio non riuscito. Controlla il messaggio qui sopra.
if /i not "%~1"=="--verifica" pause
exit /b 1
