"""The benchmark framework. The built-in cases are SYNTHETIC: these tests prove the engine and the framework behave as designed, not that scoring is scientifically valid."""
import json
from core.services import calibration as C, rubric as R


def test_builtin_cases_are_labelled_synthetic_and_cover_all_types_and_scenarios():
    cases = C.builtin_cases(); assert all(c["label"] == "synthetic" for c in cases) and {c["kind"] for c in cases} == set(R.PROFILES)
    ids = {c["id"] for c in cases}
    for need in ("incomplete-assessment", "strong-theory-poor-practice", "strong-practice-weak-theory", "concise-excellent", "long-irrelevant", "conflicting-evidence", "missing-evidence", "incorrect-transcription", "misleading-claims"): assert need in ids
    for k in R.PROFILES:
        for lv in ("weak", "average", "strong", "exceptional"): assert f"{k}-{lv}" in ids
    assert "NOT validation" in C.SYNTHETIC_NOTICE


def test_metrics_on_synthetic_cases_show_the_safeguards_work():
    rep = C.run_all(); assert "SYNTHETIC" in rep["notice"] and rep["cases"] >= 50 and set(rep["kinds_covered"]) == set(R.PROFILES)
    assert rep["mean_absolute_error"] <= 1.0 and rep["band_agreement_kappa"] >= 0.95 and rep["inter_rater_icc"] >= 0.9 and rep["evaluator_agreement"] >= 0.9
    assert rep["score_consistency"] == 1.0 and rep["missing_evidence_handling"] == 1.0 and rep["critical_status_accuracy"] == 1.0 and rep["status_accuracy"] == 1.0
    assert 0.9 <= rep["evidence_citation_accuracy"] < 1.0      # the fabricated quotations in the misleading-claims and transcription cases are caught, so it is below 100%


def test_scenario_outcomes():
    by = {c["id"]: C.run_case(c)["breakdown"] for c in C.builtin_cases()}
    assert by["incomplete-assessment"]["status"] == "provisional" and by["incomplete-assessment"]["overall"] == 76
    assert by["strong-theory-poor-practice"]["overall"] == 68 and {d["key"]: d["score"] for d in by["strong-theory-poor-practice"]["dimensions"]}["execution"] == 30
    assert by["concise-excellent"]["overall"] == 90 and by["long-irrelevant"]["overall"] == 22
    assert by["incorrect-transcription"]["overall"] is None and by["incorrect-transcription"]["status"] == "inconclusive" and by["misleading-claims"]["overall"] is None
    assert by["conflicting-evidence"]["disputed"] == ["answer_consistency"] and by["conflicting-evidence"]["status"] == "provisional"
    assert by["certification-core-not-met"]["critical"]["not_met"] == 1 and by["certification-core-not-met"]["overall"] == 57
    for lv, (lo, hi) in {"weak": (20, 39), "average": (60, 74), "strong": (75, 89), "exceptional": (90, 100)}.items(): assert lo <= by[f"employment-{lv}"]["overall"] <= hi


def test_the_same_answers_are_judged_against_the_level_of_the_candidate():
    junior, senior = R.build("employment", "Junior Backend Engineer"), R.build("employment", "Principal Backend Engineer")
    assert junior["expected_level"] == "junior" and senior["expected_level"] == "expert" and R.criteria_of(junior)[0][1]["anchors"]["60"] != R.criteria_of(senior)[0][1]["anchors"]["60"]


def test_icc_and_kappa_are_computed_correctly():
    assert C.icc_2_1([(10, 10), (50, 50), (90, 90), (30, 30)]) == 1.0 and C.icc_2_1([(1, 2)]) is None
    assert C.icc_2_1([(10, 90), (50, 50), (90, 10), (30, 70)]) < 0 and C.cohen_kappa(["a", "b", "a"], ["a", "b", "a"]) == 1.0 and C.cohen_kappa(["a", "a", "b", "b"], ["a", "b", "a", "b"]) == 0.0


def test_human_reviewed_cases_can_be_loaded_in_the_same_schema(tmp_path):
    case = C.builtin_cases()[0]; case = dict(case, label="human"); p = tmp_path / "cases.json"; p.write_text(json.dumps([case]))
    rep = C.run_all(C.load_json(str(p))); assert rep["notice"] == "Human-reviewed reference assessments." and rep["cases"] == 1


def test_calibrate_command_runs(capsys):
    from django.core.management import call_command; call_command("calibrate"); out = capsys.readouterr().out
    assert "SYNTHETIC" in out and "mean_absolute_error" in out and "inter_rater_icc" in out
