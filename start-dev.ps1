# TailGuard Local Dev Launcher (Windows PowerShell)
# Starts FastAPI backend on :8000 and Next.js Mission Control on :3000 in separate windows.

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Starting TailGuard FastAPI Backend on http://localhost:8000 ..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\backend'; uv run uvicorn app.main:app --reload --port 8000"

Write-Host "Starting TailGuard Web Mission Control on http://localhost:3000 ..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\web'; npm.cmd run dev"

