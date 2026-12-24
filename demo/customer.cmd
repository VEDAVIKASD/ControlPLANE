@echo off
setlocal
cd /d "%~dp0.."
where node >nul 2>&1 || goto missing
if not exist .venv-win\Scripts\python.exe (
  py -3 -m venv .venv-win || goto missing
)
call .venv-win\Scripts\activate.bat
python -c "import aiosqlite,pytest,uvicorn,fastapi,asyncpg,pyotp,cryptography,httpx,argon2,sqlalchemy,yaml,dotenv" 2>nul || (
  python -m pip install -e ".[dev]" || goto failed
)
if not exist showcase\node_modules\.bin\next.cmd (
  call npm ci --prefix showcase --no-audit --no-fund || goto failed
)
set PYTHONUTF8=1
python -m demo.rehearsal
if errorlevel 1 goto failed
exit /b
:missing
echo Please install Python 3.12 with the py launcher and Node.js 24.
:failed
pause
exit /b 1
