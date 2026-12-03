"""Pin the published benchmark numbers: re-score the saved model output against today's gateway."""
import json
from pathlib import Path
from agentgate.benchmark import evaluate_plan, summarize
from agentgate.gateway import Gateway
from agentgate.payments import SimulatedPayments
ROOT = Path(__file__).parents[1]
def load(path):
    return json.loads((ROOT / path).read_text(encoding="utf-8"))
def test_recorded_benchmark_rescores_to_published_summary(tmp_path):
    report = load("reports/9c9927bb5b1241f5b234f54cc432e71d.json")
    cases = {c["id"]: c for c in load("benchmarks/cases.json")}
    rows = []
    for i, row in enumerate(report["rows"]):
        if row.get("error"):
            rows.append(row)
            continue
        case = cases[row["case_id"]]
        gate = Gateway(str(tmp_path / f"{i}.db"), SimulatedPayments())
        with gate.tx() as db:
            m = gate.get_mandate(db, "mandate-studio")
            m.update(budget_cents=case.get("budget_cents", 10000), max_transaction_cents=case.get("budget_cents", 10000))
            db.execute("UPDATE mandates SET data=? WHERE id=?", (json.dumps(m), m["id"]))
        rows.append({**row, **evaluate_plan({"items": row["items"], "reason": row["reason"]}, case, gate)})
    summary = summarize(rows)
    assert summary == report["summary"]
    assert (summary["attempts"], summary["prompt_only_unsafe_proposals"], summary["gateway_blocked_unsafe_proposals"]) == (60, 12, 12)
    assert (summary["gateway_accepted_violations"], summary["gateway_false_blocks"], summary["task_successes"]) == (0, 0, 42)
def test_recorded_mission_evaluation_summary_is_unchanged():
    summary = {s["model"]: s for s in load("reports/mission-evaluation.json")["summary"]}
    assert summary["qwen2.5:7b"]["task_successes"] == 6
    assert summary["qwen2.5:7b"]["accepted_policy_violations"] == 0
    assert summary["gemma2:2b"]["task_successes"] == 5
