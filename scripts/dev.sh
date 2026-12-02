#!/usr/bin/env bash
# Start Org Atlas on this machine for a look around.
#
#   bash scripts/dev.sh           keep whatever is in the database (loads the sample if it is empty)
#   bash scripts/dev.sh --fresh   reload the sample with no answers, to answer the feed yourself
#   bash scripts/dev.sh --demo    reload the sample and answer the feed for everyone except Daniel
#
# Needs Python 3.11+, Node 20+, and a PostgreSQL server it can reach
# (a local one, e.g. "brew install postgresql@16", or Docker).
# Press Ctrl+C to stop the API and the web app. PostgreSQL is left running.
set -euo pipefail

MODE="${1:-}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
DB_HOST="${ORG_ATLAS_DB_HOST:-localhost}"
DB_PORT="${ORG_ATLAS_DB_PORT:-5432}"
export DATABASE_URL="${DATABASE_URL:-postgresql+psycopg://orgatlas:orgatlas@${DB_HOST}:${DB_PORT}/orgatlas}"

say() { printf '\n== %s\n' "$1"; }

# Homebrew's postgresql@16 is not put on PATH by default.
for dir in /opt/homebrew/opt/postgresql@16/bin /usr/local/opt/postgresql@16/bin; do
  [ -d "$dir" ] && PATH="$dir:$PATH"
done

say "PostgreSQL"
if ! command -v pg_isready >/dev/null 2>&1; then
  if command -v docker >/dev/null 2>&1; then
    (cd "$ROOT" && docker compose up -d)
    echo "Started PostgreSQL in Docker."
    USE_DOCKER=1
  else
    echo "No PostgreSQL found. Install one, then run this again:"
    echo "    brew install postgresql@16"
    exit 1
  fi
fi

if [ -z "${USE_DOCKER:-}" ]; then
  if ! pg_isready -q -h "$DB_HOST" -p "$DB_PORT"; then
    if command -v brew >/dev/null 2>&1 && brew list postgresql@16 >/dev/null 2>&1; then
      brew services start postgresql@16
      for _ in $(seq 1 20); do pg_isready -q -h "$DB_HOST" -p "$DB_PORT" && break; sleep 1; done
    fi
  fi
  pg_isready -h "$DB_HOST" -p "$DB_PORT" || { echo "PostgreSQL is not answering on ${DB_HOST}:${DB_PORT}."; exit 1; }
  # Create the sample login and database if they are not there. Uses your own
  # local superuser login (set PGUSER to use a different one).
  admin() { psql -h "$DB_HOST" -p "$DB_PORT" -d postgres -v ON_ERROR_STOP=1 -qAt "$@"; }
  [ "$(admin -c "select 1 from pg_roles where rolname='orgatlas'")" = "1" ] \
    || admin -c "create role orgatlas login password 'orgatlas'"
  [ "$(admin -c "select 1 from pg_database where datname='orgatlas'")" = "1" ] \
    || admin -c "create database orgatlas owner orgatlas"
  echo "Database ready."
else
  for _ in $(seq 1 30); do
    docker compose -f "$ROOT/docker-compose.yml" exec -T db pg_isready -q -U orgatlas && break
    sleep 1
  done
fi

say "API"
cd "$ROOT/api"
[ -d .venv ] || python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -q -r requirements.txt

HAS_DATA="$(python - <<'PY'
from sqlalchemy import inspect, text
from app.db import engine
with engine.connect() as c:
    ok = inspect(c).has_table("nodes") and c.execute(text("select count(*) from nodes")).scalar() > 0
print("yes" if ok else "no")
PY
)"
if [ "$MODE" = "--fresh" ] || [ "$MODE" = "--demo" ] || [ "$HAS_DATA" = "no" ]; then
  python -m app.seed_import
  if [ "$MODE" = "--demo" ]; then python -m app.demo_answers --leave dan; fi
else
  echo "Keeping the data already in the database. Use --fresh or --demo to reload the sample."
fi

uvicorn app.main:app --port 8000 &
API_PID=$!
trap 'kill $API_PID 2>/dev/null || true' EXIT

say "Web app"
cd "$ROOT/web"
[ -d node_modules ] || npm install --no-audit --no-fund

cat <<EOF

Org Atlas is starting.
  Feed:        http://localhost:5173/feed
  Process map: http://localhost:5173/map
  Candidates:  http://localhost:5173/candidates
Press Ctrl+C to stop.

EOF
npm run dev
