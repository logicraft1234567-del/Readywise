"""A passed interview can only be rescheduled; a team interview waits for the team (the coordinator can carry on without them).
Not yet executed in the authoring environment (it had no Django); run with: python -m pytest tests/test_schedule_lobby.py"""
import json
from datetime import date, timedelta
from django.utils import timezone
from core.models import *
from core.services import lobby, schedule, logic
from .test_planner import setup  # noqa: F401
from .test_team import member, pitch


def _open(c, ws):
    logic.ensure_seed(); ws.panel.set(Interviewer.objects.filter(owner=None)[:2]); c.post(f"/w/{ws.pk}/session/", {}); return Session.objects.filter(workspace=ws).latest("id")

def _turn(c, s): return c.post(f"/room/{s.pk}/turn/", json.dumps({"answer": None}), content_type="application/json")


# ---- a passed interview ----
def test_a_solo_interview_whose_day_has_passed_cannot_be_started(client, setup):
    u, ws = setup; ws.date = date.today() - timedelta(days=1); ws.save()
    assert schedule.passed(ws)
    r = client.post(f"/w/{ws.pk}/session/", {}); assert r.status_code == 302 and not Session.objects.exists()
    html = client.get(f"/w/{ws.pk}/").content.decode(); assert "This interview time has passed" in html and "Reschedule" in html and "Enter interview room" not in html

def test_rescheduling_a_solo_interview_opens_the_room_again(client, setup):
    u, ws = setup; ws.date = date.today() - timedelta(days=3); ws.save()
    assert client.post(f"/w/{ws.pk}/reschedule/", {"date": (date.today() - timedelta(days=1)).isoformat()}).status_code == 302
    ws.refresh_from_db(); assert schedule.passed(ws)   # a day that is already gone does not count
    assert client.post(f"/w/{ws.pk}/reschedule/", {"date": (date.today() + timedelta(days=4)).isoformat()}).status_code == 302
    ws.refresh_from_db(); assert not schedule.passed(ws) and ws.date == date.today() + timedelta(days=4)
    assert client.post(f"/w/{ws.pk}/session/", {}).status_code == 302 and Session.objects.filter(workspace=ws).exists()

def test_a_room_that_never_started_cannot_be_entered_after_its_time(client, setup):
    u, ws = setup; s = _open(client, ws)
    ws.date = date.today() - timedelta(days=1); ws.save()
    assert client.get(f"/room/{s.pk}/").status_code == 302 and _turn(client, s).status_code == 403

def test_a_team_time_passes_fifteen_minutes_after_it_starts(client, setup):
    u, _ = setup; ws = pitch(u); now = timezone.now()
    ws.scheduled_at = now - timedelta(minutes=10); ws.save(); assert not schedule.passed(ws, now)
    ws.scheduled_at = now - timedelta(minutes=20); ws.save(); assert schedule.passed(ws, now)
    k, m, c = member(ws, "kola@gmail.com"); assert b"has passed" in client.get(f"/w/{ws.pk}/team/").content
    assert client.post(f"/w/{ws.pk}/reschedule/", {"date": (date.today() + timedelta(days=2)).isoformat()}).status_code == 302   # teams pick the time on the team page
    ws.refresh_from_db(); assert schedule.passed(ws)

def test_general_preparation_never_closes(client, setup):
    u, ws = setup; ws.general = True; ws.date = date.today() - timedelta(days=9); ws.save(); assert not schedule.passed(ws)


# ---- the team waiting room ----
def test_a_team_interview_does_not_start_until_the_team_is_ready(client, setup):
    u, ws = setup; k, m, c = member(ws, "kola@gmail.com"); s = _open(client, ws)
    assert lobby.is_team(ws) and _turn(client, s).status_code == 409   # nobody is ready: it will not start
    assert _turn(c, s).status_code == 409   # and a teammate cannot start it at all
    r = c.post(f"/room/{s.pk}/lobby/ready/", {"ready": "1"}); assert r.status_code == 200 and r.json()["all_ready"] is True
    assert c.post(f"/room/{s.pk}/lobby/go/").status_code in (403, 404)   # only the coordinator opens it
    assert _turn(client, s).status_code == 409   # ready, but the coordinator has not pressed join yet
    assert client.post(f"/room/{s.pk}/lobby/go/").json()["left"] == []
    assert Session.objects.get(pk=s.pk).lobby["go"] is True

def test_the_coordinator_can_continue_without_the_people_who_are_not_ready(client, setup):
    u, ws = setup; k, m, c = member(ws, "kola@gmail.com"); s = _open(client, ws)
    st = client.get(f"/room/{s.pk}/lobby/").json(); assert st["ready"] == 0 and st["total"] == 1 and not st["all_ready"] and st["waiting"]
    r = client.post(f"/room/{s.pk}/lobby/go/"); assert r.status_code == 200 and len(r.json()["left"]) == 1
    late = c.post(f"/room/{s.pk}/lobby/ready/", {"ready": "1"}); assert late.status_code == 400   # too late to check in
    assert c.get(f"/room/{s.pk}/lobby/").json()["go"] is True and c.get(f"/room/{s.pk}/lobby/").json()["me_skipped"] is True

def test_a_solo_interview_has_no_waiting_room(client, setup):
    u, ws = setup; s = _open(client, ws); assert not lobby.is_team(ws) and lobby.gate(s, u) is None
    assert b'id="wr"' not in client.get(f"/room/{s.pk}/").content

def test_teammates_are_asked_to_check_in_from_the_bell(client, setup):
    u, ws = setup; k, m, c = member(ws, "kola@gmail.com"); s = _open(client, ws)
    n = c.get("/notifications/").json(); it = [i for i in n["items"] if i["type"] == "lobby"]
    assert it and it[0]["link"] == f"/room/{s.pk}/" and it[0]["cat"] == "interview" and n["count"] >= 1
    c.post(f"/room/{s.pk}/lobby/ready/", {"ready": "1"}); assert not [i for i in c.get("/notifications/").json()["items"] if i["type"] == "lobby"]
    assert not [i for i in client.get("/notifications/").json()["items"] if i["type"] == "lobby"]   # the coordinator is not asked

def test_the_room_shows_the_team_to_everyone_and_hides_the_device_check_from_teammates(client, setup):
    u, ws = setup; k, m, c = member(ws, "kola@gmail.com"); s = _open(client, ws)
    mine = client.get(f"/room/{s.pk}/").content.decode(); assert 'id="wr"' in mine and "Continue without them" in mine and 'id="go"' in mine
    theirs = c.get(f"/room/{s.pk}/").content.decode(); assert 'id="wr"' in theirs and "I am ready" in theirs and 'class="rm-check" hidden' in theirs
