@echo off
cd /d "%~dp0"
echo Sentinel will be available at http://127.0.0.1:8765
echo Keep this window open while using the prototype. Press Ctrl+C to stop.
if exist "..\..\.venv\Scripts\python.exe" (
  "..\..\.venv\Scripts\python.exe" -m http.server 8765 --bind 127.0.0.1 --directory "%~dp0."
) else (
  py -3 -m http.server 8765 --bind 127.0.0.1 --directory "%~dp0."
)
pause
