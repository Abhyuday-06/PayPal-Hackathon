"""Small DB-API adapter with cross-process, per-budget PostgreSQL locks."""
import hashlib
import os
import sqlite3
import threading
GLOBAL_LOCK = 2710312601
POOL_SIZE = int(os.getenv("AGENTGATE_PG_POOL_SIZE", "8"))
_idle = {}
_idle_lock = threading.Lock()
_idle_pid = os.getpid()
def _take(target):
    global _idle_pid
    with _idle_lock:
        if _idle_pid != os.getpid():
            _idle.clear()
            _idle_pid = os.getpid()
        connections = _idle.get(target)
        return connections.pop() if connections else None
def _give(target, connection):
    with _idle_lock:
        connections = _idle.setdefault(target, [])
        if _idle_pid == os.getpid() and len(connections) < POOL_SIZE:
            connections.append(connection)
            return
    connection.close()
def close_idle():
    with _idle_lock:
        connections = [c for items in _idle.values() for c in items]
        _idle.clear()
    for connection in connections:
        try:
            connection.close()
        except Exception:
            pass
class LedgerConnection:
    def __init__(self, target, mandate_id=None):
        self.target = target
        self.postgres = target.startswith(("postgresql://", "postgres://"))
        self.mandate_id = mandate_id
        reused = False
        if self.postgres:
            import psycopg
            self.connection = _take(target) if POOL_SIZE > 0 else None
            reused = self.connection is not None
            if not reused:
                self.connection = self._connect()
        else:
            self.connection = sqlite3.connect(target, timeout=60)
            self.connection.execute("PRAGMA busy_timeout=60000")
        try:
            try:
                self.begin()
            except Exception as error:
                if not (reused and isinstance(error, psycopg.OperationalError)):
                    raise
                try:
                    self.connection.close()
                except Exception:
                    pass
                self.connection = self._connect()
                self.begin()
        except Exception:
            self.connection.close()
            raise
    def _connect(self):
        import psycopg
        try:
            return psycopg.connect(self.target, autocommit=True, connect_timeout=10)
        except psycopg.Error:
            raise RuntimeError("PostgreSQL connection failed. Check the private DATABASE_URL and server availability.") from None
    def begin(self):
        if not self.postgres:
            self.connection.execute("BEGIN IMMEDIATE")
            return
        self.connection.execute("BEGIN")
        self.connection.execute("SET LOCAL lock_timeout = '10s'")
        if self.mandate_id is None:
            self.connection.execute("SELECT pg_advisory_xact_lock(%s)", (GLOBAL_LOCK,))
        else:
            self.connection.execute("SELECT pg_advisory_xact_lock_shared(%s)", (GLOBAL_LOCK,))
            key = int.from_bytes(hashlib.sha256(self.mandate_id.encode()).digest()[:8], "big", signed=True)
            self.connection.execute("SELECT pg_advisory_xact_lock(%s)", (key,))
    def execute(self, sql, params=()):
        if sql == "BEGIN IMMEDIATE":
            self.begin()
            return None
        return self.connection.execute(sql.replace("?", "%s") if self.postgres else sql, params)
    def executescript(self, sql):
        if self.postgres:
            sql = sql.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY")
        for statement in sql.split(";"):
            if statement.strip():
                self.execute(statement)
    def commit(self):
        self.connection.commit()
    def rollback(self):
        self.connection.rollback()
    def close(self):
        if self.postgres and POOL_SIZE > 0:
            import psycopg
            connection = self.connection
            if not connection.closed and not connection.broken and connection.info.transaction_status == psycopg.pq.TransactionStatus.IDLE:
                _give(self.target, connection)
                return
        self.connection.close()
