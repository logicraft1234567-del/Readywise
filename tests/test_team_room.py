"""Team interview flow: coordinator-only controls, the room ID, locked-in times, no rescheduling, join by code, the camera check and the group chat."""
import json
from datetime import timedelta
from django.core import mail
from django.test import Client
from django.contrib.auth.models import User
from django.utils import timezone
from core.models import *
from core.services import team, logic
from .test_planner import setup  # noqa: F401
from .test_team import member, pitch, _slot, _vote


def _lock(client, ws, *mates):
    """The coordinator sets a time and every teammate says yes: the time is locked in."""
    s = _slot(client, ws)
    for c in mates: _vote(c, ws, s, "yes")
    s.refresh_from_db(); return s

def _slots(c): return [i for i in c.get("/notifications/").json()["items"] if i["type"] == "slot"]


# ---- only the coordinator ----
def test_only_the_coordinator_runs_research_panel_plan_and_the_room(client, setup):
    u, _ = setup; ws = pitch(u); k, m, c = member(ws, "kola@gmail.com")
    for path in ("research/", "plan/", "adjust/", "allocate/"): assert c.post(f"/w/{ws.pk}/{path}").status_code == 404, path
    assert c.post(f"/w/{ws.pk}/session/").status_code == 302 and not Session.objects.exists()   # a teammate cannot open the room: sent to join with the ID
    html = c.get(f"/w/{ws.pk}/").content.decode(); assert "Only the coordinator runs the research" in html and "Enter interview room" not in html and "Join the team interview" in html
    assert 'id="rs-btn"' not in html
    mine = client.get(f"/w/{ws.pk}/").content.decode(); assert 'id="rs-btn"' in mine


# ---- setting the time, the answers, the lock ----
def test_the_coordinator_is_not_notified_about_the_time_they_set(client, setup):
    u, _ = setup; ws = pitch(u); k, m, ck = member(ws, "kola@gmail.com"); s = _slot(client, ws)
    assert len(_slots(ck)) == 1 and _slots(ck)[0]["needs"] and not _slots(client)
    mail.outbox.clear(); _vote(ck, ws, s, "yes"); assert not _slots(client)

def test_when_everyone_is_free_the_time_locks_a_room_id_is_made_and_sent_to_all(client, setup):
    u, _ = setup; ws = pitch(u); k, m, ck = member(ws, "kola@gmail.com"); a, m2, ca = member(ws, "ada@gmail.com", "Ada"); s = _slot(client, ws)
    _vote(ck, ws, s, "yes"); s.refresh_from_db(); assert not s.chosen and not s.room_code   # Ada has not answered
    mail.outbox.clear(); _vote(ca, ws, s, "yes"); s.refresh_from_db()
    assert s.chosen and s.room_code.startswith("RW-") and len(s.room_code) == 10
    sent = {addr for m_ in mail.outbox if s.room_code in m_.body for addr in m_.to}; assert sent == {u.email, "kola@gmail.com", "ada@gmail.com"} - {""} or {"kola@gmail.com", "ada@gmail.com"} <= sent
    code = s.room_code; _vote(ck, ws, s, "yes"); s.refresh_from_db(); assert s.room_code == code   # the code never changes once made
    for c in (ck, ca):   # the request marks itself done in their bell: nothing left to answer, and the room ID is there
        it = _slots(c)[0]; assert it["slot"]["locked"] and it["slot"]["code"] == code and not it["needs"] and code in it["message"] and it["link"] == f"/join/{code}/"
    assert not _slots(client)
    assert ws.chat.filter(kind="sys", text__contains=code).exists()   # and it is in the group chat

def test_after_the_time_is_locked_nobody_can_pick_busy(client, setup):
    u, _ = setup; ws = pitch(u); k, m, ck = member(ws, "kola@gmail.com"); s = _lock(client, ws, ck)
    r = _vote(ck, ws, s, "no"); assert r.status_code == 400 and "locked" in r.json()["error"]
    s.refresh_from_db(); assert s.votes[str(k.id)] == "yes" and s.chosen
    page = ck.get(f"/w/{ws.pk}/team/").content.decode(); assert "I am busy" not in page and "Nobody can switch to busy" in page

def test_a_time_in_the_past_cannot_be_voted_on(client, setup):
    u, _ = setup; ws = pitch(u); k, m, ck = member(ws, "kola@gmail.com"); s = _slot(client, ws)
    TimeSlot.objects.filter(pk=s.pk).update(starts=timezone.now() - timedelta(hours=1)); assert _vote(ck, ws, s, "yes").status_code == 400


# ---- join with the room ID ----
def test_any_member_joins_with_the_room_id_and_a_stranger_cannot(client, setup):
    u, _ = setup; ws = pitch(u); k, m, ck = member(ws, "kola@gmail.com"); s = _lock(client, ws, ck); code = s.room_code
    assert team.clean_code(code.replace("-", "").lower()) == code and team.clean_code("rw " + code[3:]) == code and team.clean_code("nope") == ""
    r = ck.get(f"/join/{code}/"); assert r.status_code == 200 and b"Waiting for the coordinator" in r.content   # the coordinator has not opened the room
    assert ck.get(f"/join/{code}/status/").json()["open"] is False
    logic.ensure_seed(); ws.panel.set(Interviewer.objects.filter(owner=None)[:2])
    r = client.get(f"/join/{code}/"); assert r.status_code == 302 and "/room/" in r["Location"]   # the coordinator's code opens the room
    sid = Session.objects.get(workspace=ws).pk; st = ck.get(f"/join/{code}/status/").json(); assert st["open"] and st["url"] == f"/room/{sid}/"
    assert ck.get(f"/join/{code}/")["Location"] == f"/room/{sid}/"
    stranger = User.objects.create_user("zed", "zed@x.co", "pw"); z = Client(); z.force_login(stranger)
    r = z.get(f"/join/{code}/"); assert r.status_code == 302 and r["Location"] == "/join/" and z.get(f"/join/{code}/status/").json().get("gone")
    assert code in ck.get("/join/").content.decode() and ck.post("/join/", {"code": code}).status_code == 302 and ck.post("/join/", {"code": "x"}).status_code == 302

def test_an_older_time_loses_its_room_id(client, setup):
    u, _ = setup; ws = pitch(u); k, m, ck = member(ws, "kola@gmail.com"); s1 = _lock(client, ws, ck); old = s1.room_code
    s2 = _slot(client, ws, days=5); _vote(ck, ws, s2, "yes"); s2.refresh_from_db(); assert s2.chosen and s2.room_code != old
    assert ck.get(f"/join/{old}/")["Location"] == "/join/"   # the replaced time's ID no longer opens anything


# ---- the camera check comes before the lobby ----
def test_the_lobby_needs_the_camera_check_first(client, setup):
    u, _ = setup; ws = pitch(u); k, m, ck = member(ws, "kola@gmail.com"); s = _lock(client, ws, ck)
    logic.ensure_seed(); ws.panel.set(Interviewer.objects.filter(owner=None)[:2]); client.get(f"/join/{s.room_code}/"); sess = Session.objects.get(workspace=ws)
    page = ck.get(f"/room/{sess.pk}/").content.decode(); assert 'id="dc-gate"' in page and s.room_code in page and 'id="wr" aria-labelledby="wr-h" hidden' in page
    assert ck.post(f"/room/{sess.pk}/lobby/ready/", {"ready": "1"}).status_code == 400
    assert ck.post(f"/room/{sess.pk}/lobby/check/", json.dumps({"cam": True, "mic": True}), content_type="application/json").json()["me_checked"] is True
    assert ck.post(f"/room/{sess.pk}/lobby/ready/", {"ready": "1"}).status_code == 200
    again = ck.get(f"/room/{sess.pk}/").content.decode(); assert 'id="dc-gate" aria-labelledby="dc-h" hidden' in again   # after a refresh the lobby is open


# ---- a missed interview: no rescheduling ----
def test_a_missed_interview_cannot_be_rescheduled_or_joined_only_another_time_set(client, setup):
    u, _ = setup; ws = pitch(u); k, m, ck = member(ws, "kola@gmail.com"); s = _lock(client, ws, ck); code = s.room_code
    TimeSlot.objects.filter(pk=s.pk).update(starts=timezone.now() - timedelta(hours=3)); Workspace.objects.filter(pk=ws.pk).update(scheduled_at=timezone.now() - timedelta(hours=3))
    assert client.post(f"/w/{ws.pk}/reschedule/", {"date": "2030-01-01"}).status_code == 404
    r = ck.get(f"/join/{code}/"); assert r.status_code == 302 and f"/w/{ws.pk}/team/" in r["Location"]
    assert Session.objects.count() == 0
    page = client.get(f"/w/{ws.pk}/team/").content.decode(); assert "cannot be rescheduled" in page and "Set another time" in page and "Missed" in page
    s2 = _slot(client, ws, days=2); assert s2.pk != s.pk   # another time can always be set
    _vote(ck, ws, s2, "yes"); s2.refresh_from_db(); assert s2.chosen and s2.room_code != code


# ---- the group chat ----
def test_the_group_chat_is_for_the_team_only(client, setup):
    u, _ = setup; ws = pitch(u); k, m, ck = member(ws, "kola@gmail.com")
    r = ck.post(f"/w/{ws.pk}/team/chat/", {"text": "Can we do 6pm?"}); assert r.status_code == 200
    assert client.post(f"/w/{ws.pk}/team/chat/", {"text": "Works for me."}).status_code == 200
    items = client.get(f"/w/{ws.pk}/team/chat/").json()["items"]; assert [i["text"] for i in items] == ["Can we do 6pm?", "Works for me."] and items[0]["me"] is False and items[1]["me"] is True
    last = items[0]["id"]; assert [i["text"] for i in ck.get(f"/w/{ws.pk}/team/chat/?after={last}").json()["items"]] == ["Works for me."]
    assert ck.post(f"/w/{ws.pk}/team/chat/", {"text": "   "}).status_code == 400 and ck.post(f"/w/{ws.pk}/team/chat/", {"text": "x" * 1001}).status_code == 400
    outsider = User.objects.create_user("o", "o@x.co", "pw"); o = Client(); o.force_login(outsider)
    assert o.get(f"/w/{ws.pk}/team/chat/").status_code == 404 and o.post(f"/w/{ws.pk}/team/chat/", {"text": "hi"}).status_code == 404
    page = ck.get(f"/w/{ws.pk}/team/").content.decode(); assert 'id="chat"' in page and "Can we do 6pm?" in page   # the history is on the page

def test_the_schedule_posts_its_own_notes_in_the_chat(client, setup):
    u, _ = setup; ws = pitch(u); k, m, ck = member(ws, "kola@gmail.com"); s = _slot(client, ws)
    assert ws.chat.filter(kind="sys", text__contains="proposed").exists()
    _vote(ck, ws, s, "yes"); assert ws.chat.filter(kind="sys", text__contains="Room ID").exists()
