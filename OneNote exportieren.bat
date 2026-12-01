@echo off
chcp 65001 >nul
rem OneNote-Abschnitt (.one) -> HTML + Bilder
rem Doppelklick: Fenster zum Auswaehlen von Datei und Zielordner.
rem Eine .one-Datei auf diese Datei ziehen: Fenster mit vorausgefuellter Datei.
rem Mehrere .one-Dateien darauf ziehen: alle direkt exportieren (neben die jeweilige Datei).
set "PYW=pythonw"
set "PY=python"
where pythonw >nul 2>nul || set "PYW=pyw"
where python >nul 2>nul || set "PY=py"
if "%~1"=="" (
  start "" %PYW% "%~dp0onenote_export.py"
  exit /b
)
if "%~2"=="" (
  start "" %PYW% "%~dp0onenote_export.py" "%~f1" --gui
  exit /b
)
for %%F in (%*) do %PY% "%~dp0onenote_export.py" "%%~fF" --open
pause
