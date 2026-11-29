"""Teams: the person who creates the interview is the COORDINATOR; up to four teammates (five people in all) are invited by email, accept from their own notifications, fill in their own part,
share the same workspace and plan (the coordinator's plan is split between everyone), and agree one time for the practice interview."""
import re, secrets
from datetime import datetime, timedelta
from django.conf import settings
from django.contrib.auth.models import User
from django.core.mail import send_mail
from django.db.models import Q
from django.utils import timezone
from ..models import PrepTask, TeamMember, TeamMessage, TimeSlot, Workspace
from . import schedule as sched

MAX_TEAM = 5   # the coordinator plus up to four teammates
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

def workspaces_for(user):
    """Every workspace the person owns or has joined."""
    return Workspace.objects.filter(Q(user=user) | Q(team__user=user, team__status="accepted")).distinct()

def tasks_for(user):
    """The tasks that are the person's: in their workspaces, assigned to them or to the whole team."""
    return PrepTask.objects.filter(Q(workspace__user=user) | Q(workspace__team__user=user, workspace__team__status="accepted")).filter(Q(assignee=None) | Q(assignee=user)).distinct()

def can_access(user, ws): return ws.user_id == user.id or ws.team.filter(user=user, status="accepted").exists()
def is_coordinator(user, ws): return ws.user_id == user.id

def people(ws):
    """The coordinator first, then accepted teammates."""
    return [ws.user] + [m.user for m in ws.team.filter(status="accepted").select_related("user").order_by("responded_at", "id") if m.user]

def display(user, ws=None):
    from .agents import profile_of
    return (profile_of(user).full_name or "").strip() or user.username

def size(ws): return 1 + ws.team.exclude(status="declined").count()

def parse_emails(raw):
    """Emails from a list or a pasted block (commas, spaces or new lines), lower-cased, valid and without repeats."""
    items = raw if isinstance(raw, (list, tuple)) else re.split(r"[,\s;]+", str(raw or ""))
    out = []
    for x in items:
        e = str(x).strip().lower()
        if e and _EMAIL.match(e) and e not in out: out.append(e)
    return out

def invite(ws, raw_emails, by):
    """Invites teammates. Returns (invited, problems). The invitation shows in the teammate's notifications as soon as they sign in (or sign up) with that email."""
    emails = parse_emails(raw_emails); invited, problems = [], []
    for e in emails:
        if e == (by.email or "").lower(): problems.append(f"{e}: that is you"); continue
        old = ws.team.filter(email__iexact=e).first()
        if old and old.status in ("invited", "accepted"): problems.append(f"{e}: already {'on the team' if old.status == 'accepted' else 'invited'}"); continue
        if size(ws) >= MAX_TEAM: problems.append(f"{e}: a team can have at most {MAX_TEAM} people"); continue
        u = User.objects.filter(email__iexact=e).first()
        m = old or TeamMember(workspace=ws, email=e, invited_by=by)
        m.status = "invited"; m.user = u; m.responded_at = None; m.invited_by = by; m.save(); invited.append(m)
        try:
            send_mail(f"{display(by)} invited you to present together on ReadyWise",
                      f"{display(by)} added you to the team for \"{ws.title}\" on ReadyWise. Sign in with this email address and open your notifications to accept.", getattr(settings, "DEFAULT_FROM_EMAIL", None), [e], fail_silently=True)
        except Exception: pass
    return invited, problems

def pending_for(user):
    """Invitations waiting for this person, matched by the email they signed up with."""
    if not user.email: return TeamMember.objects.none()
    return TeamMember.objects.filter(email__iexact=user.email, status="invited").select_related("workspace", "invited_by")

def respond(member, user, accept):
    """Accept or decline. Accepting joins the team, and if a plan already exists it is split again so the new member gets their share."""
    if member.status != "invited": return member
    member.user = user; member.status = "accepted" if accept else "declined"; member.responded_at = timezone.now()
    if not member.name: member.name = display(user)
    member.save()
    if accept and member.workspace.tasks.exists(): split_tasks(member.workspace)
    return member

def _words(t): return {w for w in re.findall(r"[a-z]{4,}", (t or "").lower())}

def split_tasks(ws):
    """Shares the open prep tasks between the team: tasks that match a person's own part go to them, the rest to whoever has the least so far; practice interviews stay with the whole team.
    With only the coordinator, every task goes back to them."""
    from .planner import is_interview
    ppl = people(ws); tasks = list(ws.tasks.filter(done=False).order_by("due", "-priority", "id"))
    if len(ppl) < 2:
        ws.tasks.filter(done=False).update(assignee=None); return {}
    parts = {ws.user_id: _words(ws.details.get("team", "") if isinstance(ws.details, dict) else "")}
    for m in ws.team.filter(status="accepted"): parts[m.user_id] = _words(f"{m.part} {m.name}")
    load = {u.id: 0 for u in ppl}
    for t in tasks:
        if is_interview(t): t.assignee = None; t.save(update_fields=["assignee"]); continue
        ws_ = _words(f"{t.title} {t.detail}")
        score = {u.id: len(parts.get(u.id, set()) & ws_) for u in ppl}; least = min(load.values())
        best = max(ppl, key=lambda u: (score[u.id] if load[u.id] <= least + 2 else -1, -load[u.id]))
        t.assignee = best; t.save(update_fields=["assignee"]); load[best.id] += 1
    return {u.id: load[u.id] for u in ppl}

def context(ws):
    """Who is presenting, for the interviewers' briefing. Empty for a solo candidate."""
    ppl = people(ws)
    if len(ppl) < 2: return ""
    lines = [f"- {display(ws.user)} (coordinator): {(ws.details or {}).get('team', '')[:300] or 'leads the presentation'}"]
    for m in ws.team.filter(status="accepted").select_related("user"): lines.append(f"- {m.name or display(m.user)}: {m.part[:300] or 'presents part of the project'}")
    return f"THE CANDIDATE SIDE IS A TEAM OF {len(ppl)} PRESENTING TOGETHER (they share one microphone and answer in turn). Address questions to a specific person by name when it fits their part, and expect any of them to answer:\n" + "\n".join(lines) + "\n"

# ---------- scheduling ----------
# The coordinator proposes a time and everyone is told. Each person says "free" or "busy". The first teammate who says free starts a countdown to that time and the alarm rings for
# everyone who is not busy when it arrives. If more people are busy than free the time is cancelled; everyone is asked when they ARE free, the AI picks the time that works for most
# people (even when the times they gave are all different) and sends it to the coordinator and the team to approve. The coordinator can always carry on without the busy people.
TOL = timedelta(minutes=45)       # two times this close count as "the same time" when looking for the best one
MAX_OPEN = 6                      # open proposals at once
RING_WINDOW = timedelta(hours=2)  # an alarm that was missed by more than this stays quiet

def _now(): return timezone.now()

def counts(slot):
    """Who is free, busy or has not answered yet (the coordinator who proposed a time counts as free)."""
    ppl = people(slot.workspace); v = slot.votes or {}
    yes = [u for u in ppl if v.get(str(u.id)) == "yes"]; no = [u for u in ppl if v.get(str(u.id)) == "no"]
    return {"yes": yes, "no": no, "wait": [u for u in ppl if str(u.id) not in v], "people": ppl}

def _mail(users, subject, body):
    to = [u.email for u in users if u and u.email]
    if not to: return
    try: send_mail(subject, body, getattr(settings, "DEFAULT_FROM_EMAIL", None), to, fail_silently=True)
    except Exception: pass

def _fmt(dt): return timezone.localtime(dt).strftime("%a %d %b at %H:%M")

def propose_slot(ws, user, starts, ai=False, note="", parent=None, votes=None):
    if starts < _now() - timedelta(minutes=1): raise ValueError("Pick a time in the future.")
    if ws.slots.filter(state="open").count() >= MAX_OPEN: raise ValueError("There are already several proposed times. Vote on one of them first.")
    ws.slots.filter(state="open").exclude(chosen=True).update(state="replaced") if ai else None   # the AI's pick takes over from older open ones
    v = {str(user.id): "yes"} if not ai else {}
    v.update(votes or {})
    s = TimeSlot.objects.create(workspace=ws, starts=starts, proposed_by=user, votes=v, ai=ai, note=note, parent=parent)
    s = sync(s)
    say(ws, (f"The AI picked {_fmt(starts)}. {note}" if ai else f"{display(user)} proposed {_fmt(starts)} for the practice interview. Are you free? Say so in your notifications or on this page, and use this chat if you need to talk about it."))
    others = [u for u in people(ws) if u.id != user.id]
    if ai: _mail(people(ws), f"The AI found a better time: {ws.title}", f"{note}\n\nSuggested: {_fmt(starts)}. Open your ReadyWise notifications to approve it.")
    else: _mail(others, f"{display(user)} set a time for your practice interview", f"{display(user)} proposed {_fmt(starts)} for \"{ws.title}\". Open ReadyWise and say if you are free.")
    return s

def vote_slot(slot, user, yes):
    if slot.state not in ("open", "proceed"): raise ValueError("This time is no longer open for answers.")
    if slot.starts < _now() - timedelta(minutes=1): raise ValueError("This time has already passed. Ask the coordinator to set another time.")
    if slot.chosen and not yes: raise ValueError("This time is locked in, so you can no longer say you are busy. Talk to your team in the group chat.")
    v = dict(slot.votes or {}); v[str(user.id)] = "yes" if yes else "no"; slot.votes = v; slot.save(update_fields=["votes"]); return sync(slot)

def give_times(slot, user, times):
    """Saves the times (aware datetimes) a person says they are free. Past times are ignored. When everyone who was busy has answered, the AI picks."""
    keep = sorted({t for t in times if t > _now() + timedelta(minutes=5)})[:4]
    if not keep: raise ValueError("Pick a time in the future.")
    a = dict(slot.alts or {}); a[str(user.id)] = [t.isoformat() for t in keep]; slot.alts = a; slot.save(update_fields=["alts"])
    if slot.state == "cancelled" and not slot.children.exists(): maybe_pick(slot)
    return slot

def _become_chosen(slot, state):
    ws = slot.workspace; ws.slots.exclude(pk=slot.pk).filter(state="open").update(state="replaced"); ws.slots.exclude(pk=slot.pk).update(chosen=False)
    slot.chosen = True; slot.state = state
    if not slot.countdown_from: slot.countdown_from = _now()
    fresh = not slot.room_code
    if fresh: slot.room_code = new_code()
    slot.save(update_fields=["chosen", "state", "countdown_from", "room_code"])
    local = timezone.localtime(slot.starts); ws.scheduled_at = slot.starts; ws.date = local.date(); ws.save(update_fields=["scheduled_at", "date"])
    if fresh: announce_room(slot)

def new_code():
    """A room ID like RW-K7M-4QX (no letters that look alike). Unique among every time ever confirmed."""
    alphabet = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    while True:
        raw = "".join(secrets.choice(alphabet) for _ in range(6)); code = f"RW-{raw[:3]}-{raw[3:]}"
        if not TimeSlot.objects.filter(room_code=code).exists(): return code

def clean_code(text):
    """What a person typed (any case, with or without the dashes or the RW) as the stored form, or "" when it cannot be a room ID."""
    raw = re.sub(r"[^A-Z0-9]", "", (text or "").upper())
    if raw.startswith("RW") and len(raw) == 8: raw = raw[2:]
    return f"RW-{raw[:3]}-{raw[3:]}" if len(raw) == 6 else ""

def slot_for_code(text, user):
    """The confirmed time a room ID belongs to, when this person is on that team. None otherwise (a stranger learns nothing)."""
    code = clean_code(text)
    if not code: return None
    s = TimeSlot.objects.filter(room_code=code, chosen=True).select_related("workspace").first()
    return s if s and can_access(user, s.workspace) else None

def announce_room(slot):
    """The time is locked in: the room ID goes to every member by email and into the group chat (the bell shows it too)."""
    ws = slot.workspace
    why = "Everyone is free" if slot.state == "open" else "The coordinator is going ahead with the people who are free"
    say(ws, f"{why} on {_fmt(slot.starts)}, so it is locked in. Room ID: {slot.room_code}. Use it on the Join with a code page if you lose the link.")
    _mail(people(ws), f"Room ID for {ws.title}: {slot.room_code}", f"Your team interview is on {_fmt(slot.starts)}.\n\nRoom ID: {slot.room_code}\n\nOpen ReadyWise, choose Join with a code and type it in. You will check your camera and microphone first, then wait in the lobby for the rest of the team.")

# ---------- group chat ----------
CHAT_MAX = 1000

def say(ws, text, user=None, kind="sys"):
    return TeamMessage.objects.create(workspace=ws, user=user, text=text[:CHAT_MAX], kind=kind)

def post_message(ws, user, text):
    text = (text or "").strip()
    if not can_access(user, ws): raise PermissionError
    if not text: raise ValueError("Write a message first.")
    if len(text) > CHAT_MAX: raise ValueError(f"Keep it under {CHAT_MAX} characters.")
    return say(ws, text, user, "msg")

def chat_items(ws, user, after=0, limit=80):
    qs = ws.chat.filter(id__gt=after).select_related("user").order_by("-id")[:limit]
    return [{"id": m.id, "kind": m.kind, "text": m.text, "name": display(m.user) if m.user else "ReadyWise", "me": bool(m.user_id and m.user_id == user.id), "time": timezone.localtime(m.created).strftime("%H:%M"),
             "day": timezone.localtime(m.created).strftime("%a %d %b")} for m in reversed(list(qs))]

def check_slot(slot):
    """Confirmed when every person on the team has said yes."""
    ids = {str(u.id) for u in people(slot.workspace)}
    if ids and all((slot.votes or {}).get(i) == "yes" for i in ids) and not slot.chosen and slot.state == "open": _become_chosen(slot, "open")
    return slot

def sync(slot):
    """Brings a time up to date: starts the countdown, cancels it when more people are busy than free, confirms it, and lets it go ahead when its time arrives with nobody against it.
    Safe to call as often as you like (every page that shows times calls it)."""
    slot.refresh_from_db()
    if slot.state not in ("open", "proceed"): return slot
    c = counts(slot); y, n = len(c["yes"]), len(c["no"])
    if slot.state == "open" and n > y: return cancel(slot)
    if not slot.countdown_from and (len(c["people"]) == 1 or any(u.id != slot.proposed_by_id for u in c["yes"])):
        slot.countdown_from = _now(); slot.save(update_fields=["countdown_from"])
    check_slot(slot)
    if slot.state == "open" and slot.countdown_from and slot.starts <= _now() and y >= 1 and not slot.chosen:   # the time has come and nobody out-voted it: it goes ahead
        _become_chosen(slot, "proceed")
    return slot

def cancel(slot):
    c = counts(slot); y, n = len(c["yes"]), len(c["no"])
    slot.state = "cancelled"; slot.chosen = False
    slot.note = f"{n} of {len(c['people'])} people are busy and {y} are free, so this time was cancelled. Everyone is asked when they are free and the AI will pick the time that works for most."
    slot.save(update_fields=["state", "note", "chosen"])
    say(slot.workspace, f"{_fmt(slot.starts)} was cancelled: {n} busy and {y} free. Tell the team here when you are free, then add your times so the AI can pick the best one.")
    _mail([u for u in c["people"] if slot.ai or u.id != slot.proposed_by_id], f"Cancelled: {slot.workspace.title} on {_fmt(slot.starts)}", slot.note + " Open ReadyWise and tell us when you are free.")
    return slot

def _stamp(x):
    d = datetime.fromisoformat(x) if isinstance(x, str) else x
    return timezone.make_aware(d) if timezone.is_naive(d) else d

def availability(slot):
    """{user id: [times that person said they are free]}. A person who said yes is free at the original time too."""
    out = {}
    for u in people(slot.workspace):
        k = str(u.id); ts = []
        if (slot.votes or {}).get(k) == "yes": ts.append(slot.starts)
        for x in (slot.alts or {}).get(k, []):
            try: ts.append(_stamp(x))
            except Exception: pass
        if ts: out[k] = ts
    return out

def best_time(slot):
    """The time that suits the most people. Different answers do not matter: every time anyone offered is a candidate, the one that fits most people (within 45 minutes) wins, and when
    nobody overlaps the one that asks the others to move the least. Returns {"starts", "who": [user ids], "heard": n, "options": [...]} or None."""
    av = availability(slot); now = _now()
    offered = {_stamp(x) for xs in (slot.alts or {}).values() for x in xs}   # only times somebody actually offered can be picked, never the cancelled one again
    cands = sorted(t for t in offered if t > now + timedelta(minutes=5))
    if not cands: return None
    def fits(c): return [k for k, ts in av.items() if any(abs(t - c) <= TOL for t in ts)]
    def gap(c):
        f = set(fits(c)); return sum(min(abs(t - c) for t in ts).total_seconds() for k, ts in av.items() if k not in f)
    ranked = sorted(cands, key=lambda c: (-len(fits(c)), gap(c), c))
    top = ranked[0]
    return {"starts": top, "who": fits(top), "heard": len(av), "options": ranked[:8], "fits": {c.isoformat(): len(fits(c)) for c in ranked[:8]}}

def _ai_choice(slot, best):
    """Asks the AI to choose among the candidate times and say why in one friendly sentence. The answer is only used if it is one of the candidates and fits at least as many people; otherwise the computed best time stands."""
    from . import ai
    names = {str(u.id): display(u) for u in people(slot.workspace)}; av = availability(slot)
    lines = [f"- {names[k]}: free " + "; ".join(timezone.localtime(t).strftime("%a %d %b %H:%M") for t in ts) for k, ts in av.items()]
    opts = [f"{i}: {timezone.localtime(c).strftime('%a %d %b %H:%M')} (fits {best['fits'][c.isoformat()]} people)" for i, c in enumerate(best["options"])]
    prompt = ("A team could not agree a time for their practice interview. Pick the ONE option that works best for the team (most people free, the others asked to move as little as possible). "
              "Reply with JSON only: {\"pick\": <option number>, \"reason\": \"one short friendly sentence for the team\"}.\nPeople and the times they are free:\n" + "\n".join(lines) + "\nOptions:\n" + "\n".join(opts))
    with ai.budget(12):
        text, _ = ai.call(prompt, json_mode=True, temperature=0.2, purpose="interview", light=True, wait=6, max_tokens=300)
    d = ai.parse_json(text); i = int(d.get("pick"))
    if not 0 <= i < len(best["options"]): raise ValueError("bad pick")
    c = best["options"][i]
    if best["fits"][c.isoformat()] < best["fits"][best["starts"].isoformat()]: raise ValueError("worse than the computed best")
    return c, str(d.get("reason") or "")[:240]

def pick_now(slot):
    """The AI picks the best new time from what people have said and sends it to the coordinator and the team to approve. Returns the new slot or None when nobody has offered a time."""
    if slot.state != "cancelled" or slot.children.exists(): return None
    best = best_time(slot)
    if not best: return None
    start, why = best["starts"], ""
    try: start, why = _ai_choice(slot, best)
    except Exception: pass
    ws = slot.workspace; ppl = people(ws); av = availability(slot); free_ids = [k for k, ts in av.items() if any(abs(t - start) <= TOL for t in ts)]
    free_names = [display(u) for u in ppl if str(u.id) in free_ids]
    note = (why + " " if why else "") + f"{len(free_ids)} of {len(ppl)} people said they are free around then" + (f" ({', '.join(free_names)})." if free_names else ".")
    new = propose_slot(ws, ws.user, start, ai=True, note=note, parent=slot, votes={k: "yes" for k in free_ids})
    slot.state = "replaced"; slot.save(update_fields=["state"])
    return new

def maybe_pick(slot):
    """Picks automatically once every person who said busy has told us when they are free."""
    busy = [str(u.id) for u in counts(slot)["no"]]
    if busy and all((slot.alts or {}).get(k) for k in busy): return pick_now(slot)
    return None

def proceed(slot, user):
    """The coordinator carries on at this time with the people who are free."""
    if user.id != slot.workspace.user_id: raise PermissionError
    if slot.state not in ("open", "cancelled"): raise ValueError("This time can no longer be used.")
    if slot.starts <= _now(): raise ValueError("That time has already passed. Propose a new one.")
    v = dict(slot.votes or {}); v[str(user.id)] = "yes"; slot.votes = v; slot.save(update_fields=["votes"])
    _become_chosen(slot, "proceed"); c = counts(slot)
    return slot

def ack_alarm(slot, user):
    r = list(slot.rung or []); 
    if user.id not in r: r.append(user.id); slot.rung = r; slot.save(update_fields=["rung"])

def alarms_for(user, now=None):
    """Times the alarm should ring for this person: counting down, not busy, not yet heard, and due within the next three days (or missed by less than two hours)."""
    now = now or _now(); out = []
    for s in TimeSlot.objects.filter(workspace__in=workspaces_for(user), state__in=("open", "proceed"), countdown_from__isnull=False, starts__gte=now - RING_WINDOW, starts__lte=now + timedelta(days=3)).select_related("workspace"):
        if user.id in (s.rung or []) or (s.votes or {}).get(str(user.id)) == "no": continue
        iv = s.workspace.panel.first(); first = (display(user) or "").split(" ")[0]
        out.append({"name": first, "caller": iv.name if iv else "Your ReadyWise coach", "caller_role": iv.position if iv else "", "slot": s.pk, "workspace_id": s.workspace_id, "title": s.workspace.title, "starts": timezone.localtime(s.starts).isoformat(), "ms": int((s.starts - now).total_seconds() * 1000), "label": _fmt(s.starts)})
    return out

def _taken(slot):
    """True when a session was opened for this time (the interview happened or is running)."""
    return slot.workspace.sessions.filter(started_at__gte=slot.starts - timedelta(minutes=30)).exists()

def slot_view(slot, user):
    """Everything the team page and the notifications need to draw one proposed time."""
    ws = slot.workspace; c = counts(slot); v = slot.votes or {}; alts = slot.alts or {}; mine = v.get(str(user.id)); coord = user.id == ws.user_id
    def local(x):
        try: return timezone.localtime(_stamp(x)).strftime("%a %d %b, %H:%M")
        except Exception: return ""
    who = [{"name": display(u), "vote": v.get(str(u.id)), "times": [local(x) for x in alts.get(str(u.id), [])]} for u in c["people"]]
    counting = bool(slot.countdown_from) and slot.state in ("open", "proceed") and slot.starts > _now()
    label = {"open": "Waiting for answers", "cancelled": "Cancelled", "proceed": "Going ahead", "replaced": "Replaced"}[slot.state] if slot.state in ("open", "cancelled", "proceed", "replaced") else slot.state
    if slot.state == "open" and slot.chosen: label = "Confirmed: everyone is free"
    elif slot.state == "open" and counting: label = "Countdown running"
    ran = slot.chosen and sched.GRACE + slot.starts < _now()
    missed = bool(ran and not _taken(slot))
    if missed: label = "Missed: set another time"
    elif slot.state == "open" and not slot.chosen and slot.starts < _now(): label = "Time passed"
    needs_times = slot.state in ("cancelled",) and not alts.get(str(user.id)) and slot.starts > _now() - timedelta(days=30) and not slot.children.exists()
    if slot.state == "open" and mine == "no" and not alts.get(str(user.id)): needs_times = True
    return {"id": slot.id, "ws": ws.pk, "ws_title": ws.title, "starts": timezone.localtime(slot.starts).strftime("%a %d %b, %H:%M"), "iso": timezone.localtime(slot.starts).isoformat(), "from": slot.countdown_from.isoformat() if slot.countdown_from else None,
            "state": slot.state, "label": label, "chosen": slot.chosen, "ai": slot.ai, "note": slot.note, "mine": mine, "coord": coord, "counting": counting, "needs_times": needs_times,
            "who": who, "yes": len(c["yes"]), "no": len(c["no"]), "wait": len(c["wait"]), "total": len(c["people"]), "can_proceed": coord and slot.state in ("open", "cancelled") and slot.starts > _now() and len(c["no"]) >= 1,
            "can_pick": coord and slot.state == "cancelled" and not slot.children.exists() and any(alts.values()), "by": display(slot.proposed_by), "answered": mine is not None,
            "code": slot.room_code if slot.chosen else "", "locked": bool(slot.chosen), "missed": missed, "past": slot.starts < _now(), "join": f"/join/{slot.room_code}/" if slot.chosen and slot.room_code and not missed else ""}

def signature(ws):
    """A short fingerprint of the schedule so the page can tell when somebody else changed something."""
    return "|".join(f"{s.pk}:{s.state}:{int(s.chosen)}:{len(s.votes or {})}:{sum(1 for x in (s.votes or {}).values() if x == 'yes')}:{len(s.alts or {})}" for s in ws.slots.order_by("pk"))

def schedule_notes(user):
    """Notifications about the practice-interview time, for the bell (category: Team schedule)."""
    items = []; ws_ids = workspaces_for(user)
    recent = _now() - timedelta(days=4)
    for s in TimeSlot.objects.filter(workspace__in=ws_ids).exclude(state="replaced").select_related("workspace", "proposed_by").order_by("-created")[:12]:
        if s.state in ("open", "proceed"): s = sync(s)
        if s.state == "replaced": continue
        if s.state in ("open", "proceed") and s.starts < _now() - RING_WINDOW: continue
        if s.state == "cancelled" and s.created < recent and not s.children.exists(): continue
        d = slot_view(s, user); ws = s.workspace
        if s.proposed_by_id == user.id and not s.ai: continue   # the coordinator who fixed the time is not notified about it: they already know, and the team page shows every answer
        if d["missed"]: continue   # a missed interview has its own item in the bell
        if s.state == "cancelled": title, msg = f"Cancelled: {ws.title}", f"{s.note} The time was {d['starts']}."
        elif s.ai and s.state == "open": title, msg = f"The AI picked a new time: {d['starts']}", (s.note + " Can you make it?")
        elif s.state == "proceed" or s.chosen: title, msg = f"Interview locked in: {d['starts']}", f"{ws.title}. {d['yes']} of {d['total']} are free. Room ID: {d['code']}." + (" The alarm will ring when it is time." if d["mine"] != "no" else " You said you are busy, so no alarm will ring for you.")
        elif d["coord"]: title, msg = f"Waiting for answers: {d['starts']}", f"{ws.title}. {d['yes']} free, {d['no']} busy, {d['wait']} not answered yet."
        else: title, msg = f"{display(s.proposed_by)} set a time: {d['starts']}", f"{ws.title}. Are you free for the practice interview?"
        needs = (s.state == "open" and not s.chosen and d["mine"] is None) or d["needs_times"] or (d["coord"] and (d["can_proceed"] or d["can_pick"]))
        items.append({"type": "slot", "cat": "schedule", "key": f"slot-{s.pk}-{'locked' if s.chosen else s.state}", "title": title, "message": msg, "workspace": ws.title, "task": None, "workspace_id": ws.pk, "link": d["join"] or f"/w/{ws.pk}/team/", "slot": d, "needs": bool(needs)})
    return items
