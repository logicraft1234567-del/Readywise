"""Live progress of an interview evaluation. The evaluation writes the phase it is really in; the ending screen polls it (room_job) and shows an animation for that phase.
Stored inside Session.assessment["eval_progress"], so no migration is needed. Every call is best effort: progress can never make an evaluation fail."""
import time, logging
from django.db import transaction
log = logging.getLogger(__name__)

# In the order the evaluation really runs. "second" only appears when a second or third independent look is made.
ORDER = ["read", "facts", "judge", "verify", "second", "score", "report"]

def mark(sess, key, **info):
    """Record that the evaluation has reached `key` (a session or a session id). `info` holds real numbers for the screen: answers, claims, criteria, areas..."""
    if key not in ORDER: return
    try:
        from core.models import Session
        pk = getattr(sess, "pk", sess)
        with transaction.atomic():
            row = Session.objects.select_for_update().filter(pk=pk).first()
            if not row: return
            a = dict(row.assessment or {}); p = dict(a.get("eval_progress") or {})
            seen = [k for k in (p.get("seen") or []) if k in ORDER]
            if key not in seen: seen.append(key)
            infos = dict(p.get("info") or {}); infos[key] = {k: v for k, v in info.items() if isinstance(v, (int, float, str, bool))}
            a["eval_progress"] = {"key": key, "seen": seen, "done": [k for k in seen if k != key], "info": infos, "t": int(time.time())}
            Session.objects.filter(pk=pk).update(assessment=a)
    except Exception as e:
        log.debug("progress mark failed: %s", e)

def reset(sess):
    """Forget the progress of an earlier run (used when the evaluation is run again)."""
    try:
        from core.models import Session
        pk = getattr(sess, "pk", sess)
        with transaction.atomic():
            row = Session.objects.select_for_update().filter(pk=pk).first()
            if not row: return
            a = dict(row.assessment or {}); a.pop("eval_progress", None); Session.objects.filter(pk=pk).update(assessment=a)
    except Exception as e:
        log.debug("progress reset failed: %s", e)

def read(sess):
    p = (getattr(sess, "assessment", None) or {}).get("eval_progress")
    return p if isinstance(p, dict) else {}
