"""The panel is ready before Join: the briefing, the opening line and its voice are made in the lobby; the live connections do not start the clock; the panel pick is instant."""
import json
from django.core.cache import cache
from core.models import *
from core.services import agents, ai, live, lobby, logic, panelplan, tts, warmup
from core import jobs
from .test_planner import setup  # noqa: F401
from .test_team import pitch


@__import__("pytest").fixture(autouse=True)
def _standard_voice(monkeypatch): monkeypatch.setattr(live, "enabled", lambda: False)   # the standard voice unless a test turns live on

def _session(u):
    ws = pitch(u); logic.ensure_seed(); ws.panel.set(Interviewer.objects.filter(owner=None)[:2])
    return ws, Session.objects.create(workspace=ws, mode="normal")

class _Fake:
    """Stands in for the AI: counts the calls and always answers with a short opening line."""
    def __init__(self): self.n = 0
    def __call__(self, *a, **k): self.n += 1; return json.dumps({"text": "Hello, I am Sam, the hiring manager."}), None

def _inline(monkeypatch):
    monkeypatch.setattr(jobs, "dispatch", lambda task, *a: warmup.run(*a) or True)   # the background thread, run in the test


def test_a_warm_run_is_claimed_once(client, setup):
    u, _ = setup; ws, s = _session(u)
    assert warmup.claim(s) is True and warmup.claim(s) is False   # a second page load does not start a second preparation
    s.refresh_from_db(); assert warmup.state(s)["state"] == "running" and not warmup.state(s)["ready"]

def test_the_opening_line_is_written_in_the_lobby_and_used_at_join(client, setup, monkeypatch):
    u, _ = setup; ws, s = _session(u); fake = _Fake(); monkeypatch.setattr(ai, "call", fake); monkeypatch.setattr(tts, "synth_part", lambda *a, **k: (b"RIFF", 1))
    warmup.claim(s); warmup.run(s.pk); s.refresh_from_db()
    assert warmup.state(s)["ready"] and s.lobby["warm"]["intro"].startswith("Hello") and s.agenda and not s.turns.exists()   # nothing is said yet: no turn, no clock
    assert not (s.assessment or {}).get("clock")
    before = fake.n; t, end, intro = agents.next_turn(s, 0)   # Join: the first words come from the lobby, with no AI call
    assert fake.n == before and t.text.startswith("Hello") and t.speaker_id == agents.session_panel(s)[0].id and s.turns.count() == 1

def test_the_room_page_and_warm_endpoint_get_the_panel_ready(client, setup, monkeypatch):
    u, _ = setup; ws, s = _session(u); monkeypatch.setattr(ai, "call", _Fake()); monkeypatch.setattr(tts, "synth_part", lambda *a, **k: (b"RIFF", 1)); _inline(monkeypatch)
    assert client.get(f"/room/{s.pk}/").status_code == 200   # opening the room starts the preparation
    r = client.post(f"/room/{s.pk}/warm/"); assert r.status_code == 200 and r.json()["ready"] is True and r.json()["live"] is False
    s.refresh_from_db(); assert s.lobby["warm"]["intro"]

def test_a_failed_warm_up_never_blocks_the_interview(client, setup, monkeypatch):
    u, _ = setup; ws, s = _session(u)
    def boom(*a, **k): raise ai.AIError("down")
    monkeypatch.setattr(ai, "call", boom); warmup.claim(s); warmup.run(s.pk); s.refresh_from_db()
    assert warmup.state(s)["state"] == "error" and not warmup.state(s)["ready"]
    assert client.post(f"/room/{s.pk}/warm/").json()["state"] in ("error", "running", "none")   # the room still opens; the normal start runs

def test_a_started_interview_is_not_prepared_again(client, setup, monkeypatch):
    u, _ = setup; ws, s = _session(u); monkeypatch.setattr(ai, "call", _Fake()); Session.objects.filter(pk=s.pk).update(assessment={"clock": True})
    warmup.claim(s); warmup.run(s.pk); s.refresh_from_db(); assert warmup.state(s)["ready"] and "intro" not in s.lobby["warm"]

def test_a_teammate_device_does_not_start_the_preparation(client, setup, monkeypatch):
    from .test_team import member
    u, _ = setup; ws = pitch(u); k, m, ck = member(ws, "kola@gmail.com"); logic.ensure_seed(); ws.panel.set(Interviewer.objects.filter(owner=None)[:2])
    s = Session.objects.create(workspace=ws, mode="normal"); called = []; monkeypatch.setattr(jobs, "dispatch", lambda *a: called.append(a))
    ck.get(f"/room/{s.pk}/"); ck.post(f"/room/{s.pk}/warm/"); assert not called   # only the coordinator's room prepares the panel
    client.get(f"/room/{s.pk}/"); assert called


def test_a_live_connection_opened_in_the_lobby_does_not_start_the_clock(client, setup, monkeypatch):
    u, _ = setup; ws, s = _session(u); monkeypatch.setattr(live, "enabled", lambda: True); monkeypatch.setattr(live, "mint", lambda sess, only=None: {"voices": [], "token": "t", "lead": {}, "model": "m", "limit_s": 60, "opening": "go"})
    r = client.post(f"/room/{s.pk}/live/token/", json.dumps({"warm": True}), content_type="application/json"); assert r.status_code == 200
    s.refresh_from_db(); assert not (s.assessment or {}).get("clock")   # being connected early costs the candidate no interview time
    client.post(f"/room/{s.pk}/live/token/", json.dumps({}), content_type="application/json"); s.refresh_from_db(); assert s.assessment.get("clock")   # Join starts it

def test_live_mode_prepares_only_the_briefing(client, setup, monkeypatch):
    u, _ = setup; ws, s = _session(u); monkeypatch.setattr(live, "enabled", lambda: True); fake = _Fake(); monkeypatch.setattr(ai, "call", fake)
    warmup.claim(s); warmup.run(s.pk); s.refresh_from_db(); assert warmup.state(s)["live"] and warmup.state(s)["ready"] and s.agenda and "intro" not in s.lobby["warm"]


def test_the_panel_is_picked_at_once_and_refined_later(client, setup, monkeypatch):
    u, _ = setup; ws = pitch(u); logic.ensure_seed(); asked = []
    monkeypatch.setattr(panelplan, "refine_later", lambda pk: asked.append(pk))
    def boom(*a, **k): raise AssertionError("the pick must not wait for the AI")
    monkeypatch.setattr(ai, "call", boom); ws.research = {"summary": "x", "panel": {"count": 2, "status": "inferred", "roles": ["hiring manager"]}}; ws.save()
    r = client.post(f"/w/{ws.pk}/allocate/", {"size": "2"}, HTTP_X_REQUESTED_WITH="XMLHttpRequest"); assert r.status_code == 200 and ws.panel.count() == 2 and asked == [ws.pk]

def test_a_voice_that_was_made_is_not_made_again(monkeypatch):
    cache.clear(); n = []; monkeypatch.setattr(tts, "_one", lambda c, v: n.append(c) or b"RIFFxxxx")
    tts.synth_part("Hello there. Welcome to the interview.", "Puck", 0); tts.synth_part("Hello there. Welcome to the interview.", "Puck", 0); assert len(n) == 1
