"""Concurrency stress test for the budget ledger.

Worker processes race propose/approve/cancel/order/capture calls against shared
budgets, then the ledger is checked for overspends, lost or phantom
reservations, double approvals and capture mismatches. Point it only at a
dedicated, disposable test database: it creates and drops its own schema.

    python -m agentgate.stress --database-url URL --output report.json
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import datetime, timezone
import json
import multiprocessing
import os
from pathlib import Path
import platform
import random
import statistics
import subprocess
import sys
import threading
import time
import uuid
from urllib.parse import urlencode, quote
from . import store
from .gateway import Gateway, GateError, HELD_STATES
from .payments import SimulatedPayments
SKUS = ["mic-80", "headset-35", "light-45", "desk-light-25", "cable-20", "hub-30", "webcam-60", "stand-25", "keyboard-40"]
CATEGORIES = ["audio", "lighting", "accessories", "video", "office"]
AGENTS = ["iris", "nova"]
def is_postgres(target):
    return target.startswith(("postgresql://", "postgres://"))
def _unlocked_begin(self):
    self.connection.execute("BEGIN")
def _worker(target, index, mandate_ids, ops, seed, unsafe_no_lock, pool_size, barrier):
    if pool_size is not None:
        store.POOL_SIZE = pool_size
    gate = Gateway(target, SimulatedPayments())
    if unsafe_no_lock:
        # Harness-only mutation: drop the advisory locks to prove the checker catches overspends.
        store.LedgerConnection.begin = _unlocked_begin
    rng = random.Random(seed * 1000 + index)
    records = []
    barrier.wait(120)
    started = time.time()
    for op in range(ops):
        op_start = time.perf_counter()
        # Lockstep walk: every worker spends the same slice of its ops on each budget in the
        # same order, so all workers contend for one budget at a time, right at its limit.
        record = {"mandate_id": mandate_ids[op * len(mandate_ids) // ops], "proposal_id": None, "outcome": None, "approve_ms": None, "op_ms": None, "cancelled": False, "receipt_id": None}
        agent, sku = rng.choice(AGENTS), rng.choice(SKUS)
        try:
            p = gate.propose(agent, [{"sku": sku, "quantity": 1}], mandate_id=record["mandate_id"])
            record["proposal_id"] = p["id"]
            approve_start = time.perf_counter()
            try:
                gate.approve(p["id"], p["cart_hash"])
                record["outcome"] = "approved"
            except GateError as exc:
                record["outcome"] = exc.code
            record["approve_ms"] = (time.perf_counter() - approve_start) * 1000
            if record["outcome"] == "approved":
                r = rng.random()
                if r < 0.3:
                    gate.cancel(p["id"])
                    record["cancelled"] = True
                elif r < 0.5:
                    gate.order(p["id"], p["cart_hash"])
                    record["receipt_id"] = gate.capture(p["id"], p["cart_hash"])["receipt"]["id"]
        except GateError as exc:
            record["outcome"] = record["outcome"] or exc.code
        except Exception as exc:
            record["error"] = type(exc).__name__ + ": " + str(exc)[:120]
        record["op_ms"] = (time.perf_counter() - op_start) * 1000
        records.append(record)
    return {"index": index, "started": started, "ended": time.time(), "records": records}
def check_invariants(mandates, proposals, events, records):
    """Pure check over plain lists of ledger rows and client-side records."""
    overspent, max_over = 0, 0
    for m in mandates:
        used = sum(p["amount_cents"] for p in proposals if p["mandate_id"] == m["id"] and (p["state"] == "captured" or p["state"] in HELD_STATES))
        if used > m["budget_cents"]:
            overspent += 1
            max_over = max(max_over, used - m["budget_cents"])
    approved_events = [e["proposal_id"] for e in events if e.get("kind") == "approved"]
    ledger_approved, client_approved = set(approved_events), {r["proposal_id"] for r in records if r.get("outcome") == "approved"}
    receipts = [r["receipt_id"] for r in records if r.get("receipt_id")]
    captured = sum(p["state"] == "captured" for p in proposals)
    result = {
        "overspent_budgets": overspent, "max_overspend_cents": max_over,
        "lost_reservations": len(client_approved - ledger_approved),
        "phantom_reservations": len(ledger_approved - client_approved),
        "duplicate_approvals": len(approved_events) - len(ledger_approved),
        "capture_mismatch": abs(captured - len(receipts)) + len(receipts) - len(set(receipts)),
        "unexpected_errors": sum(bool(r.get("error")) for r in records),
    }
    result["passed"] = not any(result.values())
    return result
def percentiles(values):
    if len(values) < 2:
        return {"p50": values[0] if values else None, "p95": values[0] if values else None, "p99": values[0] if values else None}
    q = statistics.quantiles(values, n=100, method="inclusive")
    return {"p50": round(q[49], 2), "p95": round(q[94], 2), "p99": round(q[98], 2)}
def git_commit():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=Path(__file__).parent, capture_output=True, text=True, timeout=10).stdout.strip() or None
    except Exception:
        return None
def run_stress(target, workers=16, ops_per_worker=300, mandates=30, budget_cents=15000, seed=7, unsafe_no_lock=False, executor="process", label="", pool_size=None):
    if unsafe_no_lock and not is_postgres(target):
        raise ValueError("--unsafe-no-lock needs a PostgreSQL target; SQLite serialises writers itself.")
    config = {"workers": workers, "ops_per_worker": ops_per_worker, "mandates": mandates, "budget_cents": budget_cents, "seed": seed, "unsafe_no_lock": unsafe_no_lock, "executor": executor, "pool_size": pool_size if pool_size is not None else getattr(store, "POOL_SIZE", None)}
    report = {"label": label, "config": config, "git_commit": git_commit(), "postgres_version": None, "python": platform.python_version(), "cpu_count": os.cpu_count(), "started_at": datetime.now(timezone.utc).isoformat()}
    schema, scoped, original_begin = None, target, store.LedgerConnection.begin
    if is_postgres(target):
        import psycopg
        from psycopg import sql
        schema = "agentgate_stress_" + uuid.uuid4().hex[:12]
        with psycopg.connect(target, autocommit=True) as conn:
            conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
        scoped = target + ("&" if "?" in target else "?") + urlencode({"options": "-c search_path=" + schema}, quote_via=quote)
    try:
        gate = Gateway(scoped, SimulatedPayments())
        created = [gate.create_mandate("stress-" + str(i), budget_cents, 10000, CATEGORIES, AGENTS, lifetime_hours=24, approval_ttl=3600) for i in range(mandates)]
        ids = [m["id"] for m in created]
        args = [(scoped, i, ids, ops_per_worker, seed, unsafe_no_lock, pool_size) for i in range(workers)]
        if executor == "thread":
            barrier = threading.Barrier(workers)
            with ThreadPoolExecutor(max_workers=workers) as pool:
                results = list(pool.map(lambda a: _worker(*a, barrier), args))
        else:
            with multiprocessing.get_context("spawn").Manager() as manager:
                barrier = manager.Barrier(workers)
                with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn")) as pool:
                    results = [f.result() for f in [pool.submit(_worker, *a, barrier) for a in args]]
        store.LedgerConnection.begin = original_begin
        records = [r for w in results for r in w["records"]]
        db = store.LedgerConnection(scoped)
        try:
            proposals = [json.loads(r[0]) for r in db.execute("SELECT data FROM proposals").fetchall()]
            events = [json.loads(r[0]) for r in db.execute("SELECT data FROM events ORDER BY seq").fetchall()]
            if is_postgres(target):
                report["postgres_version"] = db.execute("SHOW server_version").fetchone()[0]
            db.commit()
        finally:
            db.close()
    finally:
        store.LedgerConnection.begin = original_begin
        if hasattr(store, "close_idle"):
            store.close_idle()
        if schema:
            with psycopg.connect(target, autocommit=True) as conn:
                conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
    span = max(w["ended"] for w in results) - min(w["started"] for w in results)
    outcomes = [r.get("outcome") for r in records]
    report.update(
        totals={"ops": len(records), "approvals": outcomes.count("approved"), "budget_exceeded": outcomes.count("BUDGET_EXCEEDED"), "cancels": sum(r["cancelled"] for r in records), "captures": sum(bool(r["receipt_id"]) for r in records)},
        duration_s=round(span, 3), throughput_ops_per_s=round(len(records) / span, 2) if span else None,
        approve_ms=percentiles([r["approve_ms"] for r in records if r["approve_ms"] is not None]),
        op_ms=percentiles([r["op_ms"] for r in records if r["op_ms"] is not None]),
        error_types=dict(Counter(r["error"] for r in records if r.get("error"))),
        invariants=check_invariants(created, proposals, events, records),
    )
    if unsafe_no_lock:
        report["mutation_detected"] = report["invariants"]["overspent_budgets"] > 0
    return report
def main(argv=None):
    parser = argparse.ArgumentParser(description="Ledger concurrency stress test. Use only a dedicated, disposable test database.")
    parser.add_argument("--database-url", required=True, help="Dedicated test PostgreSQL URL (or a SQLite file path). A temporary schema is created and dropped.")
    parser.add_argument("--workers", type=int, default=16)
    parser.add_argument("--ops-per-worker", type=int, default=300)
    parser.add_argument("--mandates", type=int, default=30)
    parser.add_argument("--budget-cents", type=int, default=15000)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--unsafe-no-lock", action="store_true", help="Mutation check: remove the advisory locks inside workers. Expect overspends.")
    parser.add_argument("--pool-size", type=int, default=None, help="Idle PostgreSQL connections reused per worker process (0 disables).")
    parser.add_argument("--label", default="")
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)
    report = run_stress(args.database_url, args.workers, args.ops_per_worker, args.mandates, args.budget_cents, args.seed, args.unsafe_no_lock, "process", args.label, args.pool_size)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("label", "totals", "throughput_ops_per_s", "approve_ms", "invariants")}), flush=True)
    return 0 if args.unsafe_no_lock or report["invariants"]["passed"] else 1
if __name__ == "__main__":
    sys.exit(main())
