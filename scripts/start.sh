#!/usr/bin/env bash
# Starts Ñawi end to end: env files, database, migrations, pipeline (first time only),
# API and frontend. Run from anywhere:  ./scripts/start.sh
#
#   ./scripts/start.sh               normal start (pipeline only if it never ran)
#   ./scripts/start.sh --pipeline    force the pipeline to run again
#   ./scripts/start.sh --no-pipeline never run the pipeline (demo data only)
#   ./scripts/start.sh --no-db       skip Docker/PostGIS (demo mode, catalogue not saved)
#   ./scripts/start.sh --restore     restore data/processed/nawi-db.dump even if already restored
#   ./scripts/start.sh --no-restore  never restore the dump
#
# If data/processed/nawi-db.dump exists, it is restored automatically the first time and again
# whenever the file changes (its SHA-256 is stored as a comment on the database). Restoring
# replaces the database contents, so local changes (field businesses, chats) are lost. With a
# dump the pipeline is skipped: the predictions are already inside it.
#
# Stop with Ctrl+C: it stops the API too. The database keeps running; stop it with
#   docker compose -f infra/docker-compose.yml down
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PIPELINE=auto
RESTORE=auto
USE_DB=1
for arg in "$@"; do
  case "$arg" in
    --pipeline) PIPELINE=force ;;
    --no-pipeline) PIPELINE=never ;;
    --no-db) USE_DB=0; PIPELINE=never ;;
    --restore) RESTORE=force ;;
    --no-restore) RESTORE=never ;;
    -h|--help) sed -n '2,18p' "$0"; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; exit 1 ;;
  esac
done

MARKER="$ROOT/data/processed/.pipeline_done"
DUMP="$ROOT/data/processed/nawi-db.dump"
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

  if [ "$RESTORE" != never ] && [ -f "$DUMP" ]; then
    # The dump's SHA-256 is kept as a comment on the database, so a recreated volume or a
    # new dump is detected and a dump already restored is not restored again.
    if command -v sha256sum >/dev/null; then
      want="$(sha256sum "$DUMP" | cut -d' ' -f1)"
    else
      want="$(shasum -a 256 "$DUMP" | cut -d' ' -f1)"
    fi
    have="$(echo "select coalesce(shobj_description(oid, 'pg_database'), '') from pg_database where datname = current_database();" \
      | docker exec -i nawi-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atq')"
    if [ "$RESTORE" = force ] || [ "$have" != "nawi-dump:$want" ]; then
      log "2b/5 Restoring the database from data/processed/nawi-db.dump (new or changed)"
      echo "This replaces the database contents with the dump."
      docker cp "$DUMP" nawi-db:/tmp/nawi-db.dump
      docker exec nawi-db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner --no-privileges --clean --if-exists /tmp/nawi-db.dump; rc=$?; rm -f /tmp/nawi-db.dump; exit $rc'
      echo "select format('comment on database %I is %L', current_database(), 'nawi-dump:$want') \\gexec" \
        | docker exec -i nawi-db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atq' >/dev/null
    else
      echo "Dump already restored (unchanged); use --restore to restore it again."
    fi
    # The dump already holds the predictions: no need to download and train.
    [ "$PIPELINE" = auto ] && PIPELINE=never
  fi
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
