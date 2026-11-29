"""The team waiting room. A team interview does not start until every teammate has said they are ready. The coordinator can still carry on without the ones who are not.

The interview runs on the coordinator's device (the team shares one microphone), so teammates only check in; the coordinator starts it.
Readiness lives on Session.lobby: {"ready": {"<user id>": "<iso time>"}, "go": true, "skipped": ["<user id>", ...]}.
"""
import re, uuid
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from . import schedule, team
from ..models import Session

STALE = timedelta(hours=3)   # a waiting room nobody entered for this long no longer shows in the notifications


def _code(s):
    sl = s.workspace.slots.filter(chosen=True).exclude(room_code="").order_by("-id").first(); return sl.room_code if sl else ""


def is_team(ws): return len(team.people(ws)) > 1


def _running(s): return bool((s.assessment or {}).get("clock"))


def state(s, user):
    """Everything the waiting room draws: who is ready, whether this person is the coordinator, and whether the interview may begin."""
    ws = s.workspace; ppl = team.people(ws); ready = (s.lobby or {}).get("ready") or {}; skipped = {str(x) for x in (s.lobby or {}).get("skipped") or []}
    rows = []
    for u in ppl:
        coord = u.id == ws.user_id
        rows.append({"id": u.id, "name": team.display(u), "role": "Coordinator" if coord else "Teammate", "me": u.id == user.id, "ready": coord or str(u.id) in ready, "skipped": str(u.id) in skipped})
    mates = [r for r in rows if r["role"] == "Teammate"]; waiting = [r for r in mates if not r["ready"]]
    go = bool((s.lobby or {}).get("go")) or _running(s)
    return {"team": len(ppl) > 1, "coord": user.id == ws.user_id, "people": rows, "ready": len(mates) - len(waiting), "total": len(mates), "waiting": [r["name"] for r in waiting],
            "all_ready": not waiting, "go": go, "me_ready": any(r["me"] and r["ready"] for r in rows), "me_checked": str(user.id) in ((s.lobby or {}).get("checked") or {}), "code": _code(s), "me_skipped": any(r["me"] and r["skipped"] for r in rows), "closed": s.status != "open"}


def set_ready(s, user, ready=True):
    """A teammate says they are ready (or changes their mind before the interview starts)."""
    ws = s.workspace
    if user.id == ws.user_id: raise ValueError("You are the coordinator: press Join interview when everyone is ready.")
    if not ws.team.filter(user=user, status="accepted").exists(): raise ValueError("You are not on this team.")
    with transaction.atomic():
        s = Session.objects.select_for_update().get(pk=s.pk)
        if s.status != "open": raise ValueError("This interview has ended.")
        live = bool((s.lobby or {}).get("go")) or _running(s)
        if not live and schedule.passed(ws): raise ValueError("This interview time has passed and it cannot be rescheduled. Ask the coordinator to set another time.")
        if live and not ready: raise ValueError("The interview is already running.")
        lb = dict(s.lobby or {}); r = dict(lb.get("ready") or {})
        if ready and str(user.id) not in (lb.get("checked") or {}): raise ValueError("Check your camera and microphone first, then you can go to the lobby.")
        if ready:   # before the start this is checking in; after it, it is joining late (a teammate who was left out can come in at any time while the interview runs)
            r[str(user.id)] = timezone.now().isoformat(); lb["skipped"] = [x for x in (lb.get("skipped") or []) if str(x) != str(user.id)]
        else: r.pop(str(user.id), None)
        lb["ready"] = r; s.lobby = lb; s.save(update_fields=["lobby"])
    return s


def set_checked(s, user, cam=True, mic=True):
    """A member passed the camera and microphone check. Only then do they reach the lobby (the server refuses \"ready\" before this)."""
    if not team.can_access(user, s.workspace): raise ValueError("You are not on this team.")
    def f(lb):
        c = dict(lb.get("checked") or {}); c[str(user.id)] = {"cam": bool(cam), "mic": bool(mic), "at": timezone.now().isoformat()}; lb["checked"] = c
    if s.status != "open": raise ValueError("This interview has ended.")
    if not _running(s) and schedule.passed(s.workspace): raise ValueError("This interview time has passed and it cannot be rescheduled. Ask the coordinator to set another time.")
    _update(s, f); s.refresh_from_db(fields=["lobby"]); return s


def go(s, user):
    """The coordinator opens the interview: with everyone ready, or without the ones who are not. Returns the names that were left out."""
    ws = s.workspace
    if user.id != ws.user_id: raise ValueError("Only the coordinator starts a team interview.")
    with transaction.atomic():
        s = Session.objects.select_for_update().get(pk=s.pk)
        if s.status != "open": raise ValueError("This interview has ended.")
        st = state(s, user); lb = dict(s.lobby or {})
        if not st["me_checked"]: raise ValueError("Check your camera and microphone first.")
        left = [r for r in st["people"] if not r["ready"]]
        lb["go"] = True; lb["skipped"] = [r["id"] for r in left]; s.lobby = lb; s.save(update_fields=["lobby"])
    return [r["name"] for r in left]


def gate(s, user):
    """None when this person may start the interview now, else the reason in plain words. A team interview that is already running is never blocked."""
    if not is_team(s.workspace) or _running(s): return None
    if user.id != s.workspace.user_id: return "Only the coordinator starts a team interview. Say you are ready and wait."
    if not (s.lobby or {}).get("go"): return "Your team is not ready yet. Wait for them, or choose Continue without them."
    return None


def notes(user, now=None):
    """Bell items: a teammate is asked to check in when the coordinator has opened the waiting room."""
    now = now or timezone.now(); out = []
    qs = Session.objects.filter(status="open", started_at__gte=now - STALE, workspace__team__user=user, workspace__team__status="accepted").select_related("workspace").distinct()
    for s in qs:
        if str(user.id) in ((s.lobby or {}).get("ready") or {}): continue
        ws = s.workspace; live = _running(s) or bool((s.lobby or {}).get("go"))
        if not live and schedule.passed(ws): continue   # a missed interview has no waiting room
        out.append({"type": "lobby", "cat": "interview", "key": f"lobby-{s.pk}", "title": (f"Your team interview is running: {ws.title}" if live else f"{team.display(ws.user)} is waiting for you: {ws.title}"),
                    "message": "The interview is in progress and you can still join." if live else "Your team interview starts when everyone is ready. Open the waiting room and say you are ready.", "workspace": ws.title, "task": None,
                    "workspace_id": ws.pk, "link": f"/room/{s.pk}/", "needs": True})
    return out


# ---------- answering from several devices ----------
# The coordinator's room runs the panel. Each teammate's device plays the panel too and records that person's answer. Exactly one person holds the FLOOR at a time: the panel gives it to whoever
# it addresses by name, and the coordinator can hand it to anyone. The floor holder's answer waits in lobby["remote"] until the coordinator's room picks it up and carries on with the panel.

def _update(s, fn):
    with transaction.atomic():
        s = Session.objects.select_for_update().get(pk=s.pk); lb = dict(s.lobby or {}); out = fn(lb); s.lobby = lb; s.save(update_fields=["lobby"])
    return out


def floor_user(s):
    ws = s.workspace; fid = (s.lobby or {}).get("floor")
    return next((u for u in team.people(ws) if u.id == fid), ws.user)


def floor_info(s, user):
    u = floor_user(s); return {"id": u.id, "name": team.display(u), "me": u.id == user.id}


def assign_floor(s, text):
    """A new question was asked. Someone it names gets the floor; otherwise the floor stays where it was. Clears the previous answer's state."""
    if not is_team(s.workspace): return
    best = None; left = {str(x) for x in (s.lobby or {}).get("skipped") or []}   # people left out of the interview are never given the floor
    for u in team.people(s.workspace):
        if str(u.id) in left: continue
        nm = team.display(u).strip()
        for tok in {nm, nm.split()[0] if nm else ""}:
            if len(tok) < 3: continue
            m = re.search(r"\b" + re.escape(tok) + r"\b", text or "", re.I)
            if m and (best is None or m.start() < best[0]): best = (m.start(), u.id)
    def f(lb):
        lb.pop("answered", None); lb.pop("remote", None)
        if best: lb["floor"] = best[1]
    _update(s, f); s.refresh_from_db(fields=["lobby"])


def set_floor(s, user, uid):
    """The coordinator hands the floor to someone on the team."""
    if user.id != s.workspace.user_id: raise ValueError("Only the coordinator hands over the floor.")
    if s.status != "open": raise ValueError("This interview has ended.")
    left = {str(x) for x in (s.lobby or {}).get("skipped") or []}
    if not any(u.id == uid for u in team.people(s.workspace)) or str(uid) in left: raise ValueError("That person is not in this interview.")
    def f(lb): lb["floor"] = uid; lb.pop("remote", None); lb.pop("answered", None)
    _update(s, f); s.refresh_from_db(fields=["lobby"])


def submit_answer(s, user, text, tag=""):
    """A teammate's answer, from their own device. Only the person with the floor can send it, once per question."""
    if s.status != "open": raise ValueError("This interview has ended.")
    if not _running(s): raise ValueError("The interview has not started yet.")
    text = (text or "").strip()
    if not text: raise ValueError("There was nothing to send.")
    def f(lb):
        if (lb.get("floor") or s.workspace.user_id) != user.id: raise ValueError("It is not your turn to answer.")
        if lb.get("remote") or lb.get("answered"): raise ValueError("Your answer was already sent.")
        lb["remote"] = {"id": uuid.uuid4().hex[:12], "user": user.id, "name": team.display(user), "text": text[:3000], "tag": tag if tag == "cut_off" else ""}
    _update(s, f)


def take_answer(s, user):
    """The coordinator's room collects the answer that is waiting, if there is one."""
    if user.id != s.workspace.user_id: raise ValueError("Only the coordinator's room can take answers.")
    def f(lb):
        r = lb.pop("remote", None)
        if r: lb["taken"] = r; lb["answered"] = True
        return r
    return _update(s, f)


def claim(s, rid):
    """The answer the coordinator's room just took, when its id matches (so a made-up id never changes who is credited)."""
    t = (s.lobby or {}).get("taken"); return t if t and rid and t.get("id") == rid else None


def mark(s, turn_id, uid, name):
    """Remembers who gave an answer so every device can show it under the right name."""
    def f(lb):
        by = dict(lb.get("by") or {}); by[str(turn_id)] = {"id": uid, "name": name}
        if len(by) > 300: by = dict(list(by.items())[-300:])
        lb["by"] = by
    _update(s, f); s.refresh_from_db(fields=["lobby"])


_TAG = re.compile(r"^\[[^\]]{3,90}\]\s*")
def clean(text, name=""):
    """An answer as people read it: without the room's internal tags and without the speaker's name in front."""
    t = _TAG.sub("", text or "")
    return t[len(name) + 2:] if name and t.startswith(name + ": ") else t
