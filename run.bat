@echo off
REM ===== fingerbreak — Windows launcher =====
REM Dobel-klik file ini ATAU fingerbreak.exe untuk buka GUI.
REM
REM CLI:
REM   run.bat probe lagu.mp3
REM   run.bat break lagu.mp3 -o out.mp3 -l medium
REM   run.bat verify lagu.mp3 out.mp3

setlocal
cd /d "%~dp0"

set EXEGUI=%~dp0fingerbreak.exe
set EXECLI=%~dp0fingerbreak-cli.exe

REM --- CLI mode (ada argumen) ---
if not "%~1"=="" (
  if exist "%EXECLI%" (
    "%EXECLI%" %*
  ) else if exist "%EXEGUI%" (
    "%EXEGUI%" %*
  ) else (
    python fingerbreak.py %*
  )
  goto :end
)

REM --- GUI mode (dobel-klik) ---
if exist "%EXEGUI%" (
  start "" "%EXEGUI%"
) else (
  echo [run] buka GUI ^(mode python^)...
  python fingerbreak_gui.py
  if errorlevel 1 (
    echo.
    echo [!] GUI gagal start. Coba CLI: run.bat probe lagu.mp3
    pause
  )
)

:end
endlocal
