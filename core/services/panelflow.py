"""How a live panel of up to five interviewers stays ONE interview.

Pure functions (no Django, no network) so they can be tested on their own. The views feed them plain data and save what they return.

Three jobs:
1. COVERAGE, one by one. The agenda has an item for every dimension of the frozen rubric. `step` walks through the items in order, counting the candidate's real
   answers against the current item; an item is finished when it has had enough answers for the time left, when the candidate declines, or when it has used
   its time. Nothing is skipped: when time runs short the panel switches to a sweep (one short question per remaining item) instead of leaving items untested.
2. MEMORY. `stated_name` finds the name the candidate asked to be called, and `facts_text` turns what is already settled (name, introductions done, areas covered,
   refusals) into a block that goes to every interviewer each time they take the floor, so nobody asks again or restarts the interview.
3. CLEAN RECORD. `is_leak` recognises the model talking about its own instructions ("I am silent and yield the floor", "the user requested that I close the
   interview...") so it never reaches the candidate's transcript or the evaluation.
"""
import re

MIN_WORDS = 8            # a candidate turn shorter than this is small talk or a greeting, not an answer to the current area
SECS_PER_ANSWER = 70     # what one question and answer takes on a live call
RESERVE_S = 120          # kept free at the end for the closing
SWEEP_BELOW_S = 50       # fewer seconds than this per remaining item: sweep (one question each)
OVERRUN = 1.6            # an item may take this many times its share of the time before the panel moves on

_REFUSAL = re.compile(r"\b(i'?m not going to (answer|share|say|discuss|tell)|i (won'?t|will not|refuse to|can'?t|cannot|am not able to) (answer|share|say|discuss|tell)|i'?d rather not|rather not (say|answer|share)|not going to (share|answer)|(that'?s|that is|it'?s|it is) (private|confidential)|no comment|skip (this|that|it)|pass on (this|that))\b", re.I)
_DONT_KNOW = re.compile(r"\b(i (do not|don'?t|dont) (know|have|remember)|no idea|i have no|i haven'?t|i have not|can'?t remember|cannot remember|not sure)\b", re.I)

_LEAK = [re.compile(p, re.I) for p in (
    r"\b(i am|i'?m) (silent|staying silent|remaining silent)\b", r"\byield(ing)? the floor\b", r"\bthe (user|system|candidate) (requested|asked|told|instructed) (that )?(me|i)\b",
    r"\bbased on the system prompt\b", r"\b(i|we) (delivered|called|invoked|used) the [`'\"]?(end_interview|pass_to)", r"\b(end_interview|pass_to)\b", r"\bno further action (is )?(required|needed)\b",
    r"^\W*(my|the) (instructions|system prompt) (say|says|tell|tells|state|states)\b", r"\bit is (my|your) turn\b.*\bsystem\b", r"\bfunction call\b", r"\b(tool|function)[ _]?(call|response)\b",
)]

def is_leak(text):
    """True when an interviewer line is the model narrating its own instructions or tool use rather than speaking to the candidate."""
    t = " ".join(str(text or "").split())
    return bool(t) and any(p.search(t) for p in _LEAK)

# ---------------------------------------------------------------- the candidate's name
_NAME = [re.compile(p, re.I) for p in (
    r"\b(?:address|call|refer to) me (?:as|by)\s+([A-Z][\w'-]{1,24})", r"\bmy name(?: is|'s)\s+([A-Z][\w'-]{1,24})", r"\b(?:you can|please|just|everyone|all of you(?: can)?|want you to)\s+call me\s+([A-Z][\w'-]{1,24})",
    r"\b(?:i am|i'm|this is)\s+([A-Z][\w'-]{1,24})\b(?!\s+(?:from|at|a|an|the|going|here|not|very|really|so|just|quite|currently|working|looking|trying|building|calling|speaking|sorry|ready|happy|glad|excited|nervous))",
)]
_NOT_NAMES = {"Yes", "No", "Okay", "Ok", "Sure", "Well", "Good", "Fine", "Ready", "Sorry", "Here", "Back", "Done", "Hello", "Hi", "Hey", "Thanks", "Thank", "Mr", "Mrs", "Ms", "Dr"}

def stated_name(texts):
    """The name the candidate asked to be called, from what they said (the last time they said it wins). Empty when they never did."""
    found = ""
    for t in texts:
        t = " ".join(str(t or "").split())
        for rx in _NAME:
            m = rx.search(t)
            if not m: continue
            w = m.group(1).strip("'-"); w = w[:1].upper() + w[1:]
            if w and w not in _NOT_NAMES and not w.lower() in ("i", "me"): found = w
            break
    return found

# ---------------------------------------------------------------- answers
def counts_as_answer(text):
    """A real answer to an interview question: long enough to carry content, or a clear refusal."""
    t = " ".join(str(text or "").split())
    return bool(t) and (len(t.split()) >= MIN_WORDS or declined(t))

def declined(text):
    t = " ".join(str(text or "").split())
    return len(t.split()) < 45 and bool(_REFUSAL.search(t) or (len(t.split()) < 14 and _DONT_KNOW.search(t)))

# ---------------------------------------------------------------- the agenda, one item at a time
def answers_needed(items_left, secs_left, n_criteria):
    """How many answers the current item should get so that everything still on the agenda fits in the time left."""
    per_item = max(0, secs_left - RESERVE_S) / max(1, items_left)
    return max(1, min(max(1, n_criteria), 3, int(per_item // SECS_PER_ANSWER)))

def mode_for(items_left, secs_left):
    if items_left <= 0: return "done"
    per_item = max(0, secs_left - RESERVE_S) / items_left
    return "sweep" if per_item < SWEEP_BELOW_S else "normal"

def _first_open(agenda):
    return next((n for n, a in enumerate(agenda) if not a.get("done")), None)

def step(agenda, prog, answers, elapsed, limit_s, criteria_of=None):
    """Moves the agenda forward with the candidate's new answers.
    agenda: list of dicts (owner, area, competency, goal, tries, done). Changed in place.
    prog: {"seen": int, "skip": int, "started": {index: seconds}, "seq": int}. Changed in place and returned.
    answers: the candidate's usable answers so far, oldest first (every answer ever, so `seen` says how many were already counted).
    criteria_of: {dimension key: [criterion names]} (how many things the area has to test)."""
    criteria_of = criteria_of or {}
    prog.setdefault("seen", 0); prog.setdefault("skip", 0); prog.setdefault("started", {}); prog.setdefault("seq", 0)
    new = answers[prog["seen"]:]; prog["seen"] = len(answers); secs_left = max(0, limit_s - elapsed)
    for t in new:
        i = _first_open(agenda)
        if i is None: break
        if not counts_as_answer(t): continue
        if prog["skip"] > 0:   # the interviewer was already answering the previous area when the agenda moved on: this answer still belongs to it
            prog["skip"] -= 1; continue
        a = agenda[i]; left = sum(1 for x in agenda if not x.get("done")); n_crit = len(criteria_of.get(a.get("competency"), [])) or 1
        a["tries"] = int(a.get("tries") or 0) + 1
        if declined(t): a["done"] = True; a["outcome"] = "declined"
        elif a["tries"] >= answers_needed(left, secs_left, n_crit): a["done"] = True; a["outcome"] = "covered"
        if a.get("done"): prog["skip"] = 1; prog["seq"] += 1
    # an item that has used far more than its share of the time is closed, so one stubborn area cannot starve the others
    i = _first_open(agenda)
    if i is not None:
        started = prog["started"].setdefault(str(i), elapsed); left = sum(1 for x in agenda if not x.get("done"))
        share = max(0, secs_left - RESERVE_S) / max(1, left)
        if elapsed - started > max(90, share * OVERRUN) and agenda[i].get("tries"):
            agenda[i]["done"] = True; agenda[i]["outcome"] = "out_of_time"; prog["skip"] = 0; prog["seq"] += 1
    return prog

def focus_text(agenda, i, dims, names, mode, floor_id=None):
    """The single instruction the interviewer who owns the current area receives. Never read out to the candidate."""
    a = agenda[i]; n = len(agenda); d = dims.get(a.get("competency")) or {}
    crit = d.get("criteria") or []; owner = names.get(a.get("owner"), "the owner")
    lines = [f"FOCUS, area {i + 1} of {n}: {a.get('area')}. Goal: {a.get('goal') or 'find real evidence'}."]
    if crit: lines.append("Test each of these, one question at a time, each with its own question: " + "; ".join(crit[:5]) + ".")
    if mode == "sweep": lines.append("TIME IS SHORT: ask ONE sharp question on this area, take the answer, and move on. The agenda is not finished until every area has had a question.")
    lines.append("Stay on this area until the system sends the next FOCUS. Do not jump ahead and do not go back to an area that is finished. React to what the candidate actually said, with something concrete from it.")
    return " ".join(lines)

def facts_text(name, agenda, introduced, declined_areas=()):
    """What is already settled on this call. Goes to an interviewer each time they take the floor."""
    out = ["ALREADY SETTLED ON THIS CALL (do not ask or say these again):"]
    out.append(f"- The candidate asked to be called {name}. Use it naturally. Never ask for their name again." if name else "- The candidate's name has not been given yet; only the lead asks, once.")
    out.append("- The candidate has already presented / introduced themselves. Never ask them to introduce themselves or repeat their pitch from the start." if introduced else "- The candidate has not yet presented. The lead asks for it, once.")
    done = [a.get("area") for a in agenda if a.get("done")]
    if done: out.append("- Areas already finished (do not return to them): " + "; ".join(str(x) for x in done) + ".")
    if declined_areas: out.append("- The candidate declined or could not answer on: " + "; ".join(declined_areas) + ". Treat that as their answer and do not ask again.")
    out.append("- Everyone on the panel stays in the meeting. Nobody has left and nobody says goodbye until the closing.")
    return "\n".join(out)

def coordinate(agenda, prog, answers, elapsed, limit_s, dims, names, floor_id=None):
    """One call per poll from the room. Returns what the browser needs: the current focus (and who owns it), progress, and whether the focus is new since the last poll."""
    step(agenda, prog, answers, elapsed, limit_s, {k: v.get("criteria") for k, v in dims.items()})
    i = _first_open(agenda); left = sum(1 for x in agenda if not x.get("done")); secs_left = max(0, limit_s - elapsed); mode = mode_for(left, secs_left)
    out = {"ok": True, "n": len(agenda), "done": len(agenda) - left, "mode": mode, "seq": prog.get("seq", 0), "focus": "", "owner": None, "all_done": i is None}
    if i is None:
        out["focus"] = "EVERY PLANNED AREA IS NOW COVERED. Use the time left to test the weakest or least convincing answers so far once more, with a harder follow-up. Do not summarise and do not wrap up until the system says time is nearly up."
        return out
    owner = agenda[i].get("owner")
    if mode == "sweep" and floor_id is not None and floor_id in names: owner = floor_id   # in a sweep the interviewer who has the floor asks the rest, so the panel does not shuttle
    agenda[i]["swept_by"] = owner if mode == "sweep" else None
    out["owner"] = owner; out["focus"] = focus_text(agenda, i, dims, names, mode); out["index"] = i + 1
    return out
