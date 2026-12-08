-- 기존 로컬 PostgreSQL 볼륨 데이터를 보존한 채 .env의 POSTGRES_PASSWORD로 역할 비밀번호를 동기화합니다.
-- 사용법 (infra/README.md 참고):
--   docker compose -f infra/docker-compose.yml exec postgres sh -c \
--     'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d postgres -v pg_user="$POSTGRES_USER" -v pg_password="$POSTGRES_PASSWORD" -f /usr/local/share/llm-wiki/sync-local-postgres-auth.sql'
ALTER ROLE :"pg_user" WITH PASSWORD :'pg_password';
