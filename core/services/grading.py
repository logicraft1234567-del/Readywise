"""The evidence-based criterion evaluator.

The model assesses each CRITERION of the frozen rubric and must support every score with an exact quotation from a candidate turn (or a submitted work sample).
This module checks every quotation against the real transcript, throws out anything it cannot find, refuses to double count one quotation, runs an independent
second (and, if needed, third) assessment, compares them criterion by criterion and hands clean results to scoring.compute. It never calculates the final score.
"""
import hashlib, json, logging, random, re

from django.conf import settings

from . import ai, rubric as R

log = logging.getLogger("readywise.grading")
CONFS = ("low", "medium", "high")
EVIDENCE_TYPES = ("statement", "example", "numeric_claim", "explanation", "work_sample", "demonstration", "document")
IMPORTANT_KINDS = ("visa", "scholarship", "admission", "fellowship", "certification")
MAX_QUOTE_WORDS = 45
MAX_USES_PER_QUOTE = 2


def _norm(t): return " ".join(re.sub(r"[^\w\s']", " ", str(t or "").lower()).split())


def _s(x, n): return " ".join(str(x or "").split())[:n]


def _cfg(name, default): return getattr(settings, name, default)


# ---------------------------------------------------------------- prompt pieces
def criteria_block(rubric, order=None):
    """The rubric as the evaluator sees it: one compact line per criterion, with the 75 and 40 anchors, grouped by dimension."""
    lines = [f"EXPECTED LEVEL: {rubric['expected_level_text']}. Judge every criterion against THIS level, not a different one."]
    dims = list(rubric["dimensions"])
    if order: dims = sorted(dims, key=lambda d: order.index(d["key"]) if d["key"] in order else 99)
    for d in dims:
        lines.append(f"DIMENSION {d['key']} ({d['label']}, weight {d['weight']}%):")
        cs = list(d["criteria"])
        if order: cs = sorted(cs, key=lambda c: order.index(c["id"]) if c["id"] in order else 99)
        for c in cs:
            lines.append(f"  - {c['id']}: {c['name']}{' [CRITICAL]' if c['critical'] else ''}; weight {c['weight']}%. Strong (75+): {c['anchors']['75'].split(': ', 1)[-1][:150]} Developing (40-59): {c['anchors']['40'].split(': ', 1)[-1][:120]}")
    return "\n".join(lines)


SCALE = ("SCALE for every score: 90-100 Exceptional (rare: precise, independent, correct under probing, above the expected level); 75-89 Strong; 60-74 Competent (meets the expected standard, some gaps); 40-59 Developing; 20-39 Weak; 0-19 Insufficient demonstrated performance, ONLY for an attempted answer that was fundamentally wrong. "
         "A criterion the interview never tested is state \"not_assessed\" with score null (NEVER 0). A short answer that is correct is not weak; a long irrelevant one is not strong. Do not mark down for accent, style, nervousness, brevity, camera or background, and never infer honesty or ability from emotion or appearance. "
         "Lines marked as not transcribed reliably are missing evidence, not poor answers. Credit only what the candidate personally did. A claim that differs from an external source is NOT a deduction here (factual accuracy is handled separately and only when verified).")

SHAPE = ('"criteria": [{"id": "criterion id exactly as listed", "state": "assessed|not_assessed", "score": int|null, "evidence": [{"turn_id": int (a CANDIDATE turn), "quote": "exact words copied from that turn, at most 40 words", "type": "statement|example|numeric_claim|explanation|work_sample|demonstration|document"}], '
         '"reason": "one sentence tying the score to the quote and the level expected", "strengths": [str], "weaknesses": [str], "missing": ["the evidence that would be needed to score higher"], "confidence": "low|medium|high"}]')


def pass_b_prompt(rubric, transcript, notes, seed):
    order = [d["key"] for d in rubric["dimensions"]] + [c["id"] for d, c in R.criteria_of(rubric)]
    random.Random(seed).shuffle(order)
    return f"""INDEPENDENT SECOND ASSESSMENT. You are a separate assessor who has not seen anyone else's scores. Assess this REAL interview against the criteria below, using only the transcript.
{notes}
TRANSCRIPT:\n{transcript[:14000]}
{criteria_block(rubric, order)}
{SCALE}
Every assessed criterion MUST cite at least one exact quotation from a candidate turn. Do not invent quotations, projects, skills or achievements. If a criterion cannot be supported by an exact quotation, use not_assessed.
Return JSON only: {{{SHAPE}}}"""


def pass_c_prompt(rubric, transcript, notes, ids):
    sub = {"expected_level_text": rubric["expected_level_text"], "dimensions": [{**d, "criteria": [c for c in d["criteria"] if c["id"] in ids]} for d in rubric["dimensions"] if any(c["id"] in ids for c in d["criteria"])]}
    return f"""TIEBREAK ASSESSMENT. Two earlier assessors disagreed about the criteria below. Assess ONLY these criteria afresh and independently from the transcript; you have not seen their scores.
{notes}
TRANSCRIPT:\n{transcript[:14000]}
{criteria_block(sub)}
{SCALE}
Every assessed criterion MUST cite at least one exact quotation from a candidate turn; otherwise use not_assessed.
Return JSON only: {{{SHAPE}}}"""


# ---------------------------------------------------------------- validation of one evaluator's output
class Transcript:
    """The candidate's real words, by turn, for checking quotations; plus which interviewer question each answer followed."""
    def __init__(self, turns, usable):
        self.text = {}; self.question = {}; self.bad = set(); last_q = None
        for t in turns:
            if t.role == "candidate":
                if usable(t): self.text[t.id] = _norm(t.text)
                else: self.bad.add(t.id)
                self.question[t.id] = last_q
            elif getattr(t, "topic", "") != "introductions": last_q = t.id
            else: last_q = t.id

    def find(self, turn_id, quote):
        """(turn id, normalised quote) if this exact quotation is in that candidate turn (or, if the turn id is wrong, in exactly one candidate turn)."""
        q = _norm(quote)
        if not q or len(q) < 4 or len(q.split()) > MAX_QUOTE_WORDS + 5: return None
        if turn_id in self.text and q in self.text[turn_id]: return turn_id, q
        hits = [i for i, b in self.text.items() if q in b]
        return (hits[0], q) if len(hits) == 1 and len(q.split()) >= 4 else None


def clean_pass(raw, rubric, tr):
    """One evaluator's raw JSON -> {criterion_id: validated evaluation}. Every quotation is verified; nothing unverifiable is kept."""
    items = raw.get("criteria") if isinstance(raw, dict) else None
    by = {_s(x.get("id"), 60): x for x in items if isinstance(x, dict)} if isinstance(items, list) else {}
    out = {}
    for d, c in R.criteria_of(rubric):
        x = by.get(c["id"]) or {}
        state = x.get("state") if x.get("state") in ("assessed", "not_assessed") else "not_assessed"
        try:
            sc = x.get("score"); sc = None if sc is None or isinstance(sc, bool) else int(round(float(sc)))
            if sc is not None and not (0 <= sc <= 100): sc = None
        except (TypeError, ValueError): sc = None
        ev, rejected = [], 0
        for e in (x.get("evidence") if isinstance(x.get("evidence"), list) else [])[:5]:
            if not isinstance(e, dict): continue
            try: tid = int(e.get("turn_id"))
            except (TypeError, ValueError): tid = None
            hit = tr.find(tid, e.get("quote"))
            if not hit: rejected += 1; continue
            etype = e.get("type") if e.get("type") in EVIDENCE_TYPES else "statement"
            if any(hit[0] == v["turn_id"] and hit[1] == _norm(v["quote"]) for v in ev): continue
            ev.append({"turn_id": hit[0], "question_id": tr.question.get(hit[0]), "quote": _s(e.get("quote"), 300), "type": etype})
        conf = x.get("confidence") if x.get("confidence") in CONFS else "low"
        notes = []
        if state == "assessed" and sc is not None and not ev:
            state = "insufficient_evidence"; notes.append("The score was dropped: no quotation could be found in the transcript to support it." if x.get("evidence") else "The score was dropped: no supporting quotation was given.")
            sc = None
        elif state == "assessed" and sc is None: state = "insufficient_evidence"; notes.append("No valid score was given.")
        if state == "not_assessed": sc = None
        if rejected:
            notes.append(f"{rejected} quotation(s) could not be found in the transcript and were discarded."); conf = "low"
        if state == "assessed" and len(ev) == 1 and conf == "high": conf = "medium"
        out[c["id"]] = {"state": state, "score": sc, "evidence": ev, "reason": _s(x.get("reason"), 260), "strengths": [_s(v, 160) for v in (x.get("strengths") or []) if _s(v, 160)][:3] if isinstance(x.get("strengths"), list) else [],
                        "weaknesses": [_s(v, 160) for v in (x.get("weaknesses") or []) if _s(v, 160)][:3] if isinstance(x.get("weaknesses"), list) else [],
                        "missing": [_s(v, 160) for v in (x.get("missing") or []) if _s(v, 160)][:3] if isinstance(x.get("missing"), list) else [], "confidence": conf if state == "assessed" else "",
                        "evidence_type": ev[0]["type"] if ev else "", "notes": notes}
    return out


def dedupe_evidence(rubric, evals):
    """One quotation may support several criteria, but never two in the same dimension and never more than MAX_USES_PER_QUOTE overall: the extra uses are removed
    (the criterion keeps any other verified quotation; with none left it becomes insufficient evidence)."""
    dim_of = {c["id"]: d["key"] for d, c in R.criteria_of(rubric)}; uses = {}
    order = sorted(evals, key=lambda i: -(evals[i].get("score") or 0) if evals[i]["state"] == "assessed" else 0)
    for cid in order:
        e = evals[cid]
        if e["state"] != "assessed": continue
        keep = []
        for v in e["evidence"]:
            k = (v["turn_id"], _norm(v["quote"])); u = uses.setdefault(k, [])
            if dim_of[cid] in {dim_of[x] for x in u} or len(u) >= MAX_USES_PER_QUOTE: continue
            u.append(cid); keep.append(v)
        if len(keep) != len(e["evidence"]): e["notes"].append("A quotation already used for another criterion was not counted twice.")
        e["evidence"] = keep
        if not keep: e.update(state="insufficient_evidence", score=None, confidence=""); e["notes"].append("Its only evidence was already counted for another criterion.")
    return evals


# ---------------------------------------------------------------- comparison of independent evaluations
def compare(a, b, threshold=None):
    """Criterion-level comparison of two independent evaluations. Returns (agreed: {id: merged}, conflicts: {id: info}, stats)."""
    thr = threshold or _cfg("EVAL_DISAGREE_POINTS", 20); agreed, conflicts, diffs, both = {}, {}, [], 0
    for cid in a:
        x, y = a[cid], b.get(cid) or {"state": "not_assessed", "score": None, "evidence": []}
        xs, ys = x["state"] == "assessed", y["state"] == "assessed"
        if xs and ys:
            both += 1; d = abs(x["score"] - y["score"]); diffs.append(d)
            if d <= thr:
                m = dict(x); m["score"] = int(round((x["score"] + y["score"]) / 2.0)); m["evidence"] = x["evidence"] + [v for v in y["evidence"] if (v["turn_id"], _norm(v["quote"])) not in {(w["turn_id"], _norm(w["quote"])) for w in x["evidence"]}]
                m["confidence"] = x["confidence"] if CONFS.index(x["confidence"] or "low") <= CONFS.index(y["confidence"] or "low") else y["confidence"]
                m["notes"] = x["notes"] + [f"Two independent evaluations agreed within {d} points."]; agreed[cid] = m
            else: conflicts[cid] = {"a": x["score"], "b": y["score"], "difference": d, "kind": "score_gap", "a_evidence": [v["quote"] for v in x["evidence"]][:2], "b_evidence": [v["quote"] for v in y["evidence"]][:2]}
        elif xs != ys:
            only = x if xs else y; m = dict(only); m["confidence"] = "low" if only["confidence"] == "low" else "medium"
            m["notes"] = only["notes"] + ["Only one of two independent evaluations found enough verified evidence for this criterion."]; agreed[cid] = m
        else:
            m = dict(x) if x["state"] != "not_assessed" or y["state"] == "not_assessed" else dict(y); agreed[cid] = m
    stats = {"compared": both, "mean_abs_diff": round(sum(diffs) / len(diffs), 1) if diffs else None, "max_diff": max(diffs) if diffs else None,
             "agreement": round(sum(1 for d in diffs if d <= thr) / len(diffs), 2) if diffs else None, "threshold": thr}
    return agreed, conflicts, stats


def resolve(conflicts, third, a, b, thr=None):
    """Settle conflicts with a third independent evaluation: its score must fall within the threshold of at least one of the two, and the median is used.
    Otherwise the criterion is DISPUTED: excluded from the definitive score and flagged for human review. Two conflicting evaluations are never simply averaged."""
    thr = thr or _cfg("EVAL_DISAGREE_POINTS", 20); out = {}
    for cid, info in conflicts.items():
        z = (third or {}).get(cid)
        if z and z["state"] == "assessed" and min(abs(z["score"] - info["a"]), abs(z["score"] - info["b"])) <= thr:
            m = dict(a[cid]); m["score"] = sorted([info["a"], info["b"], z["score"]])[1]; seen = {(v["turn_id"], _norm(v["quote"])) for v in m["evidence"]}
            m["evidence"] = m["evidence"] + [v for src in (b[cid], z) for v in src["evidence"] if (v["turn_id"], _norm(v["quote"])) not in seen][:2]
            m["confidence"] = "medium"; m["notes"] = m["notes"] + [f"Evaluators disagreed ({info['a']} vs {info['b']}); a third independent evaluation ({z['score']}) settled it."]; out[cid] = m
        else:
            m = dict(a[cid]); m.update(state="disputed", score=None, confidence="", disagreement={**info, "third": z["score"] if z and z["state"] == "assessed" else None}); m["notes"] = m["notes"] + [f"Independent evaluations conflicted ({info['a']} vs {info['b']}) and could not be settled: needs human review."]; out[cid] = m
    return out


def needs_second_pass(kind, evals):
    """Which interviews get an independent second evaluation. EVAL_INDEPENDENT = never | auto | always. auto: high-stakes types, any critical criterion near its threshold, or any exceptional (90+) score."""
    mode = str(_cfg("EVAL_INDEPENDENT", "auto")).lower()
    if mode == "never": return False
    if mode == "always": return True
    if kind in IMPORTANT_KINDS: return True
    return any(e["state"] == "assessed" and e["score"] is not None and e["score"] >= 90 for e in evals.values())


def near_critical(rubric, evals, margin=12):
    from .scoring import MET_AT
    ids = set(rubric.get("critical") or [])
    return any(e["state"] == "assessed" and abs(e["score"] - MET_AT) <= margin for i, e in evals.items() if i in ids)


def _call(prompt, max_tokens=4500, temperature=0.25):
    text, _ = ai.call(prompt, json_mode=True, temperature=temperature, purpose="interview", max_tokens=max_tokens, effort=_cfg("EVAL_EFFORT", "low"))
    return ai.parse_json(text)


def run_independent(rubric, kind, tr, transcript, notes, first_raw, seed=0, on_phase=None):
    """Pass A's raw output in, the merged criterion evaluations and a review record out. Passes B and C are separate model calls with a different criterion order and
    no sight of earlier scores. Failures of B or C are recorded, never hidden, and never turn into scores."""
    ev_a = dedupe_evidence(rubric, clean_pass(first_raw, rubric, tr)); review = {"passes": 1, "agreement": None, "disputed": [], "needs_human_review": False, "errors": []}
    if not (needs_second_pass(kind, ev_a) or near_critical(rubric, ev_a)): return ev_a, review
    if on_phase: on_phase("second", look=2)   # the ending screen shows that an independent second look is being made
    try:
        ev_b = dedupe_evidence(rubric, clean_pass(_call(pass_b_prompt(rubric, transcript, notes, seed), 3500, 0.3), rubric, tr)); review["passes"] = 2
    except Exception as e:
        log.warning("second evaluation failed: %s", e); review["errors"].append(f"second evaluation failed: {str(e)[:120]}"); review["second_pass_failed"] = True; return ev_a, review
    agreed, conflicts, stats = compare(ev_a, ev_b); review.update(stats)
    if conflicts:
        third = None
        if _cfg("EVAL_TIEBREAK", True):
            if on_phase: on_phase("second", look=3, disputed=len(conflicts))
            try: third = dedupe_evidence(rubric, clean_pass(_call(pass_c_prompt(rubric, transcript, notes, set(conflicts)), 2500, 0.3), rubric, tr)); review["passes"] = 3
            except Exception as e: log.warning("tiebreak failed: %s", e); review["errors"].append(f"tiebreak failed: {str(e)[:120]}")
        agreed.update(resolve(conflicts, third, ev_a, ev_b)); review["conflicts"] = {k: v for k, v in conflicts.items()}
    review["disputed"] = [k for k, v in agreed.items() if v["state"] == "disputed"]; review["needs_human_review"] = bool(review["disputed"]); review["resolved_by_tiebreak"] = [k for k in conflicts if k not in review["disputed"]]
    return agreed, review


def seed_for(sess_id, rubric_hash): return int(hashlib.sha256(f"{sess_id}:{rubric_hash}".encode()).hexdigest()[:8], 16)
