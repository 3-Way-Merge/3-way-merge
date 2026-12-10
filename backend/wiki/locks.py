"""PostgreSQL advisory lock. 같은 키의 "조회 후 생성"을 프로세스·워커 사이에서 직렬화한다."""

import hashlib

from django.db import connection


def advisory_xact_lock(key: str) -> None:
    """현재 트랜잭션이 끝날 때까지 `key`를 잠근다. `transaction.atomic()` 안에서 부른다."""
    lock_id = int(hashlib.sha256(key.encode()).hexdigest()[:15], 16)
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [lock_id])
