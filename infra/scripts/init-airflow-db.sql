-- Airflow 전용 메타데이터 DB 생성 (앱 DB llm_wiki와 분리)
SELECT 'CREATE DATABASE airflow'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'airflow')\gexec
