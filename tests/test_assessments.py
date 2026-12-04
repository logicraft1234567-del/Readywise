"""Assessment stages: one interview made of several assessments, fitted to the chosen length and to the interview type."""
import json
import pytest
from django.test import override_settings
from core.models import Workspace, Session, Interviewer
from core.services import assessments as A


def ws_of(kind, minutes, position="Account Manager", title="Role"):
    class W: pass
    w = W(); w.kind = kind; w.duration = minutes; w.position = position; w.title = title; w.research = {}
    return w


@pytest.mark.parametrize("kind", ["startup", "employment", "internship", "graduate", "admission", "scholarship", "visa", "fellowship", "pitch", "hackathon", "certification"])
def test_every_interview_type_has_a_plan_that_fills_exactly_the_chosen_length(kind):
    for minutes in (10, 20, 30, 45, 60, 90, 120):
        for tier in (1, 2, 3):
            st = A.plan_for(ws_of(kind, minutes, "Senior Backend Developer"), tier)
            assert st and st[0]["start"] == 0 and st[-1]["end"] == minutes * 60
            assert all(a["end"] == b["start"] for a, b in zip(st, st[1:])), "stages run back to back"
            assert all(s["end"] > s["start"] for s in st)


def test_tiers_grow_the_interview_and_the_final_tier_has_the_most():
    for kind in ("employment", "graduate", "scholarship", "pitch"):
        n = [len(A.chosen(ws_of(kind, 60, "Software Engineer"), t)) for t in (1, 2, 3)]
        assert n[0] == 3 or kind in ("startup",) or n[0] >= 2
        assert n[0] <= n[1] <= n[2] and n[2] > n[0]


def test_tier_one_is_three_stages_for_a_technical_job_and_the_stages_depend_on_the_type():
    assert A.chosen(ws_of("employment", 45, "Software Engineer"), 1) == ["panel", "behavioural", "role_skills"]
    assert A.chosen(ws_of("graduate", 45), 1) == ["panel", "behavioural", "case"]
    assert A.chosen(ws_of("scholarship", 45), 1) == ["panel", "behavioural", "oral_defence"]
    assert A.chosen(ws_of("pitch", 30), 1) == ["presentation", "cross_exam", "rapid_fire"]
    assert A.chosen(ws_of("internship", 45, "Software Engineering Intern"), 1) == ["panel", "behavioural", "technical_task"]


def test_a_technical_stage_only_runs_for_a_technical_role():
    assert "technical_task" in A.chosen(ws_of("internship", 45, "Software Engineering Intern"), 1)
    assert "technical_task" not in A.chosen(ws_of("internship", 45, "Marketing Intern"), 1)
    assert "system_design" not in A.chosen(ws_of("startup", 45, "Sales Lead"), 3)


def test_a_short_interview_keeps_every_conversation_stage_and_only_drops_a_task_that_cannot_fit():
    w = ws_of("employment", 8, "Software Engineer"); st = A.plan_for(w, 3)
    assert {"panel", "behavioural", "role_skills", "case", "rapid_fire", "roleplay", "presentation", "cross_exam"} <= {s["key"] for s in st}
    assert "technical_task" not in {s["key"] for s in st} and st[-1]["end"] == 8 * 60


def test_an_interview_is_lengthened_until_every_stage_can_run():
    class W(object):
        saved = None
        def save(self, update_fields=None): W.saved = update_fields
    w = W(); w.kind = "pitch"; w.duration = 5; w.position = "Founder"; w.title = "Orbit"; w.research = {}
    changed = A.ensure_full_length(w)
    assert changed == (5, A.full_length(w)) and w.duration == A.full_length(w) and W.saved == ["duration"]
    assert {s["key"] for s in A.plan_for(w)} == set(A.chosen(w))   # nothing dropped
    assert A.ensure_full_length(w) is None


def test_the_candidate_never_sees_the_interviewers_instructions():
    st = A.plan_for(ws_of("employment", 45), 1)
    assert all("directive" not in s for s in A.public(st))
    assert "CROSS-EXAMINATION" in A.directive({"key": "cross_exam", "label": "Cross-examination", "mode": "talk", "minutes": 5}, True, False)
    assert "FIRST turn" in A.directive(st[0], True, False) and "FIRST turn" not in A.directive(st[0], False, False)


def test_which_stage_a_moment_belongs_to():
    st = A.plan_for(ws_of("employment", 30), 1)
    assert A.index_at(st, 0) == 0 and A.index_at(st, st[1]["start"] + 1) == 1 and A.index_at(st, 99999) == len(st) - 1


@pytest.mark.django_db
def test_the_room_shows_the_parts_and_each_turn_reports_the_current_stage(client, django_user_model, monkeypatch):
    from core.services import agents
    u = django_user_model.objects.create_user("a1", password="x"); client.login(username="a1", password="x")
    ws = Workspace.objects.create(user=u, title="Grad scheme", kind="graduate", duration=30)
    for n in ("A", "B"): ws.panel.add(Interviewer.objects.create(name=n, position="Manager", focus="communication"))
    s = Session.objects.create(workspace=ws)
    html = client.get(f"/room/{s.pk}/").content.decode()
    assert "This interview has 3 parts" in html and "Business case" in html
    s.refresh_from_db(); assert len(s.stages) == 3 and s.stages[-1]["end"] == 1800
    turn = type("T", (), {"speaker": ws.panel.first(), "text": "Hello.", "end_reason": "", "id": 1, "grounded": None, "challenge": None})()
    monkeypatch.setattr(agents, "next_turn", lambda sess, el: (turn, False, True))
    r = client.post(f"/room/{s.pk}/turn/", data=json.dumps({"answer": None}), content_type="application/json").json()
    assert r["stage"]["label"] == "Panel interview" and r["stage"]["n"] == 3 and r["stage"]["i"] == 1


@pytest.mark.django_db
def test_a_rapid_fire_stage_shortens_the_answer_time(client, django_user_model, monkeypatch):
    from core.services import agents
    u = django_user_model.objects.create_user("a2", password="x"); client.login(username="a2", password="x")
    ws = Workspace.objects.create(user=u, title="Visa", kind="visa", duration=20)
    ws.panel.add(Interviewer.objects.create(name="A", position="Officer", focus="communication"))
    s = Session.objects.create(workspace=ws); A.ensure(s)
    s.stages = [dict(x, start=0, end=1200) if x["key"] == "rapid_fire" else dict(x, start=1200, end=1201) for x in s.stages]; s.save()
    s.stages = [x for x in s.stages if x["key"] == "rapid_fire"]; s.stages[0].update(start=0, end=1200); s.save()
    turn = type("T", (), {"speaker": ws.panel.first(), "text": "Name?", "end_reason": "", "id": 1, "grounded": None, "challenge": None})()
    monkeypatch.setattr(agents, "next_turn", lambda sess, el: (turn, False, False))
    r = client.post(f"/room/{s.pk}/turn/", data=json.dumps({"answer": None}), content_type="application/json").json()
    assert r["limit"] == 45


@pytest.mark.django_db
def test_the_report_lists_the_parts_that_ran(client, django_user_model):
    from core.models import Turn, Evaluation
    u = django_user_model.objects.create_user("a3", password="x"); client.login(username="a3", password="x")
    ws = Workspace.objects.create(user=u, title="Grad scheme", kind="graduate", duration=30)
    s = Session.objects.create(workspace=ws, status="done"); A.ensure(s)
    Turn.objects.create(session=s, role="interviewer", text="Hi", offset=5); Turn.objects.create(session=s, role="candidate", text="Hello", offset=20)
    Evaluation.objects.create(session=s, overall=60, scores={}, plain={})
    h = client.get(f"/report/{s.pk}/").content.decode()
    assert "The parts of this interview" in h and "Business case" in h and "not reached" in h
