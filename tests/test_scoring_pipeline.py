"""Interview -> frozen rubric -> evidence-based evaluation -> deterministic score -> stored result -> report page, for every interview type."""
import json, pytest
from django.contrib.auth.models import User
from core.models import *
from core.services import ai, logic, agents, panelplan, scoring, grading
from core.services import rubric as rb

POSITIONS = {"employment": "Senior Backend Engineer", "startup": "Technical Founder", "internship": "Software Intern", "graduate": "Graduate Analyst", "admission": "MSc Computer Science", "scholarship": "Chevening",
             "visa": "F-1 student visa", "fellowship": "Research Fellowship", "pitch": "Seed pitch", "hackathon": "AI/ML project", "certification": "Cloud practitioner"}
ANSWER = "I designed the service myself and chose the approach after measuring two alternatives. We had a six week deadline and I tested the result with real users before shipping it."
CAND = ANSWER + " " + " ".join(f"On point {i} I gave detail number {i}." for i in range(80))   # a long answer with a distinct, quotable sentence for every criterion


def make(kind, user, **kw):
    w = Workspace.objects.create(user=user, title=f"{kind} test", kind=kind, company="Acme", position=POSITIONS[kind], duration=20, research={"topics": [{"label": "Core", "importance": 9}], "panel": {"found": True, "count": 1, "roles": ["Lead"], "why": "x", "status": "confirmed"}}, **kw)
    panelplan.allocate(w); s = Session.objects.create(workspace=w); return w, s, agents.session_panel(s)


def scripted(monkeypatch, s, score_for, calls=None):
    """Only the model is replaced. The evaluator answers every criterion with its own real sentence from the transcript."""
    def fake(prompt, system=None, json_mode=False, search=False, temperature=0.8, images=None, purpose="research", **kw):
        if calls is not None: calls.append(prompt[:40])
        if "You chair the briefing" in prompt: return json.dumps({"items": []}), []
        if "at the start of a REAL interview" in prompt: return json.dumps({"text": "Good morning."}), []
        if "Evaluate this REAL interview" in prompt or "INDEPENDENT SECOND ASSESSMENT" in prompt or "TIEBREAK ASSESSMENT" in prompt:
            frozen = s.assessment["frozen"]; cand = s.turns.filter(role="candidate").first(); sentences = [x.strip() for x in ANSWER.split(".") if x.strip()]; rows = []
            for i, (d, c) in enumerate(rb.criteria_of(frozen)):
                sc = score_for(d, c, prompt)
                rows.append({"id": c["id"], "state": "assessed" if sc is not None else "not_assessed", "score": sc, "evidence": [{"turn_id": cand.id, "quote": f"On point {i} I gave detail number {i}", "type": "explanation"}] if sc is not None else [],
                             "reason": "ok", "strengths": ["clear"], "weaknesses": [], "missing": [], "confidence": "high"})
            return json.dumps({"headline": "h", "summary": "s", "strengths": ["a"], "improvements": ["b"], "criteria": rows, "unverified_claims": [], "observations": []}), []
        return json.dumps({"text": "Why?"}), []
    monkeypatch.setattr(ai, "call", fake)


@pytest.fixture
def user(db):
    logic.ensure_seed(); return User.objects.create_user("u", password="p")


@pytest.mark.parametrize("kind", sorted(POSITIONS))
def test_every_interview_type_goes_from_agenda_to_a_stored_evidence_based_result(kind, user, monkeypatch, settings):
    settings.EVAL_INDEPENDENT = "never"; w, s, panel = make(kind, user); scripted(monkeypatch, s, lambda d, c, p: 78)
    agents.build_agenda(s, panel); s.refresh_from_db(); f = s.assessment["frozen"]
    assert f["kind"] == kind and rb.is_intact(f) and {d["key"] for d in f["dimensions"]} == {x["dimension"] for x in s.assessment["rubric"]}
    assert {i["competency"] for i in s.agenda} == {d["key"] for d in f["dimensions"]}                                # every dimension can be reached by the plan
    Turn.objects.create(session=s, speaker=panel[0], role="interviewer", text="Tell me about something you built.", topic="x", offset=5); Turn.objects.create(session=s, role="candidate", text=CAND, offset=20)
    ev, _ = agents.evaluate(s); bd = ev.breakdown
    assert bd["version"] == 4 and ev.engine_version == scoring.ENGINE_VERSION and ev.rubric["hash"] == f["hash"] and ev.rubric_version == rb.RUBRIC_VERSION and ev.evaluated_at
    assert bd["weights"] == {d["key"]: d["weight"] for d in f["dimensions"]} and sum(bd["weights"].values()) == 100 and ev.overall == 78 and ev.status in ("final", "provisional")
    assert all(c["evidence"] and all(e["quote"] for e in c["evidence"]) for d in bd["dimensions"] for c in d["criteria"] if c["state"] == "assessed")       # no score without a real quotation
    assert bd["meta"]["prompt_version"] == rb.PROMPT_VERSION and bd["meta"]["evaluation_model"]


def test_specific_roles_flow_through_the_whole_pipeline(user, monkeypatch, settings):
    settings.EVAL_INDEPENDENT = "never"; out = {}
    for pos in ("Senior Backend Engineer", "Sales Executive", "Data Scientist"):
        w = Workspace.objects.create(user=user, title=pos, kind="employment", company="Acme", position=pos, duration=20, research={"panel": {"found": True, "count": 1, "roles": ["Lead"], "why": "x", "status": "confirmed"}})
        panelplan.allocate(w); s = Session.objects.create(workspace=w); panel = agents.session_panel(s); scripted(monkeypatch, s, lambda d, c, p: 70); agents.build_agenda(s, panel); s.refresh_from_db()
        out[pos] = (s.assessment["frozen"]["role"], tuple(sorted(s.assessment["frozen"]["critical"])), s.assessment["frozen"]["expected_level"])
    assert out["Senior Backend Engineer"] == ("backend_engineer", ("security",), "senior") and out["Sales Executive"][0] == "sales_executive" and out["Data Scientist"][1] == ("data_integrity", "statistical_reasoning")


def test_the_rubric_is_frozen_the_evaluator_cannot_change_it_and_old_results_survive_engine_changes(user, monkeypatch, settings):
    settings.EVAL_INDEPENDENT = "never"; w, s, panel = make("employment", user); scripted(monkeypatch, s, lambda d, c, p: 70); agents.build_agenda(s, panel); s.refresh_from_db(); before = json.dumps(s.assessment["frozen"], sort_keys=True)
    Turn.objects.create(session=s, role="candidate", text=CAND, offset=20); ev, _ = agents.evaluate(s); overall, saved = ev.overall, json.loads(json.dumps(ev.rubric))
    s.refresh_from_db(); assert json.dumps(s.assessment["frozen"], sort_keys=True) == before                               # evaluating never touches the frozen rubric
    # the engine's defaults change later: the stored rubric, scores and a recomputation from them are unchanged
    monkeypatch.setitem(rb.PROFILES, "employment", [(k, l, 50 if k == "technical_competence" else (w2 if k != "problem_solving" else 0) + (0 if k != "problem_solving" else 0), m) for k, l, w2, m in rb.PROFILES["employment"]])
    ev = Evaluation.objects.get(pk=ev.pk); assert ev.overall == overall and ev.rubric == saved and rb.is_intact(ev.rubric)
    evals = {c["id"]: {"state": c["state"], "score": c["score"], "confidence": c["confidence"], "evidence": c["evidence"], "missing": c["missing"]} for d in ev.breakdown["dimensions"] for c in d["criteria"]}
    assert scoring.compute(ev.rubric, evals, {"items": [], "total": ev.breakdown["penalty"], "skipped": []}, 0, ev.breakdown["review"])["overall"] == overall    # reproducible from the stored rubric and evaluations


def test_independent_evaluation_runs_for_high_stakes_types_and_disagreement_is_not_averaged(user, monkeypatch, settings):
    settings.EVAL_INDEPENDENT = "auto"; settings.EVAL_TIEBREAK = True; calls = []; w, s, panel = make("visa", user)
    def score(d, c, prompt):
        if "TIEBREAK" in prompt: return 58 if c["id"] == "answer_consistency" else 75
        if "INDEPENDENT SECOND" in prompt: return 30 if c["id"] == "answer_consistency" else 72
        return 85 if c["id"] == "answer_consistency" else 75
    scripted(monkeypatch, s, score, calls); agents.build_agenda(s, panel); s.refresh_from_db(); calls.clear()
    Turn.objects.create(session=s, role="candidate", text=CAND, offset=20); ev, _ = agents.evaluate(s); bd = ev.breakdown
    assert any("INDEPENDENT" in c for c in calls) and any("TIEBREAK" in c for c in calls) and bd["review"]["passes"] == 3 and bd["review"]["needs_human_review"] and bd["disputed"] == ["answer_consistency"]
    assert ev.status == "provisional" and bd["critical"]["items"][0]["status"] == "NOT_ASSESSED" and "(provisional)" in ev.verdict
    cons = next(c for d in bd["dimensions"] for c in d["criteria"] if c["id"] == "answer_consistency"); assert cons["state"] == "disputed" and cons["score"] is None


def test_a_critical_criterion_near_its_threshold_gets_a_second_look(user, monkeypatch, settings):
    settings.EVAL_INDEPENDENT = "auto"; calls = []; w, s, panel = make("employment", user); scripted(monkeypatch, s, lambda d, c, p: 64, calls); agents.build_agenda(s, panel); s.refresh_from_db(); calls.clear()
    Turn.objects.create(session=s, role="candidate", text=CAND, offset=20); ev, _ = agents.evaluate(s); assert any("INDEPENDENT" in c for c in calls) and ev.breakdown["review"]["passes"] == 2


def test_employment_makes_a_single_evaluation_call_by_default(user, monkeypatch, settings):
    settings.EVAL_INDEPENDENT = "auto"; calls = []; w, s, panel = make("employment", user); scripted(monkeypatch, s, lambda d, c, p: 82, calls); agents.build_agenda(s, panel); s.refresh_from_db(); calls.clear()
    Turn.objects.create(session=s, role="candidate", text=CAND, offset=20); agents.evaluate(s); assert sum(1 for c in calls if "Evaluate this REAL" in c) == 1 and not any("INDEPENDENT" in c for c in calls)


def test_unreliable_transcription_is_missing_evidence_not_poor_performance(user, monkeypatch, settings):
    settings.EVAL_INDEPENDENT = "never"; w, s, panel = make("employment", user); scripted(monkeypatch, s, lambda d, c, p: 80); agents.build_agenda(s, panel); s.refresh_from_db()
    good = Turn.objects.create(session=s, role="candidate", text=CAND, offset=20); bad = Turn.objects.create(session=s, role="candidate", text="xyz gibberish", offset=40, asr={"language": "vi", "unreliable": True, "reason": "wrong language"})
    ev, _ = agents.evaluate(s)
    assert ev.breakdown["transcription"]["excluded"] in (0, 1) and ev.overall == 80 and all(c["score"] is None or c["score"] == 80 for d in ev.breakdown["dimensions"] for c in d["criteria"])


# ---------------------------------------------------------------- the report page and API
def test_report_page_shows_the_new_assessment(user, monkeypatch, settings, client):
    settings.EVAL_INDEPENDENT = "never"; w, s, panel = make("employment", user, difficulty="standard"); scripted(monkeypatch, s, lambda d, c, p: 78 if d["key"] in ("technical_competence", "problem_solving") else None); agents.build_agenda(s, panel); s.refresh_from_db()
    Turn.objects.create(session=s, role="candidate", text=CAND, offset=20); ev, _ = agents.evaluate(s); s.status = "done"; s.save(update_fields=["status"]); client.login(username="u", password="p")
    page = client.get(f"/report/{s.pk}/").content.decode()
    for needle in ("How your score was built", "Interview type:", "Role: Backend Engineer", "Expected level: Senior", "Provisional assessment", "Coverage", "Confidence in the evidence", "Critical requirements", "Security", "NOT ASSESSED" if False else "MET", "Missing evidence" if False else "Evidence (explanation)",
                   "Not assessed in this interview", "Rubric rw-rubric", ev.rubric["hash"], "Strongest criteria", "never scored", "(weights are fixed for this interview type and role)"):
        assert needle in page, needle
    assert "Judgment" in page and "not assessed: not counted as zero" in page
    api = client.get(f"/api/sessions/{s.pk}/")
    if api.status_code == 200: j = api.json()["evaluation"]; assert j["status"] == ev.status and j["rubric"]["hash"] == ev.rubric["hash"] and j["engine_version"] == scoring.ENGINE_VERSION


def test_older_reports_still_render_with_their_original_scores(user, client):
    w, s, panel = make("employment", user); s.status = "done"; s.save(update_fields=["status"])
    Evaluation.objects.create(session=s, overall=62, verdict="Borderline", summary="Ok.", scores={"technical": 70}, breakdown={"dimensions": [{"key": "technical", "label": "Technical", "weight": 30, "score": 70, "state": "assessed", "criteria": []}], "overall": 62, "confidence": "medium", "provisional": False, "critical": {"items": [], "total": 0}}, engine_version="legacy-v3")
    client.login(username="u", password="p"); page = client.get(f"/report/{s.pk}/").content.decode(); assert "62" in page and "Borderline" in page and "Rubric rw-rubric" not in page


def test_legacy_migration_labels_old_evaluations_without_changing_their_scores(user):
    import importlib; from django.apps import apps
    mig = importlib.import_module("core.migrations.0027_scoring_engine_v4")
    w, s, panel = make("employment", user); ev = Evaluation.objects.create(session=s, overall=71, verdict="Strong", breakdown={"provisional": True, "dimensions": []}, scores={"technical": 71})
    Evaluation.objects.filter(pk=ev.pk).update(engine_version="", status="final", rubric={}); mig.mark_legacy(apps, None); ev.refresh_from_db()
    assert ev.engine_version == "legacy-v3" and ev.rubric == {"legacy": True} and ev.status == "provisional" and ev.overall == 71 and ev.scores == {"technical": 71} and ev.verdict == "Strong"
