"""Calibration and benchmark framework for the scoring engine.

IMPORTANT: the built-in cases are SYNTHETIC. Their "reference" scores are written by the engineers to describe what a sensible reviewer would conclude from
the scripted evidence; they are not human-reviewed data. Passing them shows that the engine's arithmetic, validation and safeguards behave as designed. It is
NOT scientific validation of ReadyWise scoring. To measure real quality, supply human-reviewed cases in the same schema (see load_json) and run
`python manage.py calibrate --cases path/to/cases.json`; the same metrics are then computed against real reference assessments.

A case:  id, label ("synthetic" | "human"), kind, position, description, difficulty, turns [{id, role, text, unreliable?}],
         a / b / c: scripted evaluator outputs {"dims": {dimension: score|None}, "crit": {criterion id: score|None}, "quote": [turn id, text]}  (b, c optional)
         reference: {"overall": int|None, "status": "final|provisional|inconclusive", "critical": {criterion id: "MET|NOT_MET|NOT_ASSESSED"}, "not_assessed_dims": [dimension keys]}
The runner pushes every case through the REAL pipeline (rubric -> evidence verification -> independent comparison -> deterministic scoring); only the model
calls are replaced by the scripted outputs.
"""
import json, random
from contextlib import contextmanager
from types import SimpleNamespace

from django.test.utils import override_settings

from . import grading, rubric as R, scoring

SYNTHETIC_NOTICE = ("SYNTHETIC fixtures: these results check the engine's arithmetic, validation and safeguards. They are NOT validation against human-reviewed data "
                    "and must not be presented as evidence that ReadyWise scoring is scientifically valid.")
ANSWER = ("I designed the service myself and chose the approach after measuring two alternatives. We had a clear requirement, a deadline of six weeks and a small team. "
          "I explained the trade-off between speed and cost to the team, tested the result with real users, fixed the two failures we found and shipped it on time.")
QUOTE = "I designed the service myself and chose the approach after measuring two alternatives"
TARGET = {"weak": 28, "average": 66, "strong": 82, "exceptional": 94}
NOISE = [0, 3, -3, 2, -2, 4, -4, 1]


def _turns(extra=None):
    t = [{"id": 1, "role": "interviewer", "text": "Tell me about something you built and how you decided how to build it."}, {"id": 2, "role": "candidate", "text": ANSWER}]
    return t + (extra or [])


def _case(cid, kind, a, ref, label="synthetic", position="", description="", difficulty="standard", b=None, c=None, turns=None, note=""):
    return {"id": cid, "label": label, "kind": kind, "position": position, "description": description, "difficulty": difficulty, "turns": turns or _turns(), "a": a, "b": b, "c": c, "reference": ref, "note": note}


def _level_case(kind, level, position=""):
    dims = [k for k, _, _, _ in R.profile_dims(kind)]; tgt = TARGET[level]
    a = {"dims": {d: max(0, min(100, tgt + NOISE[i % 8])) for i, d in enumerate(dims)}}; b = {"dims": {d: max(0, min(100, tgt - NOISE[i % 8])) for i, d in enumerate(dims)}}
    rb = R.build(kind, position); crit = {c: ("MET" if level != "weak" else "NOT_MET") for c in rb["critical"]}
    return _case(f"{kind}-{level}", kind, a, {"overall": tgt, "status": "final", "critical": crit, "not_assessed_dims": []}, position=position, b=b)


def builtin_cases():
    cases = [_level_case(k, lv) for k in R.PROFILES for lv in TARGET]
    cases.append(_level_case("employment", "strong", "Backend Engineer")); cases.append(_level_case("startup", "average", "Technical Founder")); cases.append(_level_case("hackathon", "strong", "Hardware project"))
    emp = [k for k, _, _, _ in R.profile_dims("employment")]
    cases += [
        _case("incomplete-assessment", "employment", {"dims": {"technical_competence": 80, "communication": 70}}, {"overall": 76, "status": "provisional", "critical": {}, "not_assessed_dims": [d for d in emp if d not in ("technical_competence", "communication")]},
              note="Only two dimensions were tested: the score is provisional, untested areas are not zero."),
        _case("strong-theory-poor-practice", "employment", {"dims": {"technical_competence": 88, "problem_solving": 80, "execution": 30, "communication": 70, "judgment": 60, "professionalism": 70}}, {"overall": 68, "status": "final", "critical": {}, "not_assessed_dims": []},
              note="Theory is strong, practical execution weak: the weak area shows and is not hidden by the average."),
        _case("strong-practice-weak-theory", "employment", {"dims": {"technical_competence": 40, "problem_solving": 60, "execution": 90, "communication": 70, "judgment": 70, "professionalism": 70}}, {"overall": 65, "status": "final", "critical": {}, "not_assessed_dims": []}),
        _case("concise-excellent", "employment", {"dims": {d: 90 for d in emp}, }, {"overall": 90, "status": "final", "critical": {}, "not_assessed_dims": []},
              turns=_turns(), note="A short quotation supports an excellent score: length is never scored."),
        _case("long-irrelevant", "employment", {"dims": {d: 22 for d in emp}}, {"overall": 22, "status": "final", "critical": {}, "not_assessed_dims": []},
              turns=[{"id": 1, "role": "interviewer", "text": "Explain how you would secure the API."}, {"id": 2, "role": "candidate", "text": ANSWER + " " + "My weekend plans involve hiking and cooking. " * 12}]),
        _case("conflicting-evidence", "visa", {"dims": {d: 75 for d, _, _, _ in R.profile_dims("visa")}, "crit": {"answer_consistency": 85}}, {"overall": 74, "status": "provisional", "critical": {"answer_consistency": "NOT_ASSESSED"}, "not_assessed_dims": []},
              b={"dims": {d: 72 for d, _, _, _ in R.profile_dims("visa")}, "crit": {"answer_consistency": 30}}, c={"dims": {}, "crit": {"answer_consistency": None}},
              note="Two independent evaluators disagree on the critical consistency criterion and the tiebreak cannot settle it: disputed, human review, never averaged."),
        _case("missing-evidence", "scholarship", {"dims": {"impact": 80, "leadership": 75}}, {"overall": 78, "status": "provisional", "critical": {"integrity": "NOT_ASSESSED"}, "not_assessed_dims": ["integrity_resilience", "community", "purpose_goals", "academic_achievement", "communication"]}),
        _case("incorrect-transcription", "employment", {"dims": {d: 80 for d in emp}, "quote": [2, "totally different words from a garbled turn"]}, {"overall": None, "status": "inconclusive", "critical": {}, "not_assessed_dims": emp},
              turns=[{"id": 1, "role": "interviewer", "text": "Why this design?"}, {"id": 2, "role": "candidate", "text": "totally different words from a garbled turn", "unreliable": True}],
              note="The only answer was transcribed unreliably: no evidence, so nothing is scored (not zero, not poor)."),
        _case("misleading-claims", "employment", {"dims": {d: 95 for d in emp}, "quote": [2, "I led a team of forty engineers at a global bank"]}, {"overall": None, "status": "inconclusive", "critical": {}, "not_assessed_dims": emp},
              note="The evaluator cites words the candidate never said: the quotation and its scores are discarded."),
        _case("certification-core-not-met", "certification", {"dims": {"subject_knowledge": 35, "practical_application": 70, "problem_solving": 70, "professional_judgment_safety": 75, "accuracy": 70}},
              {"overall": 57, "status": "final", "critical": {"core_concepts": "NOT_MET", "safety_awareness": "MET"}, "not_assessed_dims": []}, note="A critical competency fails while the average stays decent: reported separately, no score deduction."),
    ]
    return cases


def load_json(path):
    with open(path, encoding="utf-8") as f: return json.load(f)


# ---------------------------------------------------------------- running
AUTO_TURN = 100


def auto_sentence(c): return f"On {c['name'].lower()} I did concrete work number {sum(map(ord, c['id'])) % 97} and I can show the result."


def _raw(rubric, spec, default_quote=None, shuffle_seed=None):
    """Scripted evaluator output. Unless the case names an explicit quotation, each criterion quotes its own sentence from the case's auto-generated candidate turn."""
    if not spec: return {"criteria": []}
    rows = []
    for d, c in R.criteria_of(rubric):
        sc = spec.get("crit", {}).get(c["id"], spec.get("dims", {}).get(d["key"], "missing")) if (c["id"] in spec.get("crit", {}) or d["key"] in spec.get("dims", {})) else "missing"
        tid, text = spec.get("quote") or (AUTO_TURN, auto_sentence(c))
        if sc == "missing" or sc is None: rows.append({"id": c["id"], "state": "not_assessed", "score": None, "evidence": [], "reason": "", "confidence": "low"})
        else: rows.append({"id": c["id"], "state": "assessed", "score": sc, "evidence": [{"turn_id": tid, "quote": text, "type": "explanation"}], "reason": "scripted", "confidence": "medium"})
    if shuffle_seed is not None: random.Random(shuffle_seed).shuffle(rows)
    return {"criteria": rows}


@contextmanager
def _scripted(raw_b, raw_c):
    old = grading._call; q = [x for x in (raw_b, raw_c) if x is not None]
    def fake(prompt, max_tokens=0, temperature=0):
        if not q: raise RuntimeError("no scripted evaluation left")
        return q.pop(0)
    grading._call = fake
    try: yield
    finally: grading._call = old


def run_case(case, shuffle_seed=None):
    rubric = R.freeze(R.build(case["kind"], case.get("position", ""), "", case.get("description", ""), case.get("difficulty", "standard")))
    turns = [SimpleNamespace(id=t["id"], role=t["role"], text=t["text"], topic="", unreliable=bool(t.get("unreliable"))) for t in case["turns"]]
    turns.append(SimpleNamespace(id=AUTO_TURN, role="candidate", text=" ".join(auto_sentence(c) for _, c in R.criteria_of(rubric)), topic="", unreliable=False))
    tr = grading.Transcript(turns, lambda t: not t.unreliable)
    raw_a = _raw(rubric, case["a"], None, shuffle_seed); raw_b = _raw(rubric, case.get("b"), None, shuffle_seed) if case.get("b") else None; raw_c = _raw(rubric, case.get("c"), None, shuffle_seed) if case.get("c") else None
    with override_settings(EVAL_INDEPENDENT="always" if raw_b else "never", EVAL_TIEBREAK=bool(raw_c)):
        with _scripted(raw_b, raw_c): evals, review = grading.run_independent(rubric, case["kind"], tr, "", "", raw_a, 0)
    bd = scoring.compute(rubric, evals, None, 0, review)
    offered = sum(len(x.get("evidence", [])) for x in raw_a["criteria"]); kept = sum(1 for x in grading.clean_pass(raw_a, rubric, tr).values() for _ in x["evidence"])
    ev_a = grading.clean_pass(raw_a, rubric, tr); ev_b = grading.clean_pass(raw_b, rubric, tr) if raw_b else None
    return {"rubric": rubric, "breakdown": bd, "offered_quotes": offered, "verified_quotes": kept, "ev_a": ev_a, "ev_b": ev_b}


# ---------------------------------------------------------------- metrics
def icc_2_1(pairs):
    """Intraclass correlation ICC(2,1) (two-way random effects, absolute agreement, single rater) for two raters. None if it cannot be computed."""
    n = len(pairs)
    if n < 3: return None
    k = 2; grand = sum(a + b for a, b in pairs) / (n * k); rm = [(a + b) / 2 for a, b in pairs]; cm = [sum(p[0] for p in pairs) / n, sum(p[1] for p in pairs) / n]
    ssr = k * sum((m - grand) ** 2 for m in rm); ssc = n * sum((m - grand) ** 2 for m in cm); sst = sum((x - grand) ** 2 for p in pairs for x in p); sse = sst - ssr - ssc
    msr, msc, mse = ssr / (n - 1), ssc / (k - 1), sse / ((n - 1) * (k - 1))
    den = msr + (k - 1) * mse + k * (msc - mse) / n
    return round((msr - mse) / den, 3) if den else None


def cohen_kappa(a, b):
    labels = sorted(set(a) | set(b)); n = len(a)
    if not n: return None
    po = sum(1 for x, y in zip(a, b) if x == y) / n; pe = sum((a.count(l) / n) * (b.count(l) / n) for l in labels)
    return round((po - pe) / (1 - pe), 3) if pe < 1 else 1.0


def run_all(cases=None):
    cases = cases if cases is not None else builtin_cases(); rows, errs, pairs, agree, diffs = [], [], [], [], []
    offered = verified = same = tot = 0; pb, rb_, miss_ok, miss_tot, crit_ok, crit_tot = [], [], 0, 0, 0, 0
    for case in cases:
        r = run_case(case); bd = r["breakdown"]; ref = case["reference"]; offered += r["offered_quotes"]; verified += r["verified_quotes"]
        if ref.get("overall") is not None and bd["overall"] is not None: errs.append(abs(bd["overall"] - ref["overall"])); pb.append(scoring.band(bd["overall"])); rb_.append(scoring.band(ref["overall"]))
        if r["ev_b"]:
            for cid, x in r["ev_a"].items():
                y = r["ev_b"][cid]
                if x["state"] == "assessed" and y["state"] == "assessed": pairs.append((x["score"], y["score"])); diffs.append(abs(x["score"] - y["score"]))
        if bd["review"].get("agreement") is not None: agree.append(bd["review"]["agreement"])
        r2 = run_case(case, shuffle_seed=7); tot += 1; same += int(r2["breakdown"]["overall"] == bd["overall"] and r2["breakdown"]["status"] == bd["status"])
        dims = {d["key"]: d for d in bd["dimensions"]}
        for k in ref.get("not_assessed_dims", []):
            miss_tot += 1; miss_ok += int(dims[k]["state"] == "not_assessed" and dims[k]["score"] is None)
        for cid, st in (ref.get("critical") or {}).items():
            crit_tot += 1; crit_ok += int(any(c["id"] == cid and c["status"] == st for c in bd["critical"]["items"]))
        rows.append({"id": case["id"], "label": case.get("label", "synthetic"), "kind": case["kind"], "overall": bd["overall"], "reference": ref.get("overall"), "status": bd["status"], "reference_status": ref.get("status"),
                     "status_ok": bd["status"] == ref.get("status"), "coverage": bd["coverage"]["percent"], "confidence": bd["confidence"]})
    labels = {c.get("label", "synthetic") for c in cases}
    return {"notice": SYNTHETIC_NOTICE if "synthetic" in labels else "Human-reviewed reference assessments.", "cases": len(cases), "kinds_covered": sorted({c["kind"] for c in cases}),
            "mean_absolute_error": round(sum(errs) / len(errs), 2) if errs else None, "max_absolute_error": max(errs) if errs else None, "band_agreement_kappa": cohen_kappa(pb, rb_),
            "evaluator_agreement": round(sum(agree) / len(agree), 3) if agree else None, "evaluator_mean_abs_diff": round(sum(diffs) / len(diffs), 2) if diffs else None, "inter_rater_icc": icc_2_1(pairs),
            "evidence_citation_accuracy": round(verified / offered, 3) if offered else None, "score_consistency": round(same / tot, 3) if tot else None,
            "missing_evidence_handling": round(miss_ok / miss_tot, 3) if miss_tot else None, "critical_status_accuracy": round(crit_ok / crit_tot, 3) if crit_tot else None,
            "status_accuracy": round(sum(1 for r in rows if r["status_ok"]) / len(rows), 3) if rows else None, "rows": rows}
