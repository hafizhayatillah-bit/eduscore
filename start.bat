@echo off
title EduScore - Startup
color 0A

echo ============================================================
echo   EduScore AI - Starting Services
echo ============================================================
echo.

:: ── 1. Ollama ─────────────────────────────────────────────────
echo [1/4] Starting Ollama...
tasklist /FI "IMAGENAME eq ollama.exe" 2>nul | find /I "ollama.exe" >nul
if %errorlevel% neq 0 (
    start "" "ollama" serve >nul 2>&1
    timeout /t 3 /nobreak >nul
    echo   [OK] Ollama started di http://localhost:11434
) else (
    echo   [OK] Ollama sudah running di http://localhost:11434
)
echo.

:: ── 2. Docker / PostgreSQL ────────────────────────────────────
echo [2/4] Starting PostgreSQL (pgvector)...
set DOCKER="C:\Program Files\Docker\Docker\resources\bin\docker.exe"

%DOCKER% start eduscore-pgvector >nul 2>&1
if %errorlevel% neq 0 (
    echo   [WARN] Container belum ada, membuat baru...
    %DOCKER% run -d --name eduscore-pgvector ^
        -e POSTGRES_USER=eduscore ^
        -e POSTGRES_PASSWORD=eduscore ^
        -e POSTGRES_DB=eduscore ^
        -p 5432:5432 ^
        pgvector/pgvector:pg17 >nul 2>&1
)
echo   [OK] PostgreSQL running di localhost:5432
echo.

:: ── 2b. Tunggu PostgreSQL siap ───────────────────────────────
echo   Menunggu PostgreSQL siap...
:wait_pg
%DOCKER% exec eduscore-pgvector pg_isready -U eduscore >nul 2>&1
if %errorlevel% neq 0 (
    timeout /t 2 /nobreak >nul
    goto wait_pg
)
echo   [OK] PostgreSQL siap menerima koneksi
echo.

:: ── 3. Backend FastAPI ────────────────────────────────────────
echo [3/4] Starting Backend (FastAPI)...
start "EduScore Backend" cmd /k "cd /d d:\eduscore && .venv\Scripts\activate && python -m uvicorn backend.main:app --reload --port 8000"
timeout /t 3 /nobreak >nul
echo   [OK] Backend running di http://localhost:8000
echo   [OK] API Docs: http://localhost:8000/docs
echo.

:: ── 4. Frontend HTTP Server ───────────────────────────────────
echo [4/4] Starting Frontend (HTTP Server)...
start "EduScore Frontend" cmd /k "cd /d d:\eduscore && .venv\Scripts\activate && python -m http.server 5500"
timeout /t 2 /nobreak >nul
echo   [OK] Frontend running di http://localhost:5500
echo.

:: ── 5. Buka browser ──────────────────────────────────────────
echo Opening browser...
timeout /t 2 /nobreak >nul
start http://localhost:5500

echo.
echo ============================================================
echo   Semua service aktif!
echo   Frontend : http://localhost:5500
echo   Backend  : http://localhost:8000
echo   API Docs : http://localhost:8000/docs
echo   Ollama   : http://localhost:11434
echo   Models   : qwen2.5:14b  +  nomic-embed-text
echo ============================================================
echo.
echo Tekan tombol apapun untuk menutup window ini...
pause >nul
