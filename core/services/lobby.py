"""The team waiting room. A team interview does not start until every teammate has said they are ready. The coordinator can still carry on without the ones who are not.

The interview runs on the coordinator's device (the team shares one microphone), so teammates only check in; the coordinator starts it.
Readiness lives on Session.lobby: {"ready": {"<user id>": "<iso time>"}, "go": true, "skipped": ["<user id>", ...]}.
"""
from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from . import team
from ..models import Session

STALE = timedelta(hours=3)   # a waiting room nobody entered for this long no longer shows in the notifications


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
            "all_ready": not waiting, "go": go, "me_ready": any(r["me"] and r["ready"] for r in rows), "me_skipped": any(r["me"] and r["skipped"] for r in rows), "closed": s.status != "open"}


def set_ready(s, user, ready=True):
    """A teammate says they are ready (or changes their mind before the interview starts)."""
    ws = s.workspace
    if user.id == ws.user_id: raise ValueError("You are the coordinator: press Join interview when everyone is ready.")
    if not ws.team.filter(user=user, status="accepted").exists(): raise ValueError("You are not on this team.")
    with transaction.atomic():
        s = Session.objects.select_for_update().get(pk=s.pk)
        if s.status != "open": raise ValueError("This interview has ended.")
        if (s.lobby or {}).get("go") or _running(s): raise ValueError("The interview has already started.")
        lb = dict(s.lobby or {}); r = dict(lb.get("ready") or {})
        if ready: r[str(user.id)] = timezone.now().isoformat()
        else: r.pop(str(user.id), None)
        lb["ready"] = r; s.lobby = lb; s.save(update_fields=["lobby"])
    return s


def go(s, user):
    """The coordinator opens the interview: with everyone ready, or without the ones who are not. Returns the names that were left out."""
    ws = s.workspace
    if user.id != ws.user_id: raise ValueError("Only the coordinator starts a team interview.")
    with transaction.atomic():
        s = Session.objects.select_for_update().get(pk=s.pk)
        if s.status != "open": raise ValueError("This interview has ended.")
        st = state(s, user); lb = dict(s.lobby or {})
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
        if _running(s) or (s.lobby or {}).get("go") or str(user.id) in ((s.lobby or {}).get("ready") or {}): continue
        ws = s.workspace
        out.append({"type": "lobby", "cat": "interview", "key": f"lobby-{s.pk}", "title": f"{team.display(ws.user)} is waiting for you: {ws.title}",
                    "message": "Your team interview starts when everyone is ready. Open the waiting room and say you are ready.", "workspace": ws.title, "task": None,
                    "workspace_id": ws.pk, "link": f"/room/{s.pk}/", "needs": True})
    return out
