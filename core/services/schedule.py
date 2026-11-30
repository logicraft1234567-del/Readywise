"""When is an interview 'passed'? Once its date has gone, the practice room is closed and the only way forward is to reschedule.

A workspace has an interview date. General preparation has none, so it never closes.
"""
from datetime import timedelta
from django.utils import timezone


def status(ws, now=None, today=None):
    """{"passed": bool, "when": a readable day or "", "timed": always False (a day, not a clock time)}."""
    if ws.general: return {"passed": False, "when": "", "timed": False}
    if ws.date:
        today = today or timezone.localdate()
        return {"passed": ws.date < today, "when": f"{ws.date:%A %d %B}", "timed": False}
    return {"passed": False, "when": "", "timed": False}


def passed(ws, now=None): return status(ws, now)["passed"]

CLOSED = "This interview was scheduled for {when} and that day has passed, so it cannot be started now. Reschedule it to practise."


def missed(ws, now=None, today=None, days=14):
    """An interview date that went by without a practice session, for the bell (like a missed call). None when it was taken, is not due yet or is older than two weeks.
    Returns {"key", "when", "timed"}: the key changes when the interview is rescheduled, so a second miss is a new notification."""
    from ..models import Session
    sc = status(ws, now, today)
    if not sc["passed"]: return None
    today = today or timezone.localdate()
    if ws.date < today - timedelta(days=days): return None
    if Session.objects.filter(workspace=ws, started_at__date__gte=ws.date).exists(): return None
    return {"key": f"missed-{ws.pk}-{ws.date.isoformat()}", "when": sc["when"], "timed": False}
