"""The panel is ready before the candidate presses Join.

While a person is checking their camera or waiting in the lobby (solo or team), the server already does the slow part of starting an interview:
the panel's private briefing (the agenda), the first interviewer's opening line and, for the standard voice, that line's audio. When Join is pressed
the first words are already there, so the interview starts at once. Any problem simply means the normal, slower start runs instead: nothing here can break an interview.
The state lives on the session (`lobby["warm"]`) so any server process can answer for it."""
import time
from django.db import connection
from . import agents, live, lobby, tts
from ..models import Session

STALE = 150   # seconds a "running" mark is believed before another process may take over (a crashed thread must not block the room for good)

def state(s):
    w = dict((s.lobby or {}).get("warm") or {})
    return {"state": w.get("state", "none"), "ready": w.get("state") == "ready", "live": bool(w.get("live"))}

def live_mode(s): return bool(live.enabled() and not lobby.is_team(s.workspace))

def claim(s):
    """True for exactly one caller, who must then run(). False when a run is under way or already finished."""
    def f(lb):
        w = dict(lb.get("warm") or {}); now = time.time()
        if w.get("state") == "ready" or (w.get("state") == "running" and now - w.get("at", 0) < STALE): return False
        lb["warm"] = {"state": "running", "at": now, "live": live_mode(s)}; return True
    return lobby._update(s, f)

def _store(sid, **kw):
    s = Session.objects.get(pk=sid)
    def f(lb): lb["warm"] = dict(lb.get("warm") or {}, **kw)
    lobby._update(s, f)

def run(sid):
    """The slow preparation. Runs in the background (a thread, or a Celery worker) and never raises."""
    try:
        s = Session.objects.get(pk=sid)
        if s.status != "open" or (s.assessment or {}).get("clock") or s.turns.exists(): return _store(sid, state="ready")   # already started: nothing to prepare
        panel = agents.session_panel(s)
        if live_mode(s):
            if not s.agenda: agents.build_agenda(s, panel)   # the live interviewers' instructions are built from it
            return _store(sid, state="ready", at=time.time())
        intro = agents.next_turn(s, 0, _dry=True)   # also builds the agenda; nothing is saved as a turn
        sp = panel[0]; _store(sid, intro=intro, speaker=sp.id)
        try:   # the opening line's voice is made now, so it plays the moment the interview starts
            if (agents.profile_of(s.workspace.user).language or "English") == "English":
                _, n = tts.synth_part(intro, sp.voice_name, 0)
                for i in range(1, min(n, 4)): tts.synth_part(intro, sp.voice_name, i)
        except Exception: pass
        _store(sid, state="ready", at=time.time())
    except Exception:
        try: _store(sid, state="error")
        except Exception: pass
    finally: connection.close()
