"""A failed evaluation never traps the candidate: the report says so and can run it again. The new interviewers are seeded, three of them on the board."""
from django.utils import timezone
from datetime import timedelta
from core.models import Interviewer, Session
from core.services import logic
from tests.test_flow import client_in, post_json  # noqa: F401
from tests.test_room_live import _session

def test_job_reports_the_failure_in_plain_words_and_the_reason(client_in):
    c = client_in; ws, s = _session(c)
    s.status = "error"; s.assessment = {"eval_error": "AIError: rate limited"}; s.save()
    d = c.get(f"/room/{s.pk}/job/").json()
    assert d["state"] == "error" and "saved" in d["error"] and "rate limited" in d["detail"]

def test_report_of_a_failed_evaluation_offers_to_run_it_again(client_in):
    c = client_in; ws, s = _session(c)
    s.status = "error"; s.ended_at = timezone.now(); s.save()
    html = c.get(f"/report/{s.pk}/").content.decode()
    assert "did not finish" in html and f"/room/{s.pk}/retry/" in html

def test_report_stuck_in_evaluating_offers_the_retry_too(client_in):
    c = client_in; ws, s = _session(c)
    s.status = "evaluating"; s.ended_at = timezone.now() - timedelta(minutes=10); s.save()
    assert f"/room/{s.pk}/retry/" in c.get(f"/report/{s.pk}/").content.decode()
    s.ended_at = timezone.now(); s.save()
    html = c.get(f"/report/{s.pk}/").content.decode()
    assert "Still evaluating" in html and f"/room/{s.pk}/retry/" not in html

def test_retry_starts_a_new_evaluation_without_reopening_the_room(client_in, monkeypatch):
    c = client_in; ws, s = _session(c); calls = []
    from core import jobs
    monkeypatch.setattr(jobs, "dispatch", lambda task, *a: calls.append(a) or False)
    s.status = "error"; s.ended_at = timezone.now(); s.assessment = {"eval_error": "x"}; s.save()
    r = c.post(f"/room/{s.pk}/retry/", data="{}", content_type="application/json"); assert r.status_code == 200
    s.refresh_from_db(); assert s.status == "evaluating" and "eval_error" not in (s.assessment or {}) and calls and calls[0][0] == s.pk

def test_retry_is_refused_for_an_interview_that_has_not_ended(client_in):
    c = client_in; ws, s = _session(c)
    s.ended_at = None; s.status = "open"; s.save()
    assert c.post(f"/room/{s.pk}/retry/", data="{}", content_type="application/json").status_code == 400

def test_new_interviewers_are_seeded_and_three_sit_on_the_board(db):
    logic.ensure_seed(); built_in = Interviewer.objects.filter(owner=None)
    assert built_in.count() == len(logic.SEED) == 18
    board = built_in.filter(position__startswith="Board Member")
    assert {b.name for b in board} == {"Ngozi", "Richard", "Eleanor"}
    assert {"Tunde", "Marcus", "Camille", "Antoine", "Kelechi"} <= {i.name for i in built_in}
    for i in built_in:
        assert i.question_bank and i.rubric and i.voice_name
    logic.ensure_seed(); assert Interviewer.objects.filter(owner=None).count() == 18   # seeding twice never duplicates
