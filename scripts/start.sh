#!/usr/bin/env bash
# Starts Ñawi end to end: env files, database, migrations, pipeline (first time only),
# API and frontend. Run from anywhere:  ./scripts/start.sh
#
#   ./scripts/start.sh               normal start (pipeline only if it never ran)
#   ./scripts/start.sh --pipeline    force the pipeline to run again
#   ./scripts/start.sh --no-pipeline never run the pipeline (demo data only)
#   ./scripts/start.sh --no-db       skip Docker/PostGIS (demo mode, catalogue not saved)
#
# Stop with Ctrl+C: it stops the API too. The database keeps running; stop it with
#   docker compose -f infra/docker-compose.yml down
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PIPELINE=auto
USE_DB=1
for arg in "$@"; do
  case "$arg" in
    --pipeline) PIPELINE=force ;;
    --no-pipeline) PIPELINE=never ;;
    --no-db) USE_DB=0; PIPELINE=never ;;
    -h|--help) sed -n '2,11p' "$0"; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done

MARKER="$ROOT/data/processed/.pipeline_done"
log() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }

for cmd in uv node npm; do
  command -v "$cmd" >/dev/null || { echo "Missing '$cmd'. See 'Requisitos' in README.md." >&2; exit 1; }
done

log "1/5 Environment files"
[ -f .env ] || { cp .env.example .env; echo "Created .env"; }
[ -f frontend/.env ] || { cp frontend/.env.example frontend/.env; echo "Created frontend/.env"; }
if ! grep -q '^OPENAI_API_KEY=.\+' .env; then
  echo "Note: OPENAI_API_KEY is empty in .env, the assistant will run in demo mode."
fi

if [ "$USE_DB" = 1 ]; then
  command -v docker >/dev/null || { echo "Missing 'docker' (use --no-db to skip)." >&2; exit 1; }
  log "2/5 Database (PostgreSQL + PostGIS)"
  docker compose -f infra/docker-compose.yml --env-file .env up -d --wait
else
  log "2/5 Database skipped (--no-db)"
fi

log "3/5 Backend dependencies and migrations"
cd "$ROOT/backend"
uv sync --group ml
[ "$USE_DB" = 1 ] && uv run nawi db upgrade

if [ "$PIPELINE" = force ] || { [ "$PIPELINE" = auto ] && [ ! -f "$MARKER" ]; }; then
  log "3b/5 Pipeline (first run downloads ~900 MB, 10-30 min)"
  uv run nawi pipeline run
  mkdir -p "$(dirname "$MARKER")" && touch "$MARKER"
else
  echo "Pipeline skipped (already ran; use --pipeline to run it again)."
fi

log "4/5 Frontend dependencies"
cd "$ROOT/frontend"
[ -d node_modules ] || npm install

log "5/5 Starting API (http://localhost:8000/docs) and frontend (http://localhost:5173)"
cd "$ROOT/backend"
uv run nawi api &
API_PID=$!
trap 'kill "$API_PID" 2>/dev/null || true' EXIT INT TERM

cd "$ROOT/frontend"
npm run dev
