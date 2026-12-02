import json
from agentgate import mission_eval


def test_catalog_mode_report_and_payloads(tmp_path, monkeypatch):
    cases = {c["objective"]: [i["sku"] for i in c["expected"]] for c in json.loads(mission_eval.CATALOG_CASE_PATH.read_text(encoding="utf-8"))}
    modes = []
    original = mission_eval.Jobs.enqueue

    def spy(self, kind, payload):
        modes.append(payload["mode"])
        return original(self, kind, payload)

    monkeypatch.setattr(mission_eval.Jobs, "enqueue", spy)

    def planner(prompt, mandate, catalog, url, model):
        context = json.loads(prompt)
        wanted = cases[context["owner_mission"]]
        index = len(context["teammate_carts"])
        items = [{"sku": wanted[index], "quantity": 1}] if index < len(wanted) else []
        return {"items": items, "reason": "test", "latency_ms": 1, "model": model, "provider": "test", "prompt_tokens": 3, "output_tokens": 2}

    out = tmp_path / "r.json"
    report = mission_eval.evaluate(["m"], out, "unused", mode="catalog", limit=2, planner=planner)
    assert report["evaluation"] == "catalog-mission-v1" and len(report["runs"]) == 2
    assert report["summary"][0]["task_successes"] == 2 and report["summary"][0]["prompt_tokens"] > 0
    assert modes == ["catalog", "catalog"]
    assert json.loads(out.read_text(encoding="utf-8"))["complete"]


def test_default_output_keeps_recorded_report_separate():
    assert mission_eval.default_output("catalog") != mission_eval.default_output("recording")
    assert mission_eval.default_output("recording") == "reports/mission-evaluation.json"
