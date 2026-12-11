@echo off
cd /d "%~dp0"
py -3.13 -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
