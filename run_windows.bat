@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Create the virtual environment first: py -m venv .venv
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
pause
