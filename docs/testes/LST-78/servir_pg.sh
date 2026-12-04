#!/usr/bin/env bash
# LST-78 · Sobe o Lastro (uvicorn, porta $2) num banco Postgres novo, falando com ele pelo proxy de latência.
# Uso: bash docs/testes/LST-78/servir_pg.sh <nome-do-banco> <porta-http> [porta-proxy=6433]
set -euo pipefail
BANCO=$1; PORTA=$2; PROXY=${3:-6433}
PG=postgresql://postgres@127.0.0.1:5433
psql "$PG/postgres" -qc "DROP DATABASE IF EXISTS $BANCO WITH (FORCE)" -c "CREATE DATABASE $BANCO"
for f in supabase/teste/auth_simulado.sql $(ls supabase/migrations/*.sql | sort); do
  grep -q pg_cron "$f" && continue
  psql "$PG/$BANCO" -q -v ON_ERROR_STOP=1 -f "$f" >/dev/null
done
export LASTRO_HOME=$(mktemp -d /tmp/lastro-lst78-XXXX) LASTRO_BANCO_URL="postgresql://postgres@127.0.0.1:$PROXY/$BANCO"
exec uv run uvicorn lastro.api:app --port "$PORTA" --log-level warning
