import json
from datetime import date, timedelta
from django.test import Client
from django.contrib.auth.models import User
from django.utils import timezone
from core.models import *
from core.services import team, kinds, competitors, agents
from .test_planner import setup, mk   # noqa: F401

def pitch(u, **kw): return Workspace.objects.create(user=u, title="Orbit pitch", kind="pitch", company="Orbit", position="Seed round", **kw)
def member(ws, email, name="Ada", part=""):
    u = User.objects.create_user(email.split("@")[0], email, "pw"); m = TeamMember.objects.create(workspace=ws, email=email, invited_by=ws.user, user=u, status="accepted", name=name, part=part, responded_at=timezone.now()); c = Client(); c.force_login(u); return u, m, c

def test_invites_are_checked_and_the_team_is_capped_at_five(client, setup):
    u, _ = setup; ws = pitch(u)
    ok, bad = team.invite(ws, "ada@gmail.com, KOLA@gmail.com\nada@gmail.com\nnot-an-email\np@x.co", u)
    assert [m.email for m in ok] == ["ada@gmail.com", "kola@gmail.com"] and any("that is you" in b for b in bad)
    ok2, bad2 = team.invite(ws, "a@x.com b@x.com c@x.com d@x.com", u)
    assert len(ok2) == 2 and any("at most 5" in b for b in bad2) and team.size(ws) == 5   # coordinator + four
    assert team.invite(ws, "ada@gmail.com", u)[0] == [] 

def test_invitation_shows_in_the_notifications_and_can_be_accepted(client, setup):
    u, _ = setup; ws = pitch(u); team.invite(ws, "kola@gmail.com", u)
    k = User.objects.create_user("kola", "kola@gmail.com", "pw"); c = Client(); c.force_login(k)
    n = c.get("/notifications/").json(); inv = [i for i in n["items"] if i["type"] == "invite"]; assert inv and n["count"] >= 1 and "invited you to present together" in inv[0]["title"]
    wrong = User.objects.create_user("zed", "zed@x.co", "pw"); c2 = Client(); c2.force_login(wrong); assert c2.post(f"/team/invite/{inv[0]['invite']}/accept/").status_code in (403, 404)
    r = c.post(f"/team/invite/{inv[0]['invite']}/accept/"); assert r.status_code == 200 and r.json()["url"] == f"/w/{ws.pk}/team/"
    assert TeamMember.objects.get(workspace=ws).status == "accepted" and not [i for i in c.get("/notifications/").json()["items"] if i["type"] == "invite"]
    assert c.get(f"/w/{ws.pk}/").status_code == 200 and ws in team.workspaces_for(k)   # the teammate now shares the workspace
    me = c.get("/dashboard/").content.decode(); assert "Orbit pitch" in me
    n = client.get("/notifications/").json(); assert any("joined your team" in i["title"] for i in n["items"])   # the coordinator is told

def test_a_decline_keeps_the_person_out(client, setup):
    u, _ = setup; ws = pitch(u); team.invite(ws, "kola@gmail.com", u); k = User.objects.create_user("kola", "kola@gmail.com", "pw"); c = Client(); c.force_login(k)
    m = TeamMember.objects.get(workspace=ws); assert c.post(f"/team/invite/{m.pk}/decline/").status_code == 200
    assert c.get(f"/w/{ws.pk}/").status_code == 404 and team.size(ws) == 1

def test_only_the_coordinator_runs_the_plan_and_deletes(client, setup):
    u, _ = setup; ws = pitch(u); k, m, c = member(ws, "kola@gmail.com")
    assert c.get(f"/w/{ws.pk}/team/").status_code == 200 and c.get(f"/w/{ws.pk}/").status_code == 200
    assert c.post(f"/w/{ws.pk}/plan/").status_code in (400, 404) and c.post(f"/w/{ws.pk}/delete/").status_code in (302, 404) and c.post(f"/w/{ws.pk}/team/invite/", {"emails": "x@y.com"}).status_code == 404
    assert Workspace.objects.filter(pk=ws.pk).exists() and not ws.team.filter(email="x@y.com").exists()   # nothing happened
    outsider = User.objects.create_user("o", "o@x.co", "pw"); c3 = Client(); c3.force_login(outsider); assert c3.get(f"/w/{ws.pk}/").status_code == 404 and c3.get(f"/w/{ws.pk}/team/").status_code == 404

def test_the_plan_is_split_by_what_each_person_presents(client, setup):
    u, _ = setup; ws = pitch(u, details={"team": "x", "coordinator_part": "market size pricing and go-to-market"}); k, m, c = member(ws, "kola@gmail.com", "Kola", "the technical demo and the architecture")
    mk(ws, 0, title="Size the market and pricing"); mk(ws, 0, title="Rehearse the technical demo"); mk(ws, 1, title="Write the architecture answer"); mk(ws, 1, title="Prepare unit economics for pricing")
    mock = mk(ws, 2, title="Panel practice", kind="mock"); team.split_tasks(ws)
    by = {t.title: t.assignee_id for t in ws.tasks.all()}
    assert by["Size the market and pricing"] == u.id and by["Rehearse the technical demo"] == k.id and by["Write the architecture answer"] == k.id and by["Prepare unit economics for pricing"] == u.id
    assert by["Panel practice"] is None   # practice interviews belong to everyone
    mine_ = {t.title for t in team.tasks_for(k)}; assert "Rehearse the technical demo" in mine_ and "Panel practice" in mine_ and "Size the market and pricing" not in mine_
    tid = ws.tasks.get(title="Size the market and pricing").pk; assert c.post(f"/task/{tid}/toggle/").status_code == 403   # a teammate cannot tick someone else's task
    assert client.get("/tasks/").status_code == 200 and "Whole team" in client.get("/tasks/").content.decode()
    ws.team.update(status="declined"); team.split_tasks(ws); assert not ws.tasks.exclude(assignee=None).exists()   # alone again: everything is the coordinator's

def test_a_time_is_confirmed_when_everyone_says_yes(client, setup):
    u, _ = setup; ws = pitch(u); k, m, c = member(ws, "kola@gmail.com"); day = (timezone.localtime() + timedelta(days=3)).date().isoformat()
    r = client.post(f"/w/{ws.pk}/team/slot/", {"date": day, "time": "16:30"}); assert r.status_code == 302
    s = ws.slots.get(); assert not s.chosen and not Workspace.objects.get(pk=ws.pk).scheduled_at
    n = c.get("/notifications/").json(); assert any("set a time" in i["title"] and i["cat"] == "schedule" for i in n["items"])   # the teammate is told
    c.post(f"/w/{ws.pk}/team/vote/{s.pk}/", {"vote": "yes"}); ws.refresh_from_db(); s.refresh_from_db()
    assert s.chosen and ws.scheduled_at and ws.date.isoformat() == day
    page = client.get(f"/w/{ws.pk}/team/").content.decode(); assert "Locked in" in page and s.room_code.startswith("RW-") and s.room_code in page

def test_the_new_interview_flow_asks_about_teammates_for_pitch_and_hackathon_only(client, setup):
    from core.views import interview_config
    cfg = interview_config()["kinds"]
    for k in ("pitch", "hackathon"): assert cfg[k]["docSteps"][-1]["id"] == "teammates" and cfg[k]["docSteps"][-1]["type"] == "textarea"
    assert all(s["id"] != "teammates" for s in cfg["employment"]["docSteps"])
    r = client.post("/w/new/", {"kind": "hackathon", "hackathon__company": "Orbit", "hackathon__position": "ETHGlobal", "hackathon__teammates": "ada@gmail.com\nkola@gmail.com"})
    ws = Workspace.objects.get(kind="hackathon"); assert r.status_code == 302 and ws.team.count() == 2 and ws.user.username == "p"

def test_hackathon_is_a_full_interview_type():
    assert "hackathon" in kinds.ORDER and kinds.profile("hackathon")["label"] == "Hackathon presentation" and "hackathon" in kinds.DOCS and "hackathon" in kinds.TEAM_KINDS and len(kinds.profile("hackathon")["plan"]) == 5

def test_the_interviewers_know_who_is_on_the_team(client, setup):
    u, _ = setup; ws = pitch(u, details={"coordinator_part": "the market"}); assert "TEAM OF" not in agents.ctx(ws)
    member(ws, "kola@gmail.com", "Kola", "the demo"); c = agents.ctx(ws); assert "TEAM OF 2" in c and "Kola" in c and "the demo" in c

def test_competitors_are_verified_one_by_one_and_non_competitors_are_dropped(client, setup, monkeypatch):
    from core.services import ai
    u, _ = setup; ws = pitch(u, details={"problem": "Students cannot find safe night rides", "solution": "A shared ride app for campuses"})
    monkeypatch.setattr(ai, "call", lambda prompt, **kw: (json.dumps({"product": "A ride-sharing app for students", "customer": "university students", "problem": "safe rides at night", "category": "ride sharing", "must_overlap": "rides for students", "substitutes": ["walking"],
                                                                      "items": [{"name": "Uber", "url": "https://uber.com", "what": "ride hailing"}, {"name": "Slack", "url": "https://slack.com", "what": "chat"}, {"name": "Bolt", "url": "https://bolt.eu", "what": "rides"}]}), {}))
    def search(q, **kw):
        if "Slack" in q.split("Check, using the web, whether")[-1][:20]: return (json.dumps({"verdict": "not_competitor", "why": "chat tool"}), [])
        if "Uber" in q.split("Check, using the web, whether")[-1][:20]: return (json.dumps({"verdict": "direct", "why": "same riders", "how_they_differ": "campus only", "their_strength": "huge supply", "evidence_url": "https://uber.com/about"}), [])
        if "Bolt" in q.split("Check, using the web, whether")[-1][:20]: return (json.dumps({"verdict": "direct", "why": "same riders", "how_they_differ": "safety focus", "their_strength": "cheap"}), [{"url": "https://bolt.eu/en"}])
        return ("Uber, Slack and Bolt are named", [])
    monkeypatch.setattr(ai, "search", search)
    out = competitors.run(ws); names = [i["name"] for i in out["items"]]
    assert names == ["Uber", "Bolt"] and out["dropped"] == ["Slack"] and out["items"][0]["source"] == "https://uber.com/about" and out["product"]["customer"] == "university students"
    ws.research = {"competitors": out}; assert "Uber (direct)" in competitors.brief_line(ws)

def test_the_workspace_page_shows_verified_competitors_and_the_team_button(client, setup):
    u, _ = setup; comp = {"product": {"product": "A ride app for students", "customer": "students"}, "dropped": ["Slack"], "items": [{"name": "Uber", "url": "https://uber.com", "what": "ride hailing", "type": "direct", "why": "same riders", "differ": "campus only", "strength": "supply", "source": "https://uber.com/about"}]}
    ws = Workspace.objects.create(user=u, title="Orbit", kind="hackathon", company="Orbit", position="ETHGlobal", researched_at=timezone.now(), research={"summary": "Summary text", "sections": [], "topics": [], "competitors": comp})
    h = client.get(f"/w/{ws.pk}/").content.decode()
    assert "Competitors that really compete" in h and "Uber" in h and "Direct competitor" in h and "Checked and left out" in h and "Slack" in h and f"/w/{ws.pk}/team/" in h
    t = client.get(f"/w/{ws.pk}/team/").content.decode(); assert "Invite teammates" in t and "Set a time" in t and "Your part" in t


# ---------- the schedule: notify, countdown, alarm, AI cancel and re-pick, continue without them ----------
def _slot(client, ws, days=3, hour="16:30"):
    day = (timezone.localtime() + timedelta(days=days)).date().isoformat(); client.post(f"/w/{ws.pk}/team/slot/", {"date": day, "time": hour}); return ws.slots.order_by("-id").first()

def _vote(c, ws, s, v): return c.post(f"/w/{ws.pk}/team/vote/{s.pk}/", {"vote": v}, HTTP_X_REQUESTED_WITH="XMLHttpRequest")

def _when(days, hour): return (timezone.localtime() + timedelta(days=days)).strftime("%Y-%m-%d") + f"T{hour}"

def test_only_the_coordinator_sets_the_time_and_everyone_is_notified(client, setup):
    u, _ = setup; ws = pitch(u); k, m, ck = member(ws, "kola@gmail.com"); a, m2, ca = member(ws, "ada@gmail.com", "Ada")
    day = (timezone.localtime() + timedelta(days=3)).date().isoformat()
    r = ck.post(f"/w/{ws.pk}/team/slot/", {"date": day, "time": "10:00"}, HTTP_X_REQUESTED_WITH="XMLHttpRequest"); assert r.status_code == 400 and not ws.slots.exists()   # a teammate cannot set it
    s = _slot(client, ws)
    for c in (ck, ca):
        items = [i for i in c.get("/notifications/").json()["items"] if i["type"] == "slot"]; assert items and items[0]["cat"] == "schedule" and items[0]["slot"]["mine"] is None and items[0]["needs"]
    assert not [i for i in client.get("/notifications/").json()["items"] if i.get("slot") and i["slot"]["mine"] is None]   # the coordinator's own proposal counts as a yes

def test_the_first_free_answer_starts_the_countdown_and_the_alarm_rings_at_the_time(client, setup):
    u, _ = setup; ws = pitch(u); k, m, ck = member(ws, "kola@gmail.com"); a, m2, ca = member(ws, "ada@gmail.com", "Ada"); s = _slot(client, ws)
    assert not TimeSlot.objects.get(pk=s.pk).countdown_from and not ck.get("/notifications/").json()["alarms"]
    assert _vote(ck, ws, s, "yes").status_code == 200; s.refresh_from_db(); assert s.countdown_from and s.state == "open" and not s.chosen   # one teammate is free: counting down
    al = ck.get("/notifications/").json()["alarms"]; assert len(al) == 1 and 0 < al[0]["ms"] and al[0]["slot"] == s.pk
    s.starts = timezone.now() - timedelta(minutes=1); s.save(); n = ck.get("/notifications/").json(); assert n["alarms"] and n["alarms"][0]["ms"] < 0   # it is time: the browser rings
    s.refresh_from_db(); assert s.state == "proceed" and s.chosen   # nobody out-voted it, so it goes ahead
    assert ck.post(f"/w/{ws.pk}/team/alarm/{s.pk}/").status_code == 200 and not ck.get("/notifications/").json()["alarms"]   # heard once, quiet after
    assert ca.get("/notifications/").json()["alarms"]   # Ada did not say busy, so her alarm still rings

def test_busy_people_get_no_alarm(client, setup):
    u, _ = setup; ws = pitch(u); k, m, ck = member(ws, "kola@gmail.com"); a, m2, ca = member(ws, "ada@gmail.com", "Ada"); s = _slot(client, ws)
    _vote(ck, ws, s, "yes"); _vote(ca, ws, s, "no"); assert not ca.get("/notifications/").json()["alarms"] and client.get("/notifications/").json()["alarms"]

def test_more_busy_than_free_cancels_and_the_ai_picks_the_best_time_from_different_answers(client, setup, monkeypatch):
    from core.services import ai
    monkeypatch.setattr(ai, "call", lambda *a, **kw: (_ for _ in ()).throw(ai.AIError("offline")))   # no AI in tests: the computed best time is used
    u, _ = setup; ws = pitch(u); k, m, ck = member(ws, "kola@gmail.com", "Kola"); a, m2, ca = member(ws, "ada@gmail.com", "Ada"); s = _slot(client, ws)
    assert _vote(ck, ws, s, "no").status_code == 200; s.refresh_from_db(); assert s.state == "open"   # 1 free, 1 busy: not yet more busy than free
    r = _vote(ca, ws, s, "no"); s.refresh_from_db(); assert s.state == "cancelled" and "cancelled" in r.json()["message"] and r.json()["needs_times"]   # 2 busy, 1 free
    for c in (ck, ca):   # the coordinator fixed this time, so the bell says nothing to them about it (the team page does)
        n = c.get("/notifications/").json(); assert any(i["type"] == "slot" and i["slot"]["state"] == "cancelled" for i in n["items"]) and not n["alarms"]
    assert not [i for i in client.get("/notifications/").json()["items"] if i["type"] == "slot"]
    d1, d2 = _when(5, "15:00"), _when(5, "15:30"); ck.post(f"/w/{ws.pk}/team/times/{s.pk}/", {"when": d1}, HTTP_X_REQUESTED_WITH="XMLHttpRequest"); s.refresh_from_db(); assert s.state == "cancelled"   # Ada has not answered yet
    r = ca.post(f"/w/{ws.pk}/team/times/{s.pk}/", {"when": [d2, _when(6, "09:00")]}, HTTP_X_REQUESTED_WITH="XMLHttpRequest"); assert r.status_code == 200 and r.json()["picked"]
    s.refresh_from_db(); new = ws.slots.get(ai=True); assert s.state == "replaced" and new.parent_id == s.pk and new.state == "open" and not new.chosen
    assert timezone.localtime(new.starts).strftime("%H:%M") in ("15:00", "15:30")   # the two answers within 45 minutes of each other win over the odd one out
    assert {u2.id for u2 in people(ws)} and new.votes.get(str(k.id)) == "yes" and new.votes.get(str(a.id)) == "yes" and str(u.id) not in new.votes   # those who offered it are in, the coordinator is asked
    for c in (client, ck, ca): assert any(i["type"] == "slot" and i["slot"]["ai"] and "AI picked" in i["title"] for i in c.get("/notifications/").json()["items"])
    assert not Workspace.objects.get(pk=ws.pk).scheduled_at
    _vote(client, ws, new, "yes"); new.refresh_from_db(); ws.refresh_from_db(); assert new.chosen and ws.scheduled_at == new.starts   # everyone approved

def test_the_coordinator_can_continue_without_the_busy_people(client, setup):
    u, _ = setup; ws = pitch(u); k, m, ck = member(ws, "kola@gmail.com"); a, m2, ca = member(ws, "ada@gmail.com", "Ada"); s = _slot(client, ws)
    _vote(ck, ws, s, "no"); _vote(ca, ws, s, "no"); s.refresh_from_db(); assert s.state == "cancelled"
    assert ck.post(f"/w/{ws.pk}/team/proceed/{s.pk}/", HTTP_X_REQUESTED_WITH="XMLHttpRequest").status_code == 404   # only the coordinator
    assert team.slot_view(s, u)["can_proceed"]   # the coordinator does this from the team page
    r = client.post(f"/w/{ws.pk}/team/proceed/{s.pk}/", HTTP_X_REQUESTED_WITH="XMLHttpRequest"); assert r.status_code == 200
    s.refresh_from_db(); ws.refresh_from_db(); assert s.state == "proceed" and s.chosen and s.countdown_from and ws.scheduled_at == s.starts
    assert client.get("/notifications/").json()["alarms"] and not ck.get("/notifications/").json()["alarms"]   # it rings for the coordinator, not for the people who said busy

def test_no_pick_without_times_and_the_coordinator_can_ask_the_ai_now(client, setup, monkeypatch):
    from core.services import ai
    monkeypatch.setattr(ai, "call", lambda *a, **kw: (json.dumps({"pick": 0, "reason": "Most people can make it."}), []))
    u, _ = setup; ws = pitch(u); k, m, ck = member(ws, "kola@gmail.com"); a, m2, ca = member(ws, "ada@gmail.com", "Ada"); s = _slot(client, ws); _vote(ck, ws, s, "no"); _vote(ca, ws, s, "no")
    assert client.post(f"/w/{ws.pk}/team/pick/{s.pk}/", HTTP_X_REQUESTED_WITH="XMLHttpRequest").status_code == 400 and not ws.slots.filter(ai=True).exists()
    ck.post(f"/w/{ws.pk}/team/times/{s.pk}/", {"when": _when(4, "11:00")}, HTTP_X_REQUESTED_WITH="XMLHttpRequest")
    assert client.post(f"/w/{ws.pk}/team/pick/{s.pk}/", HTTP_X_REQUESTED_WITH="XMLHttpRequest").status_code == 200
    new = ws.slots.get(ai=True); assert "Most people can make it." in new.note and timezone.localtime(new.starts).strftime("%H:%M") == "11:00"

def test_team_page_and_bell_render_the_schedule(client, setup):
    u, _ = setup; ws = pitch(u); k, m, ck = member(ws, "kola@gmail.com"); a, m2, ca = member(ws, "ada@gmail.com", "Ada"); s = _slot(client, ws); _vote(ck, ws, s, "yes")
    h = client.get(f"/w/{ws.pk}/team/").content.decode(); assert "data-cd" in h and "Countdown running" in h and "Test the alarm sound" in h and "Send to the team" in h and 'id="chat"' in h
    h = ck.get(f"/w/{ws.pk}/team/").content.decode(); assert "Send to the team" not in h and 'id="chat"' in h and "Open the room" not in h
    assert client.get(f"/w/{ws.pk}/team/state/").json()["sig"]

def test_notifications_are_grouped_by_category(client, setup):
    u, ws = setup; mk(ws, 0, title="Today task", detail="x" * 200); n = client.get("/notifications/").json()
    assert [c["key"] for c in n["cats"]] == ["invite", "schedule", "tasks", "interview", "team"] and all("cat" in i for i in n["items"]) and {i["cat"] for i in n["items"]} >= {"tasks", "interview"}

def people(ws): return team.people(ws)
