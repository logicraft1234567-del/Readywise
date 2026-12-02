"""Environmental awareness: what the candidate's own device measured about the room during an interview.

Strict separation, by design:
  * Everything here is stored in EnvEvent / EnvSummary. The scoring code (agents.evaluate, scoring.py, findings, jobs.finalize_task) never reads them, so room
    conditions cannot change a technical, communication or any other performance score (tests/test_environment.py checks this).
  * The browser sends measurements and event metadata only. This file turns them into text itself: free text from the browser is never stored or shown, which also
    means nobody can put instructions into the interviewer's prompt through this endpoint.
  * Nothing here identifies a person. Other people in the picture are counted, never described.
"""
import math, re
from django.utils import timezone
from ..models import EnvEvent, EnvSummary

# Same list as core/static/js/env-core.js (KINDS). A kind that is not here is refused.
KINDS = {
    "candidate_absent": ("Candidate out of view", "visual", "minor"),
    "camera_obstructed": ("Camera blocked or covered", "visual", "major"),
    "camera_lost": ("Camera disconnected", "visual", "major"),
    "poor_lighting": ("Poor lighting", "visual", "minor"),
    "face_position": ("Face partly out of frame or off-centre", "visual", "minor"),
    "multiple_faces": ("More than one person in view", "visual", "info"),
    "person_entered": ("Another person came into view", "visual", "info"),
    "person_left": ("Another person left the view", "visual", "info"),
    "repeated_interruptions": ("Repeated interruptions by other people", "visual", "minor"),
    "background_movement": ("Movement behind the candidate", "visual", "info"),
    "looking_away": ("Head turned away from the screen", "visual", "minor"),
    "excessive_movement": ("A lot of movement", "visual", "info"),
    "posture_change": ("Significant change of posture or position", "visual", "info"),
    "loud_background_noise": ("Loud background noise", "audio", "minor"),
    "background_voices": ("Background voices", "audio", "minor"),
    "multiple_voices": ("Possibly more than one voice", "audio", "minor"),
    "music": ("Music playing", "audio", "minor"),
    "tv_radio": ("Television or radio", "audio", "minor"),
    "traffic": ("Traffic noise", "audio", "info"),
    "construction": ("Construction or machinery noise", "audio", "minor"),
    "door": ("Door sound", "audio", "info"),
    "typing": ("Keyboard typing", "audio", "info"),
    "steady_noise": ("Constant fan or air-conditioning type noise", "audio", "info"),
    "sudden_noise": ("Sudden loud noise", "audio", "info"),
    "mic_interference": ("Microphone interference", "audio", "major"),
    "mic_lost": ("Microphone disconnected", "audio", "major"),
    "people_and_voices": ("Another person present and voices heard", "combined", "minor"),
    "tab_hidden": ("Interview page was not in view", "browser", "info"),
    "window_blurred": ("Interview window lost focus", "browser", "info"),
    "screen_shared": ("Screen was shared", "browser", "info"),
    "phone_visible": ("A phone was visible", "visual", "info"),
    "other_device_visible": ("Another screen or laptop was visible", "visual", "info"),
    "gesture_raised_hand": ("Raised hand", "visual", "info"),
    "gesture_open_palm": ("Open palm", "visual", "info"),
    "gesture_pointing": ("Pointing", "visual", "info"),
    "gesture_thumbs_up": ("Thumbs up", "visual", "info"),
    "gesture_thumbs_down": ("Thumbs down", "visual", "info"),
    "gesture_closed_fist": ("Closed fist", "visual", "info"),
    "gesture_middle_finger": ("Middle-finger gesture", "visual", "info"),
}
GESTURE_KINDS = tuple(k for k in KINDS if k.startswith("gesture_"))
SEVERITIES = ("info", "minor", "major")
INSTANT = {"person_entered", "person_left", "repeated_interruptions", "posture_change", "door", "sudden_noise"}
META_KEYS = {"count": (0, 20), "max": (0, 20), "n": (0, 50), "peak": (0, 100), "merged": (0, 50), "bright": (0, 1)}
MAX_EVENTS = 600           # per interview: a runaway browser cannot fill the table
MAX_ROWS = 3000
CID = re.compile(r"^[a-z_]{3,24}-\d{1,7}-\d{1,5}$")

LIMITS = [
    "Everything here is an estimate made by software on the candidate's own device, from a small camera picture and the microphone. It can be wrong.",
    "Other people are counted from faces the camera can see. Someone out of view, or facing away, is not counted.",
    "A television, a radio and people talking in another room can sound alike. Several voices are estimated from pitch patterns and are only a hint.",
    "Looking away has many ordinary causes (reading notes, thinking, a second screen). It is shown for context and is never treated as misconduct.",
    "A phone is only seen if it is in the camera's view; the browser cannot see what happens on a phone, or anywhere outside the camera picture.",
    "The browser can say that the interview page was hidden or that the window lost focus, and for how long. It cannot say which other page or program was open.",
    "Hand gestures are recognised from the shape of a hand in the camera picture. A gesture is recorded as an observation; it is never read as a sign of meaning, honesty or attitude.",
    "If the candidate chose to share their screen, ReadyWise only records that sharing was on and for how long. The shared picture is not analysed, recorded or uploaded.",
    "These observations are kept separate from, and never change, any interview score.",
]

RULES = """ROOM CONDITIONS (how to use what the candidate's device reports about the room):
- Private messages starting with ROOM CONDITIONS NOTE may arrive. They are estimates from the candidate's own device, not facts about people. Never mention cameras, microphones, sensors or detection, and never read a note out.
- Another person in the room, a phone, the candidate glancing away, leaving the page for a moment, a gesture, a door or a passing noise are observations, NOT misconduct and not evidence of anything. Never suggest otherwise, never ask who someone is, never accuse, never comment on the candidate's surroundings unless a note tells you to say something. When a note does tell you to ask something, ask it once, neutrally, in your own words, then carry on with the interview.
- If a note says the audio is hard to hear, say once, politely, in your own words: I am having some difficulty hearing you clearly. Could you please move somewhere quieter or reduce the background noise? Then continue.
- If the candidate is out of view, do not say they left and do not guess why. At most once, calmly ask them to check their camera.
- Background voices are not the candidate. Respond only to what the candidate says to you. If you cannot tell who spoke, ask them to repeat.
- If audio is unclear, ask them to repeat. Never guess words and never treat unclear audio as a weak answer.
- Do not interrupt the interview for small things. Stay a serious professional interviewer: no coaching, no hints, no praise, no small talk about the room.
- Room conditions never change how you judge the quality of an answer."""


def _num(x, lo, hi, default=None):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return default
    if math.isnan(v) or math.isinf(v):
        return default
    return min(hi, max(lo, v))


def _int_or_none(x, lo, hi):
    v = _num(x, lo, hi)
    return None if v is None else int(round(v))


def fmt_t(sec):
    sec = int(round(max(0, sec or 0)))
    return f"{sec // 60:02d}:{sec % 60:02d}"


def fmt_dur(sec):
    sec = max(0, sec or 0)
    return f"{int(round(sec))} s" if sec < 90 else f"{int(sec // 60)} min {int(round(sec % 60)):02d} s"


def describe(kind, start, end, meta):
    """The sentence shown to the candidate. Built here from validated facts only."""
    dur = "" if end is None else " for about " + fmt_dur(end - start)
    m = meta or {}
    if kind in GESTURE_KINDS:
        sustained = end is not None and (end - start) >= 2.5
        return f"A {KINDS[kind][0].lower()} was observed on camera{dur} ({'sustained' if sustained else 'brief'}). It is recorded as an observation only and says nothing about the interview."
    t = {
        "tab_hidden": f"The interview page was not in view{dur}. The browser cannot say which other page or program was open.",
        "window_blurred": f"The interview window was not the active window{dur}. The browser cannot say what was in front of it.",
        "screen_shared": f"The candidate chose to share their screen{dur}.",
        "phone_visible": f"An object that looks like a mobile phone was visible to the camera{dur}. A phone out of the camera view cannot be seen.",
        "other_device_visible": f"Another screen or laptop appeared to be visible to the camera{dur}.",
        "candidate_absent": f"The candidate was not visible on camera{dur}.",
        "camera_obstructed": f"The camera picture was almost black and uniform, as if the camera was covered or blocked{dur}.",
        "camera_lost": f"The camera stopped sending video{dur}.",
        "poor_lighting": ("The picture was overexposed" if m.get("bright") else "The picture was too dark for reliable face detection") + dur + ".",
        "face_position": f"The face was partly outside the frame, too far or too close{dur}.",
        "multiple_faces": f"{int(m.get('max') or 2)} faces were visible at the same time{dur}. Presence alone says nothing about the interview.",
        "person_entered": f"A further face appeared in the camera view (now {int(m.get('count') or 2)} visible).",
        "person_left": f"A face left the camera view (now {int(m.get('count') or 1)} visible).",
        "repeated_interruptions": f"Other people came into view {int(m.get('n') or 3)} times within ten minutes.",
        "background_movement": f"There was movement in the background of the picture{dur}.",
        "looking_away": f"The head stayed turned away from the screen{dur}. This has many ordinary causes, such as reading a note or thinking.",
        "excessive_movement": f"The candidate moved around a lot{dur}.",
        "posture_change": "The candidate's position in the frame changed noticeably and stayed changed.",
        "loud_background_noise": f"Background sound was loud compared with the candidate's voice{dur}, which can make speech harder to hear and transcribe.",
        "background_voices": f"Speech that does not appear to be the candidate's was audible{dur} (a conversation, television or radio).",
        "multiple_voices": f"The pitch pattern suggests more than one voice{dur}. This is an estimate, not proof.",
        "music": f"Music was audible in the background{dur}.",
        "tv_radio": f"A television or radio was audible in the background{dur}.",
        "traffic": f"Traffic or vehicle noise was audible{dur}.",
        "construction": f"Construction or machinery type noise was audible{dur}.",
        "door": "A sound like a door opening, closing or being knocked was heard.",
        "typing": f"Keyboard typing sounds were audible{dur}.",
        "steady_noise": f"A constant hum, fan or air-conditioning type noise was present{dur}.",
        "sudden_noise": "A sudden loud noise was heard.",
        "mic_interference": f"The microphone signal was distorted or carried a constant buzz{dur}.",
        "mic_lost": f"The microphone stopped sending audio{dur}.",
        "people_and_voices": f"Another person was visible while other voices were heard{dur}.",
    }
    return t.get(kind) or KINDS[kind][0]


def _clean_event(d, session_len_cap=6 * 3600):
    if not isinstance(d, dict) or d.get("kind") not in KINDS:
        return None
    cid = d.get("cid")
    if not isinstance(cid, str) or not CID.match(cid):
        return None
    kind = d["kind"]
    start = _num(d.get("start"), 0, session_len_cap)
    if start is None:
        return None
    end = _num(d.get("end"), 0, session_len_cap)
    if end is not None:
        end = max(end, start)
    if kind in INSTANT:
        end = start
    sev = d.get("severity") if d.get("severity") in SEVERITIES else KINDS[kind][2]
    meta = {}
    if isinstance(d.get("meta"), dict):
        for k, (lo, hi) in META_KEYS.items():
            v = _num(d["meta"].get(k), lo, hi)
            if v is not None:
                meta[k] = int(v) if float(v).is_integer() else round(v, 2)
    return dict(cid=cid, kind=kind, source=KINDS[kind][1], severity=sev, confidence=round(_num(d.get("confidence"), 0, 1, 0.0), 2), start_s=round(start, 1),
                end_s=None if end is None else round(end, 1), meta=meta, description=describe(kind, start, end, meta))


def _clean_row(r):
    if not isinstance(r, (list, tuple)) or len(r) != 6:
        return None
    t = _num(r[0], 0, 6 * 3600)
    if t is None:
        return None
    return [round(t, 1), _int_or_none(r[1], 0, 100), _int_or_none(r[2], 0, 20), _int_or_none(r[3], 0, 1), _int_or_none(r[4], 0, 255), _int_or_none(r[5], 0, 1)]


def ingest(session, d):
    """Store what the browser sent. The caller has already checked that this session belongs to the signed-in user. Returns a small dict for the browser."""
    if not isinstance(d, dict):
        return {"ok": False, "error": "bad request"}
    summ, _ = EnvSummary.objects.get_or_create(session=session)
    status = d.get("status") if d.get("status") in ("recording", "off", "final") else "recording"
    c = d.get("consent") if isinstance(d.get("consent"), dict) else {}
    consent = dict(summ.consent or {})
    consent.update({"on": True, "vision": bool(c.get("vision")), "separate_mic": bool(c.get("separate_mic")), "live": bool(c.get("live")), "ml": c.get("ml") if c.get("ml") in ("off", "loading", "ready", "unavailable") else "off"})
    if status == "off":
        consent["paused"] = True
    elif status == "recording":
        consent["paused"] = False
    # events
    clean = [e for e in (_clean_event(x) for x in (d.get("events") or [])[:60]) if e]
    saved = 0
    if clean:
        have = {e.cid: e for e in EnvEvent.objects.filter(session=session, cid__in=[e["cid"] for e in clean])}
        total = EnvEvent.objects.filter(session=session).count()
        new, upd, now = [], [], timezone.now()
        for e in clean:
            row = have.get(e["cid"])
            if row:
                for k in ("severity", "confidence", "start_s", "end_s", "description", "meta"):
                    setattr(row, k, e[k])
                row.updated_at = now
                upd.append(row)
            elif total + len(new) < MAX_EVENTS:
                new.append(EnvEvent(session=session, **e))
        if new:
            EnvEvent.objects.bulk_create(new, ignore_conflicts=True)
        if upd:
            EnvEvent.objects.bulk_update(upd, ["severity", "confidence", "start_s", "end_s", "description", "meta", "updated_at"])
        saved = len(new) + len(upd)
    # coarse timeline
    series = dict(summ.series or {})
    rows = list(series.get("rows") or [])
    rows.extend(r for r in (_clean_row(x) for x in (d.get("rows") or [])[:200]) if r)
    while len(rows) > MAX_ROWS:       # a very long session keeps its whole length at half the detail
        rows = rows[::2]
    series["rows"] = rows
    t = _num(d.get("t"), 0, 6 * 3600)
    if t is not None:
        series["t"] = t
    summ.series, summ.consent = series, consent
    if summ.status != "final" or status == "final":
        summ.status = status
    summ.save()
    return {"ok": True, "saved": saved}


# ---------------------------------------------------------------- for the interviewer (standard, non-live interview)
# observations that are "info" on their own but worth one neutral note once they have lasted long enough: kind -> (shortest length in seconds, what the interviewer is told)
NOTABLE = {
    "multiple_faces": (12, "Another person has been visible in the camera view. This is not a violation. At a natural pause you may ask once, neutrally and in your own words, whether the candidate is comfortable continuing in these circumstances. Do not ask who the person is."),
    "phone_visible": (4, "An object that looks like a mobile phone is visible. It is only an observation. At a natural pause you may ask once, neutrally, whether there is something related to the interview they need to look at. Never accuse and never assume."),
    "tab_hidden": (10, "The candidate's interview page was inactive for a while. Do not accuse and do not assume why. If it happened mid-answer, invite them to continue where they left off."),
    "window_blurred": (20, "The candidate's interview window was not the active window for a while. Do not accuse and do not assume why. Invite them to continue if they were mid-answer."),
    "gesture_raised_hand": (0, "The candidate raised a hand. They may want to speak or ask something: pause briefly and invite them to go ahead."),
    "gesture_middle_finger": (0, "The candidate was seen making a gesture that is commonly considered rude. It may be accidental or not meant for the panel. Do not react emotionally and do not accuse. Carry on professionally; if it is repeated or clearly meant for the panel you may say once, calmly, that you would like to keep the conversation professional."),
}


def context_for(session):
    """Text added to the next question's prompt: recent, relevant room conditions plus the rules for using them. Empty when there is nothing worth saying."""
    summ = EnvSummary.objects.filter(session=session).only("series", "status", "consent").first()
    if not summ or summ.status == "off" or (summ.consent or {}).get("paused"):
        return ""
    now = (summ.series or {}).get("t") or 0
    evs = [e for e in EnvEvent.objects.filter(session=session, severity__in=("minor", "major")).order_by("-start_s")[:12]
           if e.end_s is None or e.end_s >= now - 90]
    notable = [e for e in EnvEvent.objects.filter(session=session, kind__in=list(NOTABLE)).order_by("-start_s")[:10]
               if (e.end_s is None or e.end_s >= now - 60) and ((e.end_s if e.end_s is not None else now) - e.start_s) >= NOTABLE[e.kind][0]]
    seen, guide = set(), []
    for e in notable:
        if e.kind not in seen:
            seen.add(e.kind); guide.append("- " + NOTABLE[e.kind][1])
    if not evs and not guide:
        return ""
    lines = []
    for e in evs[:5]:
        lines.append(f"- {KINDS[e.kind][0]} from {fmt_t(e.start_s)} ({'still going on' if e.end_s is None else 'ended ' + fmt_t(e.end_s)}), confidence {int(e.confidence * 100)}%.")
    audio_bad = any(e.kind in ("loud_background_noise", "mic_interference", "background_voices", "music", "tv_radio", "construction") for e in evs)
    extra = " Audio may be unclear, so the transcript of the last answer may contain mistakes: if something does not make sense, ask them to repeat it instead of treating it as a weak answer." if audio_bad else ""
    block = ("\nCurrent room conditions (private):\n" + "\n".join(lines) + extra + "\n") if lines else ""
    block += ("\nOne-time observations you may act on (private, neutral, never an accusation):\n" + "\n".join(guide) + "\n") if guide else ""
    return "\n" + RULES + block


# ---------------------------------------------------------------- the end of the interview
def _dur(e, end_cap):
    return max(0.0, (e.end_s if e.end_s is not None else end_cap) - e.start_s)


def finalize(session):
    """Totals for the report. Safe to call twice. Returns the summary, or None when room awareness was never on for this interview."""
    summ = EnvSummary.objects.filter(session=session).first()
    if not summ:
        return None
    rows = (summ.series or {}).get("rows") or []
    evs = list(EnvEvent.objects.filter(session=session))
    last_t = max([r[0] for r in rows] + [(summ.series or {}).get("t") or 0] + [e.end_s or e.start_s for e in evs] + [0])
    open_ev = [e for e in evs if e.end_s is None]
    for e in open_ev:
        e.end_s = max(e.start_s, last_t)
        e.description = describe(e.kind, e.start_s, e.end_s, e.meta)
    if open_ev:
        EnvEvent.objects.bulk_update(open_ev, ["end_s", "description"])
    vis_s = obs_s = ppl_s = loud_s = noise_s = 0.0
    noise_vals, faces_max = [], 0
    for a, b in zip(rows, rows[1:]):
        dt = min(max(b[0] - a[0], 0), 12)
        if a[3] is not None:
            obs_s += dt
            vis_s += dt if a[3] == 1 else 0
        if a[2] is not None:
            faces_max = max(faces_max, a[2])
            ppl_s += dt if a[2] >= 2 else 0
        if a[1] is not None:
            noise_s += dt
            loud_s += dt if a[1] >= 65 else 0
            noise_vals.append(a[1])
    count = lambda k: sum(1 for e in evs if e.kind == k)
    secs = lambda *ks: round(sum(_dur(e, last_t) for e in evs if e.kind in ks), 1)
    srt = sorted(noise_vals)
    m = {
        "length_s": round(last_t, 1), "observed_s": round(obs_s, 1), "visible_s": round(vis_s, 1), "visible_pct": round(100 * vis_s / obs_s) if obs_s >= 10 else None,
        "camera_interruptions": count("candidate_absent") + count("camera_lost") + count("camera_obstructed"), "absent_s": secs("candidate_absent", "camera_lost", "camera_obstructed"),
        "extra_people_events": count("person_entered"), "max_faces": faces_max, "people_visible_s": round(max(ppl_s, secs("multiple_faces")), 1), "repeated_interruptions": count("repeated_interruptions"),
        "noise_avg": round(sum(noise_vals) / len(noise_vals)) if noise_vals else None, "noise_p90": srt[int(0.9 * (len(srt) - 1))] if srt else None, "noise_peak": srt[-1] if srt else None,
        "loud_s": round(loud_s, 1), "loud_pct": round(100 * loud_s / noise_s) if noise_s >= 10 else None,
        "audio_events": {k: count(k) for k, v in KINDS.items() if v[1] == "audio" and count(k)},
        "background_voice_events": count("background_voices"), "multiple_voice_events": count("multiple_voices") + count("people_and_voices"),
        "away_s": secs("looking_away"), "away_events": count("looking_away"),
        "quality_problems": sum(count(k) for k in ("poor_lighting", "face_position", "camera_obstructed", "camera_lost", "mic_interference", "mic_lost")),
        "significant": [{"kind": e.kind, "start": e.start_s, "end": e.end_s} for e in evs if e.severity == "major"][:20],
    }
    summ.metrics = m
    summ.status = "final"
    summ.save()
    return summ


def _limits(summ):
    c = summ.consent or {}
    out = list(LIMITS)
    if not c.get("vision"):
        out.insert(0, "No camera was available, so nothing about visibility, people or head position was measured.")
    if not c.get("separate_mic"):
        out.append("The interview microphone's built-in noise suppression was active, so steady background sounds such as fans are probably under-reported.")
    if c.get("ml") != "ready":
        out.append("The trained sound-recognition model was not loaded, so sound types come from simpler signal rules and are less certain (television and radio cannot be told from talking).")
    if c.get("paused"):
        out.append("Monitoring was paused during part of the interview.")
    return out


def _series_svg(rows, length, w=600, h=84):
    if length <= 0:
        return ""
    pts = [(r[0], r[1]) for r in rows if r[1] is not None]
    step = max(1, len(pts) // 180)
    return " ".join(f"{t / length * w:.1f},{h - 4 - lvl / 100 * (h - 8):.1f}" for t, lvl in pts[::step])


def report_for(session):
    """Everything the report page needs for its separate environment section, or None."""
    summ = EnvSummary.objects.filter(session=session).first()
    if not summ:
        return None
    if summ.status != "final" or not summ.metrics:
        summ = finalize(session) or summ
    m = summ.metrics or {}
    evs = list(EnvEvent.objects.filter(session=session))
    length = max(m.get("length_s") or 0, 1)
    rows = (summ.series or {}).get("rows") or []
    pct = lambda v: "n/a" if v is None else f"{v}%"
    tiles = [
        {"label": "Time visible on camera", "value": pct(m.get("visible_pct")), "hint": fmt_dur(m.get("visible_s", 0)) + " of " + fmt_dur(m.get("observed_s", 0)) + " observed"},
        {"label": "Camera interruptions", "value": str(m.get("camera_interruptions", 0)), "hint": fmt_dur(m.get("absent_s", 0)) + " out of view or blocked"},
        {"label": "Other people in view", "value": str(m.get("extra_people_events", 0)), "hint": f"most at once: {m.get('max_faces', 0)}; counted from faces only"},
        {"label": "Background noise", "value": "n/a" if m.get("noise_avg") is None else f"{m['noise_avg']}/100", "hint": f"loud for {pct(m.get('loud_pct'))} of the time; peak {m.get('noise_peak', 'n/a')}"},
        {"label": "Other voices", "value": str(m.get("background_voice_events", 0) + m.get("multiple_voice_events", 0)), "hint": "background or possible extra voices (estimates)"},
        {"label": "Head turned away", "value": fmt_dur(m.get("away_s", 0)), "hint": f"{m.get('away_events', 0)} stretches; not a sign of anything on its own"},
        {"label": "Camera or microphone problems", "value": str(m.get("quality_problems", 0)), "hint": "lighting, framing, blocked or disconnected devices"},
    ]
    shown = evs
    events = [{"t": fmt_t(e.start_s), "label": KINDS[e.kind][0], "dur": "" if e.kind in INSTANT or e.end_s is None else fmt_dur(e.end_s - e.start_s), "conf": int(round(e.confidence * 100)),
               "severity": e.severity, "source": e.source, "desc": e.description} for e in sorted(shown, key=lambda x: x.start_s)]
    bands = [{"x": round(e.start_s / length * 600, 1), "w": max(2.0, round(((e.end_s or e.start_s) - e.start_s) / length * 600, 1)), "kind": e.kind}
             for e in evs if e.kind in ("candidate_absent", "camera_obstructed", "camera_lost", "multiple_faces", "loud_background_noise")]
    return {"status": summ.status, "m": m, "tiles": tiles, "events": events, "noise_points": _series_svg(rows, length), "bands": bands, "length": fmt_dur(length), "limits": _limits(summ),
            "paused": bool((summ.consent or {}).get("paused")), "audio_counts": sorted(((KINDS[k][0], n) for k, n in (m.get("audio_events") or {}).items()), key=lambda x: -x[1])}
