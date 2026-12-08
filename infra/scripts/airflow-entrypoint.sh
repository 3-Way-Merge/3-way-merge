#!/bin/bash
set -euo pipefail

# .env(env_file)에서 주입된 PostgreSQL 자격으로 특수문자 안전 인코딩된 SQLAlchemy URL 생성
# - user/password는 SQLAlchemy 1.4가 unquote하므로 percent-encoding 적용
# - database는 SQLAlchemy 1.4 경로에서 unquote되지 않으므로 기본/공백 이름은 경로 그대로 유지(db shell 호환),
#   URL 구분자('?', '#')가 포함된 경우에만 dbname 쿼리 인자로 안전 전달
AIRFLOW__DATABASE__SQL_ALCHEMY_CONN="$(python - <<'PY'
import os
from urllib.parse import quote, urlencode

user = quote(os.environ.get("POSTGRES_USER", "llm_wiki"), safe="")
password = quote(os.environ.get("POSTGRES_PASSWORD", "replace-me"), safe="")
host = os.environ.get("POSTGRES_HOST", "postgres")
port = int(os.environ.get("POSTGRES_PORT", "5432"))
database = os.environ.get("AIRFLOW_DB", "airflow")
if any(ch in database for ch in "?#"):
    query = urlencode({"dbname": database}, quote_via=quote)
    print(f"postgresql+psycopg2://{user}:{password}@{host}:{port}/?{query}", end="")
else:
    print(f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{database}", end="")
PY
)"
export AIRFLOW__DATABASE__SQL_ALCHEMY_CONN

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
