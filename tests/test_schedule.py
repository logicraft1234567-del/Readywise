"""A passed interview can only be rescheduled. Run with: python -m pytest tests/test_schedule.py"""
import json
from datetime import date, timedelta
from django.utils import timezone
from core.models import *
from core.services import schedule, logic, planner
from .test_planner import setup  # noqa: F401


def _open(c, ws):
    logic.ensure_seed(); ws.panel.set(Interviewer.objects.filter(owner=None)[:2]); c.post(f"/w/{ws.pk}/session/", {}); return Session.objects.filter(workspace=ws).latest("id")

def _turn(c, s): return c.post(f"/room/{s.pk}/turn/", json.dumps({"answer": None}), content_type="application/json")

def _missed(c): return [i for i in c.get("/notifications/").json()["items"] if i["type"] == "missed"]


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

def test_general_preparation_never_closes(client, setup):
    u, ws = setup; ws.general = True; ws.date = date.today() - timedelta(days=9); ws.save(); assert not schedule.passed(ws)


# ---- the bell ----
def test_an_interview_that_was_taken_is_not_missed(client, setup):
    u, ws = setup; ws.date = date.today() - timedelta(days=2); ws.save(); Session.objects.create(workspace=ws)   # a practice session started after the interview date
    assert not _missed(client)

def test_a_solo_interview_date_that_passed_is_in_the_bell_with_a_way_to_reschedule(client, setup):
    u, ws = setup; ws.date = date.today() - timedelta(days=2); ws.save()
    it = _missed(client); assert it and it[0]["title"].startswith("Interview date passed") and it[0]["label"] == "Reschedule" and it[0]["link"].endswith("#interview")
    client.post(f"/w/{ws.pk}/reschedule/", {"date": (date.today() + timedelta(days=3)).isoformat()}); assert not _missed(client)

def test_clear_all_hides_notifications_but_not_the_tasks_or_what_needs_an_answer(client, setup):
    u, ws = setup; ws.date = date.today() - timedelta(days=2); ws.save()
    before = client.get("/notifications/").json(); assert before["clearable"] >= 1 and _missed(client)
    after = client.post("/notifications/clear/").json()
    assert not [i for i in after["items"] if i["type"] == "missed"] and after["clearable"] == 0 and len(after["focus"]) == len(before["focus"])
    assert not _missed(client)   # it stays cleared on the next refresh
    assert planner.clearable({"type": "info"})

def test_a_cleared_notification_comes_back_when_it_changes(client, setup):
    u, ws = setup; ws.date = date.today() - timedelta(days=2); ws.save(); client.post("/notifications/clear/"); assert not _missed(client)
    ws.date = date.today() - timedelta(days=1); ws.save()   # rescheduled to another day that also went by: a new miss
    assert _missed(client)

def test_clear_all_needs_a_post_and_a_login(client, setup):
    assert client.get("/notifications/clear/").status_code == 405
    from django.test import Client
    assert Client().post("/notifications/clear/").status_code in (302, 401, 403)
