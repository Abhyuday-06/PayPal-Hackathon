import hashlib

import pytest

from agentgate import store
from test_gateway import gate  # noqa: F401


def _pid(gate):
    with gate.tx() as db:
        return db.execute("SELECT pg_backend_pid()").fetchone()[0]


def _require_postgres(gate):
    if not gate.path.startswith("postgres"):
        pytest.skip("Connection reuse applies to PostgreSQL only.")


def test_consecutive_transactions_reuse_one_backend(gate):
    _require_postgres(gate)
    assert _pid(gate) == _pid(gate)


def test_pooled_connection_holds_no_lock_after_commit(gate):
    _require_postgres(gate)
    import psycopg
    with gate.tx("mandate-studio") as db:
        db.execute("SELECT 1")
    key = int.from_bytes(hashlib.sha256(b"mandate-studio").digest()[:8], "big", signed=True)
    with psycopg.connect(gate.path, autocommit=True) as other:
        assert other.execute("SELECT pg_try_advisory_lock(%s)", (key,)).fetchone()[0] is True
        other.execute("SELECT pg_advisory_unlock(%s)", (key,))


def test_terminated_backend_is_replaced(gate):
    _require_postgres(gate)
    import psycopg
    old = _pid(gate)
    with psycopg.connect(gate.path, autocommit=True) as other:
        other.execute("SELECT pg_terminate_backend(%s)", (old,))
    assert gate.state()
    assert _pid(gate) != old


def test_pool_disabled_opens_new_backend_each_time(gate, monkeypatch):
    _require_postgres(gate)
    store.close_idle()
    monkeypatch.setattr(store, "POOL_SIZE", 0)
    assert _pid(gate) != _pid(gate)
