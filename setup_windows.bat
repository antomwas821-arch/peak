@echo off
cd /d "%~dp0"
echo Setting up SunPeak Solar full-stack application...
py -m venv .venv
if errorlevel 1 goto error
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto error
if not exist .env (
  copy .env.example .env >nul
  powershell -NoProfile -Command "$s=[guid]::NewGuid().ToString('N')+[guid]::NewGuid().ToString('N'); (Get-Content '.env') -replace 'replace-with-a-long-random-secret',$s | Set-Content '.env'"
)
echo.
echo Setup complete. Next create your admin account with:
echo .venv\Scripts\python.exe -m flask --app app create-admin
echo Then start the app with run_windows.bat
pause
exit /b 0
:error
echo Setup failed. Check that Python is installed and that this computer has internet access to install packages.
pause
exit /b 1
