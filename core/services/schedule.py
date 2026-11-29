"""When is an interview 'passed'? Once its agreed time has gone, the practice room is closed for good. A missed interview is never moved: the only way forward is to set another time.

A team has an agreed time (Workspace.scheduled_at). A solo workspace only has the interview date. General preparation has neither, so it never closes.
"""
from datetime import timedelta
from django.utils import timezone

GRACE = timedelta(minutes=15)   # how late a team may still walk in after the agreed time


def status(ws, now=None, today=None):
    """{"passed": bool, "when": a readable time or "", "timed": whether a clock time (not just a day) was agreed}."""
    if ws.general: return {"passed": False, "when": "", "timed": False}
    now = now or timezone.now()
    if ws.scheduled_at:
        local = timezone.localtime(ws.scheduled_at)
        return {"passed": now > ws.scheduled_at + GRACE, "when": f"{local:%A %d %B at %H:%M}", "timed": True}
    if ws.date:
        today = today or timezone.localdate()
        return {"passed": ws.date < today, "when": f"{ws.date:%A %d %B}", "timed": False}
    return {"passed": False, "when": "", "timed": False}


def passed(ws, now=None): return status(ws, now)["passed"]

CLOSED = "This interview was scheduled for {when} and that time has passed, so it cannot be started now. It cannot be rescheduled: set another time to practise."


def missed(ws, now=None, today=None, days=14):
    """A scheduled interview that went by without being taken, for the bell (like a missed call). None when it was taken, is not due yet or is older than two weeks.
    Returns {"key", "when", "timed"}: the key changes when another time is set, so a second miss is a new notification."""
    from ..models import Session
    sc = status(ws, now, today)
    if not sc["passed"]: return None
    now = now or timezone.now(); today = today or timezone.localdate()
    if ws.scheduled_at:
        if ws.scheduled_at < now - timedelta(days=days): return None
        if Session.objects.filter(workspace=ws, started_at__gte=ws.scheduled_at - timedelta(minutes=30)).exists(): return None
        key = ws.scheduled_at.isoformat()
    else:
        if ws.date < today - timedelta(days=days): return None
        if Session.objects.filter(workspace=ws, started_at__date__gte=ws.date).exists(): return None
        key = ws.date.isoformat()
    return {"key": f"missed-{ws.pk}-{key}", "when": sc["when"], "timed": sc["timed"]}
