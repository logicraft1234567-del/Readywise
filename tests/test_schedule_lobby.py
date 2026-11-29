"""A missed interview is never rescheduled, only another time can be set; a team interview waits for the team (the coordinator can carry on without them).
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

def _check(c, s, cam=True, mic=True): return c.post(f"/room/{s.pk}/lobby/check/", json.dumps({"cam": cam, "mic": mic}), content_type="application/json")

def _turn(c, s): return c.post(f"/room/{s.pk}/turn/", json.dumps({"answer": None}), content_type="application/json")


# ---- a passed interview ----
def test_a_solo_interview_whose_day_has_passed_cannot_be_started(client, setup):
    u, ws = setup; ws.date = date.today() - timedelta(days=1); ws.save()
    assert schedule.passed(ws)
    r = client.post(f"/w/{ws.pk}/session/", {}); assert r.status_code == 302 and not Session.objects.exists()
    html = client.get(f"/w/{ws.pk}/").content.decode(); assert "This interview was missed" in html and "cannot be rescheduled" in html and "Set another time" in html and "Enter interview room" not in html

def test_setting_another_time_for_a_solo_interview_opens_the_room_again(client, setup):
    u, ws = setup; ws.date = date.today() - timedelta(days=3); ws.save()
    assert client.post(f"/w/{ws.pk}/reschedule/", {"date": (date.today() + timedelta(days=4)).isoformat()}).status_code == 404   # there is no rescheduling any more
    assert client.post(f"/w/{ws.pk}/newtime/", {"date": (date.today() - timedelta(days=1)).isoformat()}).status_code == 302
    ws.refresh_from_db(); assert schedule.passed(ws)   # a day that is already gone does not count
    assert client.post(f"/w/{ws.pk}/newtime/", {"date": (date.today() + timedelta(days=4)).isoformat()}).status_code == 302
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
    assert client.post(f"/w/{ws.pk}/newtime/", {"date": (date.today() + timedelta(days=2)).isoformat()}).status_code == 302   # teams pick the time on the team page
    ws.refresh_from_db(); assert schedule.passed(ws)

def test_general_preparation_never_closes(client, setup):
    u, ws = setup; ws.general = True; ws.date = date.today() - timedelta(days=9); ws.save(); assert not schedule.passed(ws)


# ---- the team waiting room ----
def test_a_team_interview_does_not_start_until_the_team_is_ready(client, setup):
    u, ws = setup; k, m, c = member(ws, "kola@gmail.com"); s = _open(client, ws)
    assert lobby.is_team(ws) and _turn(client, s).status_code == 409   # nobody is ready: it will not start
    assert _turn(c, s).status_code == 403   # and a teammate cannot start it at all: only the coordinator's room runs the panel
    assert c.post(f"/room/{s.pk}/lobby/ready/", {"ready": "1"}).status_code == 400   # the camera check comes before the lobby
    assert _check(c, s).status_code == 200
    r = c.post(f"/room/{s.pk}/lobby/ready/", {"ready": "1"}); assert r.status_code == 200 and r.json()["all_ready"] is True
    assert c.post(f"/room/{s.pk}/lobby/go/").status_code in (403, 404)   # only the coordinator opens it
    assert _turn(client, s).status_code == 409   # ready, but the coordinator has not pressed join yet
    assert client.post(f"/room/{s.pk}/lobby/go/").status_code == 400   # and the coordinator checks the camera first too
    _check(client, s); assert client.post(f"/room/{s.pk}/lobby/go/").json()["left"] == []
    assert Session.objects.get(pk=s.pk).lobby["go"] is True

def test_the_coordinator_can_continue_without_the_people_who_are_not_ready(client, setup):
    u, ws = setup; k, m, c = member(ws, "kola@gmail.com"); s = _open(client, ws)
    st = client.get(f"/room/{s.pk}/lobby/").json(); assert st["ready"] == 0 and st["total"] == 1 and not st["all_ready"] and st["waiting"]
    _check(client, s); r = client.post(f"/room/{s.pk}/lobby/go/"); assert r.status_code == 200 and len(r.json()["left"]) == 1
    st = c.get(f"/room/{s.pk}/lobby/").json(); assert st["go"] is True and st["me_skipped"] is True and not st["me_ready"]
    assert [i for i in c.get("/notifications/").json()["items"] if i["type"] == "lobby" and "in progress" in i["message"]]   # the bell says it is running and they can still join
    _check(c, s); assert c.post(f"/room/{s.pk}/lobby/ready/", {"ready": "1"}).status_code == 200   # joining late is allowed while it runs
    st = c.get(f"/room/{s.pk}/lobby/").json(); assert st["me_ready"] and not st["me_skipped"]
    assert c.post(f"/room/{s.pk}/lobby/ready/", {"ready": "0"}).status_code == 400   # but nobody un-readies from a running interview
    Session.objects.filter(pk=s.pk).update(status="done"); assert c.post(f"/room/{s.pk}/lobby/ready/", {"ready": "1"}).status_code == 400   # and nobody joins one that has ended

def test_a_solo_interview_has_no_waiting_room(client, setup):
    u, ws = setup; s = _open(client, ws); assert not lobby.is_team(ws) and lobby.gate(s, u) is None
    assert b'id="wr"' not in client.get(f"/room/{s.pk}/").content

def test_teammates_are_asked_to_check_in_from_the_bell(client, setup):
    u, ws = setup; k, m, c = member(ws, "kola@gmail.com"); s = _open(client, ws)
    n = c.get("/notifications/").json(); it = [i for i in n["items"] if i["type"] == "lobby"]
    assert it and it[0]["link"] == f"/room/{s.pk}/" and it[0]["cat"] == "interview" and n["count"] >= 1
    _check(c, s); c.post(f"/room/{s.pk}/lobby/ready/", {"ready": "1"}); assert not [i for i in c.get("/notifications/").json()["items"] if i["type"] == "lobby"]
    assert not [i for i in client.get("/notifications/").json()["items"] if i["type"] == "lobby"]   # the coordinator is not asked

def test_the_room_shows_the_team_to_everyone_and_hides_the_device_check_from_teammates(client, setup):
    u, ws = setup; k, m, c = member(ws, "kola@gmail.com"); s = _open(client, ws)
    mine = client.get(f"/room/{s.pk}/").content.decode(); assert 'id="wr"' in mine and "Continue without them" in mine and 'id="go"' in mine
    theirs = c.get(f"/room/{s.pk}/").content.decode(); assert 'id="wr"' in theirs and "I am ready" in theirs and 'id="dc-gate"' in theirs and "Camera check" in theirs and 'id="dc-gate"' in mine


# ---- answering from several devices ----
from core.services import team  # noqa: E402

def _live(client, ws, ready=()):
    """A team interview that is running: the listed teammates checked in, then the coordinator started."""
    s = _open(client, ws)
    for c in ready: _check(c, s); c.post(f"/room/{s.pk}/lobby/ready/", {"ready": "1"})
    _check(client, s); client.post(f"/room/{s.pk}/lobby/go/"); Session.objects.filter(pk=s.pk).update(assessment={"clock": 1}); return Session.objects.get(pk=s.pk)

def _json(c, url, body): return c.post(url, json.dumps(body), content_type="application/json")

def test_the_floor_goes_to_the_person_the_panel_names(client, setup):
    u, ws = setup; k, m, c = member(ws, "kola@gmail.com"); s = _live(client, ws, [c])
    assert lobby.floor_user(s).id == u.id   # the coordinator starts with the floor
    lobby.assign_floor(s, f"{team.display(k)}, how would you handle that?"); s.refresh_from_db(); assert lobby.floor_user(s).id == k.id
    lobby.assign_floor(s, "And what was the result?"); s.refresh_from_db(); assert lobby.floor_user(s).id == k.id   # nobody named: it stays

def test_somebody_left_out_never_gets_the_floor(client, setup):
    u, ws = setup; k, m, c = member(ws, "kola@gmail.com"); s = _live(client, ws, [])   # kola was not ready
    lobby.assign_floor(s, f"{team.display(k)}, over to you."); s.refresh_from_db(); assert lobby.floor_user(s).id == u.id
    assert _json(client, f"/room/{s.pk}/team/floor/", {"user": k.id}).status_code == 400

def test_only_the_person_with_the_floor_answers_and_the_coordinator_collects_it(client, setup):
    u, ws = setup; k, m, c = member(ws, "kola@gmail.com"); s = _live(client, ws, [c])
    assert _json(c, f"/room/{s.pk}/team/answer/", {"text": "hello"}).status_code == 400   # the coordinator has the floor
    assert _json(client, f"/room/{s.pk}/team/floor/", {"user": k.id}).json()["floor"]["id"] == k.id
    assert _json(c, f"/room/{s.pk}/team/answer/", {"text": "I would test it first."}).status_code == 200
    assert _json(c, f"/room/{s.pk}/team/answer/", {"text": "again"}).status_code == 400   # one answer per question
    assert c.post(f"/room/{s.pk}/team/take/").status_code == 404   # only the coordinator's room collects answers
    got = client.post(f"/room/{s.pk}/team/take/").json(); assert got["text"] == "I would test it first." and got["name"] == team.display(k) and got["id"]
    assert client.post(f"/room/{s.pk}/team/take/").json() == {"none": True}
    assert lobby.claim(Session.objects.get(pk=s.pk), got["id"])["user"] == k.id and lobby.claim(Session.objects.get(pk=s.pk), "made-up") is None
    assert _json(c, f"/room/{s.pk}/team/answer/", {"text": "more"}).status_code == 400   # nothing more until the next question
    lobby.assign_floor(s, "Next question."); assert _json(c, f"/room/{s.pk}/team/answer/", {"text": "more"}).status_code == 200

def test_the_feed_gives_a_teammate_the_panel_the_floor_and_the_clock(client, setup):
    u, ws = setup; k, m, c = member(ws, "kola@gmail.com"); s = _live(client, ws, [c])
    iv = ws.panel.first(); t = Turn.objects.create(session=s, role="interviewer", speaker=iv, text="Tell us about a project you led.")
    d = c.get(f"/room/{s.pk}/team/feed/?after=0").json()
    assert [x["role"] for x in d["turns"]] == ["interviewer"] and d["floor"]["me"] is False and d["floor"]["id"] == u.id and d["ended"] is False and d["elapsed"] is not None
    cand = Turn.objects.create(session=s, role="candidate", text=f"[interrupting the interviewer] {team.display(u)}: We shipped it.")
    d = c.get(f"/room/{s.pk}/team/feed/?after={t.id}").json(); assert d["turns"][0]["text"] == "We shipped it." and d["turns"][0]["name"] == team.display(u)
    Session.objects.filter(pk=s.pk).update(status="done"); assert c.get(f"/room/{s.pk}/team/feed/?after=0").json()["ended"] is True

def test_a_teammate_cannot_drive_the_panel_from_their_own_room(client, setup):
    u, ws = setup; k, m, c = member(ws, "kola@gmail.com"); s = _live(client, ws, [c])
    assert _turn(c, s).status_code == 403


# ---- missed interviews in the bell, and Clear all ----
from core.services import planner  # noqa: E402

def _missed(c): return [i for i in c.get("/notifications/").json()["items"] if i["type"] == "missed"]

def test_a_missed_team_interview_is_in_the_bell_and_can_only_have_another_time_set(client, setup):
    u, _ = setup; ws = pitch(u); k, m, c = member(ws, "kola@gmail.com")
    ws.scheduled_at = timezone.now() + timedelta(hours=1); ws.save(); s = _open(client, ws)   # a room was opened for the agreed time, then nobody came
    ws.scheduled_at = timezone.now() - timedelta(hours=2); ws.save(); Session.objects.filter(pk=s.pk).update(started_at=timezone.now() - timedelta(hours=3))
    mine = _missed(client); theirs = _missed(c)
    assert mine and mine[0]["title"].startswith("Missed interview") and mine[0]["label"] == "Set another time" and "cannot be rescheduled" in mine[0]["message"] and "/team/" in mine[0]["link"] and mine[0]["cat"] == "interview"
    assert theirs and theirs[0]["label"] == "See the team schedule" and "coordinator" in theirs[0]["message"]
    assert client.get("/notifications/").json()["count"] >= 1
    # nobody can get in: not the room, not the waiting room, not a new session, not the bell's waiting-room prompt
    assert client.get(f"/room/{s.pk}/").status_code == 302 and c.get(f"/room/{s.pk}/").status_code == 302
    assert c.post(f"/room/{s.pk}/lobby/ready/", {"ready": "1"}).status_code == 400 and client.post(f"/room/{s.pk}/lobby/go/").status_code == 403
    assert _turn(client, s).status_code == 403 and client.post(f"/w/{ws.pk}/session/", {}).status_code == 302
    assert not [i for i in c.get("/notifications/").json()["items"] if i["type"] == "lobby"]

def test_an_interview_that_was_taken_is_not_missed(client, setup):
    u, _ = setup; ws = pitch(u); member(ws, "kola@gmail.com")
    ws.scheduled_at = timezone.now() - timedelta(hours=2); ws.save(); Session.objects.create(workspace=ws)   # a session started after the agreed time
    assert not _missed(client)

def test_a_solo_interview_date_that_passed_is_in_the_bell_with_a_way_to_set_another_time(client, setup):
    u, ws = setup; ws.date = date.today() - timedelta(days=2); ws.save()
    it = _missed(client); assert it and it[0]["title"].startswith("Interview date passed") and it[0]["label"] == "Set another time" and it[0]["link"].endswith("#interview")
    client.post(f"/w/{ws.pk}/newtime/", {"date": (date.today() + timedelta(days=3)).isoformat()}); assert not _missed(client)

def test_clear_all_hides_notifications_but_not_the_tasks_or_what_needs_an_answer(client, setup):
    u, ws = setup; ws.date = date.today() - timedelta(days=2); ws.save()
    before = client.get("/notifications/").json(); assert before["clearable"] >= 1 and _missed(client)
    after = client.post("/notifications/clear/").json()
    assert not [i for i in after["items"] if i["type"] == "missed"] and after["clearable"] == 0 and len(after["focus"]) == len(before["focus"])
    assert not _missed(client)   # it stays cleared on the next refresh
    assert planner.clearable({"type": "info"}) and not planner.clearable({"type": "invite"}) and not planner.clearable({"type": "slot", "needs": True})

def test_a_cleared_notification_comes_back_when_it_changes(client, setup):
    u, ws = setup; ws.date = date.today() - timedelta(days=2); ws.save(); client.post("/notifications/clear/"); assert not _missed(client)
    ws.date = date.today() - timedelta(days=1); ws.save()   # rescheduled to another day that also went by: a new miss
    assert _missed(client)

def test_clear_all_needs_a_post_and_a_login(client, setup):
    assert client.get("/notifications/clear/").status_code == 405
    from django.test import Client
    assert Client().post("/notifications/clear/").status_code in (302, 401, 403)


# ---- the AI call: who rings, and who is rung ----
from .test_team import _slot, _vote  # noqa: E402

def test_the_alarm_says_who_is_calling_and_who_is_being_called(client, setup):
    u, _ = setup; ws = pitch(u); k, m, ck = member(ws, "kola@gmail.com"); ws.panel.set(Interviewer.objects.filter(owner=None)[:1]) if Interviewer.objects.filter(owner=None).exists() else None
    s = _slot(client, ws); assert _vote(ck, ws, s, "yes").status_code == 200
    al = ck.get("/notifications/").json()["alarms"]; assert len(al) == 1
    assert al[0]["name"] == team.display(k).split(" ")[0] and al[0]["caller"] and "caller_role" in al[0]   # an interviewer from the panel, or "Your ReadyWise coach"
