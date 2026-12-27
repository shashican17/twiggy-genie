import json

from test_catalog import ROOT, load

regression = load("regression", "evaluations/regression.py")
LIMITS = json.loads((ROOT / "evaluations" / "thresholds.json").read_text("utf-8"))
GOOD = {"success_rate": 0.9, "adherence_allergen": 1.0, "intents": 10, "errors": 0,
        "latency_p95_ms": 100}


def test_drops_beyond_tolerance_fail_and_latency_only_warns():
    assert regression.compare(GOOD, GOOD | {"success_rate": 0.8}, LIMITS) == ([], [])
    failures, _ = regression.compare(GOOD, GOOD | {"success_rate": 0.7}, LIMITS)
    assert "success_rate fell" in failures[0]
    failures, warnings = regression.compare(GOOD, GOOD | {"latency_p95_ms": 900}, LIMITS)
    assert not failures and warnings


def test_any_safety_violation_is_critical_even_if_the_baseline_had_it():
    bad = GOOD | {"adherence_allergen": 0.99}
    failures, _ = regression.compare(bad, bad, LIMITS)
    assert failures[0].startswith("CRITICAL")
    assert "inconclusive" in regression.compare(GOOD, GOOD | {"errors": 5}, LIMITS)[0][0]


def test_baselines_change_only_on_request(tmp_path, capsys):
    report = {"meta": {"model": "m", "set": "intents", "versions": {"dataset": "d"}},
              "summary": dict(GOOD), "results": [{"id": 1, "provider": "p"}]}
    path = tmp_path / "r.json"
    path.write_text(json.dumps(report))
    args = ["report", str(path)]
    assert regression.main(args, tmp_path / "b") == 2
    assert regression.main([*args, "--update"], tmp_path / "b") == 0
    assert regression.main(args, tmp_path / "b") == 0
    report["summary"]["success_rate"] = 0.1
    path.write_text(json.dumps(report))
    assert regression.main(args, tmp_path / "b") == 1
    saved = json.loads((tmp_path / "b" / "p-intents.json").read_text())
    assert saved["success_rate"] == 0.9
    assert regression.comparable(saved, saved | {"ids": [2]})


def test_committed_retrieval_baseline_still_holds():
    assert regression.main(["retrieval"]) == 0
