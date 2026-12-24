#!/usr/bin/env bash
# Run from a clean checkout in Linux or WSL2. No hosted configuration needed.
set -eu
cd "$(dirname "$0")/.."
case ${1:-} in
  customer|staff) ;;
  *) echo 'Use bash demo/start.sh customer or bash demo/start.sh staff'; exit 2 ;;
esac
umask 077
if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
source .venv/bin/activate
if ! python -c 'import fastapi,aiosqlite,pyotp,asyncpg,pytest,httpx,uvicorn,cryptography,argon2,sqlalchemy,yaml,dotenv' 2>/dev/null; then
  python -m pip install -e '.[dev]'
fi
if [ "$1" = customer ]; then
  if [ ! -x showcase/node_modules/.bin/next ]; then npm ci --prefix showcase --no-audit --no-fund; fi
  exec python -m demo.rehearsal
fi
if [ ! -f staff/dist/index.html ]; then
  npm ci --prefix staff --no-audit --no-fund
  npm run build --prefix staff
fi
if ! python -c 'import playwright' 2>/dev/null; then python -m pip install playwright; fi
if [ -z "${CHROMIUM:-}" ]; then
  if [ ! -x "$(python -c 'from playwright.sync_api import sync_playwright; p=sync_playwright().start(); print(p.chromium.executable_path); p.stop()')" ]; then
    python -m playwright install chromium
  fi
fi
if [ -z "${PG_BIN:-}" ]; then
  PG_BIN="$(pg_config --bindir 2>/dev/null || true)"
  if [ ! -x "$PG_BIN/initdb" ]; then
    if [ "$(uname -m)" != x86_64 ]; then echo 'Set PG_BIN to a local PostgreSQL bin directory.'; exit 1; fi
    PG_BIN="$PWD/.venv/node_modules/@embedded-postgres/linux-x64/native/bin"
    if [ ! -x "$PG_BIN/initdb" ]; then
      npm install --prefix .venv --no-audit --no-fund @embedded-postgres/linux-x64@19.0.0-beta.20
    fi
  fi
fi
export PG_BIN
exec bash tests/ops-postgres.sh python -m demo.staff_lab "${@:2}"
