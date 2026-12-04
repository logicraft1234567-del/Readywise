"""Assessment stages: one interview made of several real assessments.

Real selection processes are not only questions. An interview here is a sequence of STAGES (a panel conversation, a hands-on technical task,
a business case, a presentation to defend, a rapid-fire round...). Which stages appear depends on the interview type, and the whole
sequence is fitted to the length the candidate chose, so a 20 minute interview and a 90 minute one both end on time.

Rollout is controlled by one setting, ASSESSMENT_TIER:
    1  the first three stages of every interview type (the default today)
    2  three or four more stages per type
    3  the final shape: every stage defined for the type
Nothing else changes between tiers; the plans below already say which tier each stage belongs to.

A stage is one of two kinds, both of which the room already knows how to run:
    "talk"   the panel conversation, steered by a stage directive added to the interviewers' instructions
    "build"  a hands-on task (code, or a written work sample) set by agents.make_challenge, then discussed
The stored plan lives on Session.stages as a list of dicts, with start and end in seconds on the interview clock.
"""
import re

from django.conf import settings

# ---------------------------------------------------------------- the catalogue
# weight: how much of the time a stage gets relative to the others. minutes: the least that makes the stage worth running.
# needs: "tech" means the stage only runs for a technical role. mode: talk or build. build: code or document.
CATALOGUE = {
    "panel": dict(label="Panel interview", mode="talk", weight=1.3, minutes=4,
        blurb="Introductions, your background and why this opportunity.",
        directive="Run the opening conversation: background, motivation, and why this opportunity. Draw the first evidence for the role's main requirements."),
    "behavioural": dict(label="Behavioural deep dive", mode="talk", weight=1.2, minutes=4,
        blurb="Real situations, probed until your own contribution is clear.",
        directive="Ask for real past situations and probe each one until it is clear what THIS candidate personally did, what the result was, and what they would change. Ask who else was involved and what they did."),
    "role_skills": dict(label="Role skills", mode="talk", weight=1.2, minutes=4,
        blurb="Questions taken from what the role actually needs.",
        directive="Test the skills the role actually needs, using the job description and research. Ask applied questions, not definitions. Ask for an example of each skill used for real."),
    "technical_task": dict(label="Technical task", mode="build", build="code", weight=1.5, minutes=7, needs="tech",
        blurb="A small coding task you solve live, then explain.",
        directive="A hands-on coding task is set in this stage. After the candidate submits, review the work concretely and discuss trade-offs, edge cases and how they would improve it."),
    "written_task": dict(label="Written work sample", mode="build", build="document", weight=1.2, minutes=6,
        blurb="A short piece of real work written under time pressure.",
        directive="A short written work sample is set in this stage. After the candidate submits, react to something concrete in it and ask about the choices they made."),
    "system_design": dict(label="System design", mode="talk", weight=1.4, minutes=6, needs="tech",
        blurb="Design something real and defend the trade-offs.",
        directive="Give one realistic system to design for this company or role. Let the candidate clarify requirements, then press on scale, failure, data and trade-offs. Make them defend choices."),
    "case": dict(label="Business case", mode="talk", weight=1.4, minutes=6,
        blurb="A problem, incomplete information and a decision to defend.",
        directive="Present ONE realistic business or practical case for this role or programme with deliberately incomplete information and a limited budget or deadline. Let the candidate ask for data, then require a decision and a defence of it. Reveal one new fact mid-way that tests whether they adapt."),
    "prioritisation": dict(label="Prioritisation exercise", mode="talk", weight=1.1, minutes=4,
        blurb="Too much to do, not enough time: rank it and justify it.",
        directive="Give a list of 5 or 6 competing tasks, requests or problems with limited time and resources. The candidate must rank them and justify the order. Then change one constraint and ask them to re-plan."),
    "presentation": dict(label="Presentation defence", mode="talk", weight=1.3, minutes=5,
        blurb="Present your idea briefly, then answer hard questions.",
        directive="Ask the candidate for a short spoken presentation of their idea, project or recommendation (two to three minutes). Then question the weakest assumptions, the evidence, the risks and the alternatives, as a sceptical audience would."),
    "rapid_fire": dict(label="Rapid-fire round", mode="talk", weight=0.9, minutes=3,
        blurb="Short questions, short answers, no time to over-think.",
        directive="RAPID-FIRE: ask short, direct questions one after another and expect brief answers (a sentence or two). Keep each question under 20 words. Move on quickly; do not dwell or give feedback."),
    "cross_exam": dict(label="Cross-examination", mode="talk", weight=1.2, minutes=4,
        blurb="Your claims are tested one by one.",
        directive="CROSS-EXAMINATION: take the candidate's most important claims so far and test each one: ask for specifics, numbers, evidence and what the other people involved would say. Press politely but firmly on anything vague, and note contradictions with earlier answers."),
    "roleplay": dict(label="Role-play", mode="talk", weight=1.2, minutes=5,
        blurb="A realistic conversation you have to handle in character.",
        directive="ROLE-PLAY: one interviewer plays a realistic counterpart (a difficult stakeholder, a customer, an investor, a colleague or an examiner, whichever fits this opportunity) in a short scene. Stay in character, push back realistically, and see how the candidate handles it."),
    "academic": dict(label="Academic reasoning", mode="talk", weight=1.3, minutes=5,
        blurb="Think through a problem in your field out loud.",
        directive="Pose an unfamiliar problem or question from the candidate's field, one they could not have rehearsed. Care about how they reason, what they assume and how they handle not knowing, more than a final answer."),
    "oral_defence": dict(label="Oral defence", mode="talk", weight=1.3, minutes=5,
        blurb="Defend your statement, proposal or past work.",
        directive="ORAL DEFENCE: pick specific claims from the candidate's statement, proposal, CV or documents and ask them to defend them: why this approach, what evidence, what limits, what they would do differently."),
}

# ---------------------------------------------------------------- the plans, in the order the stages run
# (stage, tier). Tier 1 is what runs today; tiers 2 and 3 add stages as the product grows. A stage is skipped when its "needs" does not hold.
PLANS = {
    "startup":       [("panel", 1), ("behavioural", 1), ("technical_task", 1), ("system_design", 2), ("case", 2), ("rapid_fire", 2), ("cross_exam", 3), ("roleplay", 3), ("written_task", 3)],
    "employment":    [("panel", 1), ("behavioural", 1), ("role_skills", 1), ("technical_task", 2), ("case", 2), ("rapid_fire", 2), ("roleplay", 3), ("presentation", 3), ("cross_exam", 3), ("written_task", 3)],
    "internship":    [("panel", 1), ("behavioural", 1), ("technical_task", 1), ("role_skills", 2), ("written_task", 2), ("rapid_fire", 2), ("case", 3), ("presentation", 3), ("cross_exam", 3)],
    "graduate":      [("panel", 1), ("behavioural", 1), ("case", 1), ("prioritisation", 2), ("technical_task", 2), ("written_task", 2), ("rapid_fire", 2), ("roleplay", 3), ("presentation", 3), ("cross_exam", 3)],
    "admission":     [("panel", 1), ("academic", 1), ("oral_defence", 1), ("rapid_fire", 2), ("written_task", 2), ("roleplay", 2), ("presentation", 3), ("cross_exam", 3)],
    "scholarship":   [("panel", 1), ("behavioural", 1), ("oral_defence", 1), ("academic", 2), ("written_task", 2), ("rapid_fire", 2), ("roleplay", 3), ("presentation", 3), ("cross_exam", 3)],
    "visa":          [("panel", 1), ("rapid_fire", 1), ("cross_exam", 1), ("roleplay", 2), ("behavioural", 2)],
    "fellowship":    [("panel", 1), ("academic", 1), ("oral_defence", 1), ("presentation", 2), ("written_task", 2), ("rapid_fire", 2), ("case", 3), ("roleplay", 3), ("cross_exam", 3)],
    "pitch":         [("presentation", 1), ("cross_exam", 1), ("rapid_fire", 1), ("case", 2), ("roleplay", 2), ("written_task", 2), ("prioritisation", 3), ("behavioural", 3), ("panel", 3)],
    "hackathon":     [("presentation", 1), ("cross_exam", 1), ("rapid_fire", 1), ("technical_task", 2), ("case", 2), ("roleplay", 2), ("prioritisation", 3), ("behavioural", 3)],
    "certification": [("panel", 1), ("role_skills", 1), ("technical_task", 1), ("rapid_fire", 2), ("case", 2), ("written_task", 2), ("system_design", 3), ("cross_exam", 3), ("oral_defence", 3)],
}
DEFAULT_PLAN = [("panel", 1), ("behavioural", 1), ("role_skills", 1), ("case", 2), ("rapid_fire", 2), ("cross_exam", 2), ("roleplay", 3), ("presentation", 3)]

TIER_DEFAULT = 3   # every stage defined for the interview type runs in every interview
CLOSING_RESERVE = 0.0   # the room's own closing window (agents.close_window) sits inside the last stage, so stages cover the whole chosen length


def tier():
    try: return max(1, min(3, int(getattr(settings, "ASSESSMENT_TIER", TIER_DEFAULT))))
    except (TypeError, ValueError): return TIER_DEFAULT


def _is_technical(ws):
    """A technical stage only runs for a technical role: the job title, or research that found this employer sets a coding task."""
    try:
        from . import agents
        if agents._TECH.search(f"{ws.position} {ws.title}"): return True
        a = (ws.research or {}).get("assessment") if isinstance(ws.research, dict) else None
        return bool(isinstance(a, dict) and a.get("build") == "coding")
    except Exception:
        return bool(re.search(r"software|developer|engineer|programmer|data|devops|machine learning", f"{ws.position} {ws.title}", re.I))


def chosen(ws, at_tier=None):
    """The stages that apply to this interview, in running order, before time is divided."""
    at = at_tier or tier(); technical = None; out = []
    for key, t in PLANS.get(ws.kind, DEFAULT_PLAN):
        if t > at: continue
        c = CATALOGUE[key]
        if c.get("needs") == "tech":
            if technical is None: technical = _is_technical(ws)
            if not technical: continue
        out.append(key)
    if not out: out = ["panel"]
    return out


TALK_FLOOR = 2.0   # minutes: the least a conversation stage is given when the interview is short; it still runs


def floor(key):
    """The least time a stage needs. A hands-on task needs its full minimum; a conversation stage can be run in a couple of minutes."""
    c = CATALOGUE[key]; return c["minutes"] if c["mode"] == "build" else min(c["minutes"], TALK_FLOOR)


def min_minutes(ws, at_tier=None):
    """The shortest interview in which EVERY stage of this interview can run."""
    return sum(floor(k) for k in chosen(ws, at_tier))


def full_length(ws, at_tier=None):
    """min_minutes rounded up to a whole 5 minutes: the length an interview must have so that nothing is left untested."""
    m = min_minutes(ws, at_tier); return int(-(-m // 5) * 5)


def ensure_full_length(ws):
    """Raises the interview's length when it is too short for every stage. Returns (old, new) when it changed, otherwise None. Nothing is ever dropped to make a short interview fit."""
    old = int(ws.duration or 30); need = full_length(ws)
    if old >= need: return None
    ws.duration = need; ws.save(update_fields=["duration"]); return (old, need)


def plan_for(ws, at_tier=None):
    """Divides the chosen length between the stages. Every conversation stage is always kept (squeezed towards its floor if the interview is short; ensure_full_length
    normally lengthens the interview first). Only a hands-on task that cannot get its full minimum is dropped, last one first."""
    total = max(5, int(ws.duration or 30)); keys = chosen(ws, at_tier)
    while len(keys) > 1 and sum(floor(k) for k in keys) > total:
        drop = next((k for k in reversed(keys) if CATALOGUE[k]["mode"] == "build"), None)
        if drop is None: break
        keys.remove(drop)
    wsum = sum(CATALOGUE[k]["weight"] for k in keys); mins = {}
    for k in keys: mins[k] = max(floor(k), total * CATALOGUE[k]["weight"] / wsum)
    scale = total / sum(mins.values())
    out = []; clock = 0.0
    for i, k in enumerate(keys):
        c = CATALOGUE[k]; m = mins[k] * scale; start = clock; clock += m * 60
        end = total * 60 if i == len(keys) - 1 else int(round(clock))
        out.append({"key": k, "label": c["label"], "mode": c["mode"], "build": c.get("build"), "blurb": c["blurb"], "minutes": round((end - int(round(start))) / 60, 1),
                    "start": int(round(start)), "end": int(end)})
    return out


def ensure(sess):
    """The plan for this session, made once and kept: later changes to the setting never reshuffle an interview that has begun."""
    if sess.stages: return sess.stages
    sess.stages = plan_for(sess.workspace); sess.save(update_fields=["stages"]); return sess.stages


def index_at(stages, elapsed):
    for i, s in enumerate(stages or []):
        if elapsed < s["end"]: return i
    return max(0, len(stages or []) - 1)


def current(sess, elapsed):
    stages = ensure(sess)
    if not stages: return None, -1
    i = index_at(stages, elapsed); return stages[i], i


def stage_of_offset(stages, offset):
    """Which stage a recorded turn belongs to, from its time on the interview clock."""
    return stages[index_at(stages, offset)] if stages else None


def directive(stage, first_turn, launched):
    """The stage's instructions for the interviewers, added to the prompt every turn of the stage."""
    c = CATALOGUE.get(stage["key"], {}); mins = stage.get("minutes")
    s = f"CURRENT ASSESSMENT STAGE: {stage['label']} (about {mins} minutes). {c.get('directive', '')} "
    if stage["mode"] == "build" and launched: s += "The hands-on task has already been set in this stage; stay on the candidate's work and the thinking behind it. "
    if first_turn: s += "This is the FIRST turn of this stage: say in one short natural sentence that you are moving on to it (for example 'Let's move on to a different kind of exercise'), then begin it. Do not read out the stage name like a menu. "
    s += "Stay inside this stage until the interview moves on; the panel's shared plan still decides who asks and what evidence is still missing."
    return s


def public(stages):
    """What the candidate may see before and during the interview: names, lengths and a plain description. Never the interviewers' directives."""
    return [{"key": s["key"], "label": s["label"], "blurb": s["blurb"], "minutes": s["minutes"], "start": s["start"], "end": s["end"], "mode": s["mode"]} for s in (stages or [])]


def _build_tag():
    from . import agents
    return agents.BUILD_TAG


def report(sess):
    """Per stage: what ran, how long it ran for and how much was said in it. Shown on the report, in plain language."""
    stages = sess.stages or []; turns = list(sess.turns.order_by("id")); out = []
    for i, s in enumerate(stages):
        inside = [t for t in turns if index_at(stages, t.offset) == i]
        said = [t for t in inside if t.role == "candidate"]
        ran = bool(inside) or (sess.assessment or {}).get("stage_i", -1) >= i
        out.append({"label": s["label"], "blurb": s["blurb"], "minutes": s["minutes"], "ran": ran, "answers": len(said),
                    "built": s["mode"] == "build" and any(str(t.text).startswith(_build_tag()) for t in said)})
    return out
