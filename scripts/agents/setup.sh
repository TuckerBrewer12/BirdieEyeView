#!/usr/bin/env bash
# Usage: scripts/agents/setup.sh   Installs both halves of the app and starts a throwaway Postgres on port 5433.
set -euo pipefail
cd "$(dirname "$0")/../.."

PG_DIR=/tmp/birdieeyeview-postgres
PG_PORT=5433
DATABASE=golf_scorecard_test

backend() {
  if command -v uv >/dev/null; then
    [ -d .venv ] || uv venv -q --python 3.13 .venv
    uv pip install -q -p .venv -r requirements-dev.txt ruff "bandit[toml]" vulture==2.16
  else
    [ -d .venv ] || python3.13 -m venv .venv
    .venv/bin/pip install -q -r requirements-dev.txt ruff "bandit[toml]" vulture==2.16
  fi
}

frontend() {
  cd frontend
  cmp -s package-lock.json node_modules/.installed-lock.json && return
  npm ci --ignore-scripts --prefer-offline --no-audit --no-fund --loglevel=error
  cp package-lock.json node_modules/.installed-lock.json
}

as_postgres() {
  if [ "$(id -u)" = 0 ]; then (cd /tmp && runuser -u postgres -- "$@"); else "$@"; fi
}

database() {
  local bin
  bin=$(ls -d /usr/lib/postgresql/*/bin 2>/dev/null | sort -V | tail -1 || true)
  if [ -z "$bin" ]; then echo "No Postgres here: skip tests/integration or set TEST_DATABASE_URL yourself."; return; fi
  if ! "$bin/pg_isready" -q -h 127.0.0.1 -p "$PG_PORT"; then
    if [ ! -d "$PG_DIR" ]; then
      mkdir "$PG_DIR"
      [ "$(id -u)" != 0 ] || chown postgres "$PG_DIR"
      as_postgres "$bin/initdb" -D "$PG_DIR/data" -U postgres -A trust --no-sync >/dev/null
    fi
    as_postgres "$bin/pg_ctl" -D "$PG_DIR/data" -l "$PG_DIR/log" -w start >/dev/null \
      -o "-p $PG_PORT -k $PG_DIR -c listen_addresses=127.0.0.1 -c fsync=off -c full_page_writes=off -c synchronous_commit=off"
    as_postgres "$bin/createdb" -h 127.0.0.1 -p "$PG_PORT" -U postgres "$DATABASE" 2>/dev/null || true
  fi
  echo "export TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:$PG_PORT/$DATABASE"
}

backend & backend_job=$!
frontend & frontend_job=$!
database & database_job=$!
status=0
wait "$backend_job" || { echo "Python install failed" >&2; status=1; }
wait "$frontend_job" || { echo "npm install failed" >&2; status=1; }
wait "$database_job" || { echo "Postgres did not start" >&2; status=1; }
exit "$status"
