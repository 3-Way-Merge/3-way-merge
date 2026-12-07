#!/bin/bash
set -euo pipefail

# .env(env_file)에서 주입된 PostgreSQL 자격으로 런타임에 SQLAlchemy 연결 문자열 구성
PG_USER="${POSTGRES_USER:-llm_wiki}"
PG_PASS="${POSTGRES_PASSWORD:-replace-me}"
PG_HOST="${POSTGRES_HOST:-postgres}"
PG_PORT="${POSTGRES_PORT:-5432}"
AF_DB="${AIRFLOW_DB:-airflow}"

export AIRFLOW__DATABASE__SQL_ALCHEMY_CONN="postgresql+psycopg2://${PG_USER}:${PG_PASS}@${PG_HOST}:${PG_PORT}/${AF_DB}"

if [ "${1:-}" = "init" ]; then
  # 기존 postgres_data 볼륨이 이미 존재해 init-airflow-db.sql이 미실행된 경우에도 airflow DB 보장
  python - <<'PY'
import os
import psycopg2
from psycopg2 import sql

conn = psycopg2.connect(
    dbname=os.environ.get("POSTGRES_DB", "llm_wiki"),
    user=os.environ.get("POSTGRES_USER", "llm_wiki"),
    password=os.environ.get("POSTGRES_PASSWORD", "replace-me"),
    host=os.environ.get("POSTGRES_HOST", "postgres"),
    port=os.environ.get("POSTGRES_PORT", "5432"),
)
conn.autocommit = True
airflow_db = os.environ.get("AIRFLOW_DB", "airflow")
with conn.cursor() as cur:
    cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (airflow_db,))
    if cur.fetchone() is None:
        cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(airflow_db)))
        print(f"[airflow-init] Created database '{airflow_db}'.", flush=True)
    else:
        print(f"[airflow-init] Database '{airflow_db}' already exists.", flush=True)
conn.close()
PY

  airflow db migrate
  airflow users create \
    --username "${AIRFLOW_ADMIN_USER:-admin}" \
    --password "${AIRFLOW_ADMIN_PASSWORD:-admin}" \
    --firstname Admin \
    --lastname User \
    --role Admin \
    --email admin@local.dev || true
  exit 0
fi

exec /entrypoint "$@"
