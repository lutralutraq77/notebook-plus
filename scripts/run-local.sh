#!/usr/bin/env bash
# Run Open Notebook from source on this machine, without Docker.
#
#   scripts/run-local.sh init     create .env with a generated password and key
#   scripts/run-local.sh start    database, API, worker and the built web UI
#   scripts/run-local.sh dev      the same, with the Next.js dev server instead
#   scripts/run-local.sh stop     stop everything this script started
#   scripts/run-local.sh status   show what is running
#
# Background jobs run inside the API process (OPEN_NOTEBOOK_EMBEDDED_WORKER).
# Everything listens on 127.0.0.1 only. A password (OPEN_NOTEBOOK_PASSWORD in
# .env) is required. SurrealDB runs from the `surreal` binary on PATH, with
# its data in data/surreal. Logs go to data/logs.
#
# OPEN_NOTEBOOK_DESKTOP_APP=true in .env sends a browser on this computer to a
# desktop app that handles open-notebook: links (frontend/src/lib/desktop-handoff.ts).
#
# Ports: web UI 8502 (dev: 3000), API 5055, SurrealDB 8000. See
# docs/1-INSTALLATION/from-source.md#run-without-docker.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

RUN_DIR="$ROOT/data/run"
LOG_DIR="$ROOT/data/logs"
DB_DIR="$ROOT/data/surreal"
BIND=127.0.0.1
UI_PORT=8502
DEV_UI_PORT=3000

die() { echo "error: $*" >&2; exit 1; }

env_value() {
  # Value of a KEY=value line in .env (last one wins), without quotes.
  [ -f .env ] || return 0
  grep -E "^$1=" .env | tail -n 1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//' -e "s/^'//" -e "s/'$//"
}

running() {
  local pidfile="$RUN_DIR/$1.pid"
  [ -f "$pidfile" ] && kill -0 "$(cat "$pidfile")" 2>/dev/null
}

launch() {
  # launch NAME COMMAND... — start in the background, record the pid.
  local name=$1; shift
  if running "$name"; then
    echo "  $name already running (pid $(cat "$RUN_DIR/$name.pid"))"
    return
  fi
  nohup "$@" >>"$LOG_DIR/$name.log" 2>&1 &
  echo $! >"$RUN_DIR/$name.pid"
  echo "  $name started (pid $!, log data/logs/$name.log)"
}

wait_for() {
  # wait_for URL SECONDS NAME (checks five times a second)
  local i
  for ((i = 0; i < $2 * 5; i++)); do
    curl -fsS -o /dev/null "$1" 2>/dev/null && return 0
    sleep 0.2
  done
  die "$3 did not answer at $1 within $2 s; see data/logs/"
}

cmd_init() {
  if [ -f .env ]; then
    echo ".env already exists; leaving it unchanged."
    return
  fi
  command -v openssl >/dev/null || die "openssl is needed to generate secrets"
  local key password
  key=$(openssl rand -hex 32)
  password=$(openssl rand -hex 16)
  umask 077
  cat >.env <<EOF
# Created by scripts/run-local.sh init. Keep this file private.
OPEN_NOTEBOOK_ENCRYPTION_KEY=$key
OPEN_NOTEBOOK_PASSWORD=$password

SURREAL_URL=ws://127.0.0.1:8000/rpc
SURREAL_USER=root
SURREAL_PASSWORD=root
SURREAL_NAMESPACE=open_notebook
SURREAL_DATABASE=open_notebook

# One background job at a time: each Claude Code call is its own process.
OPEN_NOTEBOOK_WORKER_MAX_TASKS=1
EOF
  echo "Created .env. Your sign-in password is OPEN_NOTEBOOK_PASSWORD in it."
}

check_env() {
  [ -f .env ] || die "no .env; run: scripts/run-local.sh init"
  [ -n "$(env_value OPEN_NOTEBOOK_PASSWORD)" ] ||
    die "OPEN_NOTEBOOK_PASSWORD is empty in .env; set a password first"
  [ -n "$(env_value OPEN_NOTEBOOK_ENCRYPTION_KEY)" ] ||
    die "OPEN_NOTEBOOK_ENCRYPTION_KEY is empty in .env"
  if [ -n "$(env_value ANTHROPIC_API_KEY)" ] || [ -n "${ANTHROPIC_API_KEY:-}" ]; then
    echo "warning: ANTHROPIC_API_KEY is set. Claude Code (subscription) ignores it," >&2
    echo "         but remove it unless another provider needs it." >&2
  fi
  command -v surreal >/dev/null || die "the surreal binary is not on PATH"
  command -v uv >/dev/null || die "uv is not installed"
  command -v npm >/dev/null || die "npm is not installed"
}

launch_backend() {
  # Database and API start together: the API waits for the database itself.
  # Background jobs run inside the API process (api/embedded_worker.py), so
  # there is no separate worker process.
  mkdir -p "$RUN_DIR" "$LOG_DIR" "$DB_DIR"
  local user pass tasks
  user=$(env_value SURREAL_USER); pass=$(env_value SURREAL_PASSWORD)
  tasks=$(env_value OPEN_NOTEBOOK_WORKER_MAX_TASKS)
  launch surrealdb surreal start --log warn --bind "$BIND:8000" \
    --user "${user:-root}" --pass "${pass:-root}" "rocksdb:$DB_DIR/open-notebook.db"
  # No GitHub update check: it delays the first page load and needs the internet.
  API_HOST=$BIND API_RELOAD=false OPEN_NOTEBOOK_EMBEDDED_WORKER=true OPEN_NOTEBOOK_UPDATE_CHECK=false \
    OPEN_NOTEBOOK_WORKER_MAX_TASKS="${tasks:-1}" launch api uv run --env-file .env run_api.py
}

wait_backend() {
  wait_for "http://$BIND:8000/health" 30 SurrealDB
  wait_for "http://$BIND:5055/health" 90 "The API"
}

build_frontend() {
  local standalone=frontend/.next/standalone/server.js
  if [ ! -f "$standalone" ] || [ -n "$(find frontend/src frontend/public frontend/package.json \
      -newer "$standalone" -print -quit 2>/dev/null)" ]; then
    echo "  building the web UI (first run or sources changed)..."
    (cd frontend && npm run build >>"$LOG_DIR/frontend-build.log" 2>&1) ||
      die "web UI build failed; see data/logs/frontend-build.log"
  fi
  # The standalone server needs the static assets next to it (as in the Docker
  # image). Copy them whenever they are missing or older than the build, also
  # after a build made outside this script (npm run build).
  local assets=frontend/.next/standalone/.next/static
  if [ ! -d "$assets/chunks" ] || [ frontend/.next/BUILD_ID -nt "$assets" ]; then
    rm -rf "$assets" frontend/.next/standalone/public
    cp -r frontend/.next/static "$assets"
    cp -r frontend/public frontend/.next/standalone/public
  fi
}

install_marp() {
  # Marp CLI exports study slide decks to PDF and PowerPoint (optional).
  [ -x scripts/marp/node_modules/.bin/marp ] && return
  echo "  installing Marp CLI for slide export (once)..."
  npm ci --prefix scripts/marp --no-audit --no-fund >>"$LOG_DIR/marp-install.log" 2>&1 ||
    echo "  warning: Marp CLI install failed (slide export off); see data/logs/marp-install.log" >&2
}

cmd_start() {
  check_env
  mkdir -p "$LOG_DIR"
  install_marp
  launch_backend
  # A rebuild (only after the frontend changed) overlaps the API's start-up.
  build_frontend
  (cd frontend/.next/standalone &&
    HOSTNAME=$BIND PORT=$UI_PORT NODE_ENV=production \
      API_URL="$(cd "$ROOT" && env_value API_URL)" \
      OPEN_NOTEBOOK_DESKTOP_APP="$(cd "$ROOT" && env_value OPEN_NOTEBOOK_DESKTOP_APP)" \
      launch frontend node server.js)
  wait_backend
  wait_for "http://$BIND:$UI_PORT" 60 "The web UI"
  echo "Open http://localhost:$UI_PORT"
}

cmd_dev() {
  check_env
  mkdir -p "$LOG_DIR"
  install_marp
  launch_backend
  (cd frontend && OPEN_NOTEBOOK_DESKTOP_APP="$(cd "$ROOT" && env_value OPEN_NOTEBOOK_DESKTOP_APP)" \
    launch frontend npx next dev --hostname "$BIND" --port "$DEV_UI_PORT")
  wait_backend
  echo "Open http://localhost:$DEV_UI_PORT (first page load compiles; give it a moment)"
}

cmd_stop() {
  local name pid
  for name in frontend worker api surrealdb; do
    if running "$name"; then
      pid=$(cat "$RUN_DIR/$name.pid")
      # Stop the whole process group the command started (uv/npm spawn children).
      pkill -TERM -P "$pid" 2>/dev/null || true
      kill -TERM "$pid" 2>/dev/null || true
      # Wait (up to 20 s) until it has exited: SurrealDB keeps its database lock
      # while shutting down, so a quick restart would fail to open the database.
      for _ in $(seq 100); do
        kill -0 "$pid" 2>/dev/null || pgrep -P "$pid" >/dev/null || break
        sleep 0.2
      done
      echo "  stopped $name"
    fi
    rm -f "$RUN_DIR/$name.pid"
  done
}

cmd_status() {
  local name
  for name in surrealdb api frontend; do
    if running "$name"; then
      echo "  $name: running (pid $(cat "$RUN_DIR/$name.pid"))"
    else
      echo "  $name: stopped"
    fi
  done
}

case "${1:-}" in
  init) cmd_init ;;
  start) cmd_start ;;
  dev) cmd_dev ;;
  stop) cmd_stop ;;
  status) cmd_status ;;
  *) sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
esac
