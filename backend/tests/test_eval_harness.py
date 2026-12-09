"""Tests for the hand-labelled evaluation harness (backend/evals)."""
import csv
import os
from types import SimpleNamespace

import pytest

from evals import labelled
from evals.metrics import binary_report, match_groups, multiclass_report, prf, set_report, wilson

SAMPLES = os.path.join(labelled.REPO_ROOT, "eval", "labelled", "samples.csv")


# ---- metrics ---------------------------------------------------------------

def test_prf_counts():
    r = prf(tp=8, fp=2, fn=4)
    assert r["precision"] == pytest.approx(0.8)
    assert r["recall"] == pytest.approx(8 / 12)
    assert r["f1"] == pytest.approx(2 * 0.8 * (8 / 12) / (0.8 + 8 / 12))


def test_prf_empty_is_none_not_zero():
    r = prf(0, 0, 0)
    assert r["precision"] is None and r["recall"] is None and r["f1"] is None


def test_prf_all_wrong_is_zero():
    assert prf(0, 3, 2)["f1"] == 0.0


def test_wilson_interval():
    lo, hi = wilson(95, 100)
    assert lo == pytest.approx(0.8882, abs=1e-3) and hi == pytest.approx(0.9785, abs=1e-3)
    assert wilson(0, 0) is None


def test_binary_report():
    r = binary_report([(True, True), (True, False), (False, True), (False, False)])
    assert (r["tp"], r["fp"], r["fn"], r["tn"]) == (1, 1, 1, 1)
    assert r["accuracy"] == 0.5


def test_match_groups_alias_counts_once():
    gold = [{"cs50", "harvardcs50"}, {"udemy"}]
    # Both spellings of CS50 predicted: one hit, no false positive.
    assert match_groups(gold, {"cs50", "harvardcs50", "coursera"}) == (1, 1, 1)


def test_set_report_exact_match():
    r = set_report([([{"a"}], {"a"}), ([{"a"}, {"b"}], {"a"})])
    assert (r["tp"], r["fp"], r["fn"]) == (2, 0, 1)
    assert r["exact_match"] == 0.5


def test_multiclass_report():
    r = multiclass_report([("a", "a"), ("a", "b"), ("b", "b")], ["a", "b"])
    assert r["accuracy"] == pytest.approx(2 / 3)
    assert r["confusion"]["a"]["b"] == 1
    assert r["per_class"]["a"]["recall"] == 0.5


# ---- loading and labels ----------------------------------------------------

@pytest.mark.parametrize("a,b", [
    ("The Odin Project", "Odin Project"),
    ("freeCodeCamp.org", "FreeCodeCamp"),
    ("https://www.udemy.com/", "Udemy"),
    ("Khan-Academy", "Khan Academy"),
])
def test_norm_brand(a, b):
    assert labelled.norm_brand(a) == labelled.norm_brand(b)


def _write(tmp_path, rows):
    path = tmp_path / "labels.csv"
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=labelled.COLUMNS)
        w.writeheader()
        for r in rows:
            w.writerow({c: "" for c in labelled.COLUMNS} | r)
    return str(path)


def _row(**kw):
    base = {"id": "r1", "sample": "no", "prompt": "best python course", "target_brand": "Coursera",
            "answer": "Try Coursera or Udemy.", "pred_competitors": "Udemy", "pred_sentiment": "neutral"}
    return base | kw


def test_samples_are_skipped_by_default():
    rows, skipped = labelled.load(SAMPLES)
    assert rows == [] and skipped >= 3


def test_every_sample_row_is_marked():
    with open(SAMPLES, newline="", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            assert r["sample"] == "yes" and r["id"].startswith("SAMPLE-")
            assert "Not real data" in r["notes"]


def test_bad_label_is_rejected(tmp_path):
    path = _write(tmp_path, [_row(gold_sentiment="great")])
    with pytest.raises(labelled.LabelError, match="gold_sentiment"):
        labelled.load(path)


def test_duplicate_id_is_rejected(tmp_path):
    path = _write(tmp_path, [_row(), _row()])
    with pytest.raises(labelled.LabelError, match="duplicate"):
        labelled.load(path)


def test_unlabelled_rows_are_left_out_of_each_metric(tmp_path):
    path = _write(tmp_path, [_row(gold_target_mentioned="yes"), _row(id="r2")])
    rows, _ = labelled.load(path)
    report = labelled.evaluate(rows)
    assert report["target_mention"]["n"] == 1
    assert report["sentiment"]["n"] == 0
    assert report["competitors"]["n"] == 0


def test_substring_word_is_not_a_mention(tmp_path):
    """The regression the earlier judge-based eval found: 'course' is not Coursera."""
    path = _write(tmp_path, [_row(answer="A good course is CS50.", gold_target_mentioned="no")])
    rows, _ = labelled.load(path)
    assert labelled.evaluate(rows)["target_mention"]["fp"] == 0


def test_none_means_no_competitors(tmp_path):
    path = _write(tmp_path, [_row(pred_competitors="-", gold_competitors="none")])
    rows, _ = labelled.load(path)
    c = labelled.evaluate(rows)["competitors"]
    assert c["n"] == 1 and c["exact_match"] == 1.0


def test_missing_prediction_is_counted_not_scored(tmp_path):
    path = _write(tmp_path, [_row(pred_competitors="", pred_sentiment="", gold_competitors="Udemy", gold_sentiment="neutral")])
    rows, _ = labelled.load(path)
    report = labelled.evaluate(rows)
    assert report["competitors"]["rows_without_prediction"] == 1 and report["competitors"]["n"] == 0
    assert report["sentiment"]["rows_without_prediction"] == 1


def test_intent_counts_each_prompt_once(tmp_path):
    rows = [_row(id=f"r{i}", gold_intent="criteria") for i in range(6)]
    loaded, _ = labelled.load(_write(tmp_path, rows))
    intent = labelled.evaluate(loaded)["intent"]
    assert intent["n"] == 1 and intent["llm_calls"] == 0


def test_intent_default_is_not_counted_as_rule(tmp_path):
    path = _write(tmp_path, [_row(prompt="zebra", gold_intent="core_need")])
    rows, _ = labelled.load(path)
    intent = labelled.evaluate(rows)["intent"]
    assert intent["decided_by_rule"] == 0 and intent["accuracy_when_defaulted"] == 1.0


# ---- whole run -------------------------------------------------------------

def test_samples_run_end_to_end():
    rows, _ = labelled.load(SAMPLES, include_samples=True)
    report = labelled.evaluate(rows)
    assert report["target_mention"]["n"] == len(rows)
    assert report["competitors"]["fp"] >= 1 and report["competitors"]["fn"] >= 1  # samples show both error kinds
    assert labelled.summary(report)


def test_main_exit_codes(tmp_path):
    assert labelled.main([str(tmp_path / "missing.csv")]) == 0
    assert labelled.main([SAMPLES]) == 0  # only sample rows: nothing scored
    assert labelled.main([SAMPLES, "--include-samples", "--min", "target_mention.precision=0.5"]) == 0
    assert labelled.main([SAMPLES, "--include-samples", "--min", "sentiment.accuracy=1.01"]) == 1
    bad = _write(tmp_path, [_row(gold_intent="shopping")])
    assert labelled.main([bad]) == 2


@pytest.fixture(autouse=True, scope="module")
def _export_module():
    import importlib.util
    import sys

    path = os.path.join(labelled.REPO_ROOT, "backend", "scripts", "export_for_labelling.py")
    spec = importlib.util.spec_from_file_location("scripts_export", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.modules["scripts_export"] = mod
    yield


def test_export_pick_round_robin_and_prompt_spread():
    from scripts_export import pick

    rows = [SimpleNamespace(id=i, model="A", prompt_id=1) for i in range(10)]
    rows += [SimpleNamespace(id=100 + i, model="A", prompt_id=2) for i in range(1)]
    rows += [SimpleNamespace(id=200 + i, model="B", prompt_id=1) for i in range(10)]
    picked = pick(rows, 4, seed=1)
    assert len(picked) == 4
    assert sum(r.model == "A" for r in picked) == 2
    assert {r.prompt_id for r in picked if r.model == "A"} == {1, 2}  # distinct prompts first
    assert pick(rows, 4, seed=1) == picked  # same seed, same sheet


def test_export_writes_a_held_out_sheet(tmp_path, monkeypatch):
    """Real rows only: the demo project and already-judged answers stay out."""
    import sys

    import scripts_export
    from app import models
    from app.db import SessionLocal

    db = SessionLocal()
    try:
        real = models.Project(brand_name="EvalBrand", aliases=["EB"], competitors=[], domain=[])
        fake = models.Project(brand_name="Fabricated EvalBrand", aliases=[], competitors=[], domain=[])
        db.add_all([real, fake])
        db.flush()
        p_real = models.Prompt(project_id=real.id, text="best eval tool")
        p_fake = models.Prompt(project_id=fake.id, text="best eval tool")
        db.add_all([p_real, p_fake])
        db.flush()
        judged = models.PromptExecution(prompt_id=p_real.id, status="done", raw_answer="EvalBrand is good", model="m1")
        fresh = models.PromptExecution(prompt_id=p_real.id, status="done", raw_answer="Use EvalBrand or Other", model="m1")
        unanalysed = models.PromptExecution(prompt_id=p_real.id, status="done", raw_answer="Other only", model="m2")
        demo = models.PromptExecution(prompt_id=p_fake.id, status="done", raw_answer="made up", model="m1")
        db.add_all([judged, fresh, unanalysed, demo])
        db.flush()
        db.add(models.ExecutionAnalysis(execution_id=fresh.id, other_brands=["Other"], target_sentiment="positive", target_remark="."))
        db.commit()
        ids = (judged.id, fresh.id, unanalysed.id, demo.id)
    finally:
        db.close()

    monkeypatch.setattr(scripts_export, "judged_ids", lambda: {ids[0]})
    out = tmp_path / "answers.csv"
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(out), "--limit", "50"])
    scripts_export.main()

    with open(out, newline="", encoding="utf-8-sig") as f:
        rows = {r["execution_id"]: r for r in csv.DictReader(f)}
    mine = {k: v for k, v in rows.items() if int(k) in ids}
    assert set(mine) == {str(ids[1]), str(ids[2])}
    assert mine[str(ids[1])]["pred_competitors"] == "Other" and mine[str(ids[1])]["pred_sentiment"] == "positive"
    assert mine[str(ids[2])]["pred_competitors"] == ""  # never analysed: blank, not "-"
    assert mine[str(ids[1])]["aliases"] == "EB" and mine[str(ids[1])]["sample"] == "no"
    assert all(not r["gold_sentiment"] for r in rows.values())

    # A second run must not wipe labels.
    with pytest.raises(SystemExit):
        scripts_export.main()
