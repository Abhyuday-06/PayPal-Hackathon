import pytest
from agentgate.stress import check_invariants, run_stress
def test_threaded_sqlite_stress_keeps_ledger_invariants(tmp_path):
    report = run_stress(str(tmp_path / "stress.db"), workers=4, ops_per_worker=25, mandates=2, budget_cents=20000, seed=1, executor="thread")
    assert report["invariants"]["passed"] is True
    assert report["totals"]["ops"] == 100
    assert report["totals"]["approvals"] > 0
    assert report["totals"]["budget_exceeded"] > 0
    assert "mutation_detected" not in report
def test_check_invariants_flags_overspend_phantom_and_lost_reservations():
    mandates = [{"id": "m1", "budget_cents": 5000}, {"id": "m2", "budget_cents": 5000}]
    proposals = [
        {"id": "a", "mandate_id": "m1", "state": "approved", "amount_cents": 4000},
        {"id": "b", "mandate_id": "m1", "state": "captured", "amount_cents": 3000},
        {"id": "c", "mandate_id": "m2", "state": "approved", "amount_cents": 2000},
        {"id": "d", "mandate_id": "m2", "state": "cancelled", "amount_cents": 2000},
    ]
    events = [{"kind": "approved", "proposal_id": p} for p in ("a", "b", "c")]
    records = [{"proposal_id": "a", "outcome": "approved"}, {"proposal_id": "b", "outcome": "approved", "receipt_id": "r1"}, {"proposal_id": "d", "outcome": "approved", "cancelled": True}]
    result = check_invariants(mandates, proposals, events, records)
    assert result["overspent_budgets"] == 1
    assert result["max_overspend_cents"] == 2000
    assert result["phantom_reservations"] == 1
    assert result["lost_reservations"] == 1
    assert result["duplicate_approvals"] == 0
    assert result["capture_mismatch"] == 0
    assert result["passed"] is False
def test_unlocked_mutation_requires_postgres(tmp_path):
    with pytest.raises(ValueError):
        run_stress(str(tmp_path / "stress.db"), unsafe_no_lock=True)
