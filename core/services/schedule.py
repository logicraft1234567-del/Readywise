"""When is an interview 'passed'? Once its agreed time has gone, the practice room is closed and the only way forward is to reschedule.

A team has an agreed time (Workspace.scheduled_at). A solo workspace only has the interview date. General preparation has neither, so it never closes.
"""
from datetime import date, timedelta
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

CLOSED = "This interview was scheduled for {when} and that time has passed, so it cannot be started now. Reschedule it to practise."
