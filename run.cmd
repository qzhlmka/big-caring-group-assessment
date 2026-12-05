@echo off
rem Start the combined site on Windows (see run.ps1). Usage: run   or   run -Port 9000
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run.ps1" %*
