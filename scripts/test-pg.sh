#!/usr/bin/env bash
# Sobe um PostgreSQL 18 descartável em porta livre, aplica migrações + grants e
# roda toda a suíte pytest do Backend (inclusive *_pg.py e test_sql_contract.py).
# Não toca no stack `medialist` nem lê `.env.producao`.
set -euo pipefail

RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="${PYTHON:-}"
if [ -z "$PYTHON" ]; then
    if [ -x "$RAIZ/Backend/.venv/bin/python" ]; then
        PYTHON="$RAIZ/Backend/.venv/bin/python"
    else
        PYTHON="python3"
    fi
fi

CONTAINER="medialist-pgtest-$$"
DB_OWNER_USER="medialist_owner"
DB_OWNER_PASSWORD="medialist-owner-dev"
DB_NAME="medialist_db"
DB_USER="media_app_user"
DB_PASSWORD="MediaList@2025!Secure"
DB_PASSWORD_URL="MediaList%402025%21Secure"

limpar() {
    docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
}
trap limpar EXIT INT TERM

docker run -d --rm \
    --name "$CONTAINER" \
    -p 127.0.0.1::5432 \
    -e POSTGRES_USER="$DB_OWNER_USER" \
    -e POSTGRES_PASSWORD="$DB_OWNER_PASSWORD" \
    -e POSTGRES_DB="$DB_NAME" \
    -e DB_USER="$DB_USER" \
    -e DB_PASSWORD="$DB_PASSWORD" \
    -v "$RAIZ/docker/postgres-init:/docker-entrypoint-initdb.d:ro" \
    postgres:18 >/dev/null

PORTA="$(docker port "$CONTAINER" 5432/tcp | head -n 1 | awk -F: '{print $NF}')"
if [ -z "$PORTA" ]; then
    echo "Erro: não foi possível descobrir a porta do container $CONTAINER." >&2
    exit 1
fi

pronto=0
for _ in $(seq 1 40); do
    if docker exec -e PGPASSWORD="$DB_PASSWORD" "$CONTAINER" \
        psql -h 127.0.0.1 -U "$DB_USER" -d "$DB_NAME" -c 'SELECT 1' >/dev/null 2>&1; then
        pronto=1
        break
    fi
    sleep 0.5
done

if [ "$pronto" -ne 1 ]; then
    echo "Erro: PostgreSQL descartável não ficou pronto a tempo." >&2
    docker logs "$CONTAINER" >&2 || true
    exit 1
fi

OWNER_URL="postgresql://${DB_OWNER_USER}:${DB_OWNER_PASSWORD}@127.0.0.1:${PORTA}/${DB_NAME}"
export TEST_OWNER_DATABASE_URL="$OWNER_URL"
export TEST_DATABASE_URL="postgresql://${DB_USER}:${DB_PASSWORD_URL}@127.0.0.1:${PORTA}/${DB_NAME}"

cd "$RAIZ/Backend"
DATABASE_OWNER_URL="$OWNER_URL" PYTHONPATH=. "$PYTHON" -m alembic upgrade head
PYTHONPATH=. "$PYTHON" -m pytest -q "$@"
