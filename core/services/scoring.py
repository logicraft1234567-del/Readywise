"""The scoring engine: plain Python, no AI. The AI supplies criterion-level assessments and evidence; this module validates them against the FROZEN rubric and
calculates every number, the same way every time.

  LEVEL 1  criterion scores -> dimension score          (criterion weights inside the dimension, over the criteria that were assessed)
  LEVEL 2  dimension scores -> overall performance      (the frozen dimension weights, rescaled over the dimensions that were assessed)
  LEVEL 3  overall performance, rounded once, minus the documented verified-fact adjustment (findings.penalty_policy) if any

Four things are reported separately and never merged into one number:
  PERFORMANCE      what the candidate demonstrated (0 to 100)
  COVERAGE         the share of the planned assessment (by weight) that was actually assessed
  CONFIDENCE       how reliable the evidence is (evidence count, verification, evaluator agreement)
  CRITICAL STATUS  MET / NOT_MET / NOT_ASSESSED for each essential competency; never a score deduction

A criterion that was not tested is NOT_ASSESSED (left out, never zero). Without enough coverage the result is PROVISIONAL, never presented as final.
"""
from . import rubric as R

ENGINE_VERSION = "rw-score-4.0"
MET_AT = 60                  # a critical criterion is MET from the Competent band up
FINAL_COVERAGE = 0.75        # share of the planned weight that must be assessed before a result can be final
MIN_CRITERIA_FINAL = 4       # and at least this many criteria must be assessed
STATES = ("assessed", "not_assessed", "insufficient_evidence", "disputed")
_CONF = {"low": 0, "medium": 1, "high": 2}


def band(score):
    return next(lab for lo, lab in R.BANDS if score >= lo)


def round_half_up(x):
    return int(x + 0.5) if x >= 0 else -int(-x + 0.5)


def _conf_name(v): return "high" if v >= 1.5 else "medium" if v >= 0.7 else "low"


def compute(rubric, evals, penalties=None, excluded_turns=0, review=None):
    """rubric: the frozen rubric. evals: {criterion_id: {state, score, confidence, evidence[], ...}} already validated by grading.validate_evals.
    Returns the complete breakdown. overall is None when nothing could be assessed (inconclusive, never zero)."""
    errs = R.validate(rubric)
    if errs: raise ValueError("invalid rubric: " + "; ".join(errs))
    dims, crit_rows = [], []
    all_w = a_w = 0.0; assessed_n = total_n = 0; conf_pts = []; disputed = []
    for d in rubric["dimensions"]:
        rows = []; got_w = 0.0; acc = 0.0
        for c in d["criteria"]:
            e = evals.get(c["id"]) or {}
            st = e.get("state") if e.get("state") in STATES else "not_assessed"
            sc = e.get("score") if st == "assessed" and isinstance(e.get("score"), (int, float)) and not isinstance(e.get("score"), bool) else None
            if sc is None and st == "assessed": st = "insufficient_evidence"
            overall_w = d["weight"] * c["weight"] / 100.0
            total_n += 1; all_w += overall_w
            row = {"id": c["id"], "name": c["name"], "dimension": d["key"], "weight": c["weight"], "overall_weight": round(overall_w, 2), "critical": c["critical"], "state": st,
                   "score": None if sc is None else int(max(0, min(100, round_half_up(sc)))), "band": "" if sc is None else band(sc), "expected_level": c["expected_level"],
                   "confidence": e.get("confidence", "low") if st == "assessed" else "", "evidence": e.get("evidence") or [], "reason": e.get("reason", ""), "strengths": e.get("strengths") or [],
                   "weaknesses": e.get("weaknesses") or [], "missing": e.get("missing") or [], "evidence_type": e.get("evidence_type", ""), "notes": e.get("notes") or [], "jd": c.get("jd", "")}
            if st == "disputed": disputed.append(c["id"]); row["disagreement"] = e.get("disagreement")
            rows.append(row)
            if st == "assessed":
                assessed_n += 1; a_w += overall_w; got_w += c["weight"]; acc += row["score"] * c["weight"]
                conf_pts.append(_CONF.get(row["confidence"], 0) * (0.85 if len(row["evidence"]) <= 1 else 1.0))
            if c["critical"]: crit_rows.append(row)
        cov = got_w / 100.0
        if got_w:
            sc = acc / got_w
            dims.append({"key": d["key"], "label": d["label"], "meaning": d["meaning"], "weight": d["weight"], "score": round_half_up(sc), "band": band(sc), "coverage": int(round(cov * 100)), "state": "assessed", "criteria": rows, "_raw": sc})
        else:
            dims.append({"key": d["key"], "label": d["label"], "meaning": d["meaning"], "weight": d["weight"], "score": None, "band": "", "coverage": 0, "state": "not_assessed", "criteria": rows, "_raw": None})
    used = [x for x in dims if x["state"] == "assessed"]
    wsum = sum(x["weight"] for x in used)
    raw_overall = (sum(x["_raw"] * x["weight"] for x in used) / wsum) if wsum else None
    for x in dims: x.pop("_raw")
    pen = penalties if isinstance(penalties, dict) else {"items": [], "total": 0, "skipped": []}
    penalty = int(pen.get("total", 0) or 0) if raw_overall is not None else 0
    before = None if raw_overall is None else round_half_up(raw_overall)
    overall = None if raw_overall is None else max(0, min(100, round_half_up(raw_overall - penalty)))
    coverage = (a_w / all_w) if all_w else 0.0
    avg_conf = (sum(conf_pts) / len(conf_pts)) if conf_pts else 0.0
    if review and review.get("agreement") is not None and review["agreement"] < 0.7: avg_conf = min(avg_conf, 0.69)
    conf = "low" if (assessed_n < 3 or coverage < 0.5) else _conf_name(avg_conf)
    crit = []
    for r in crit_rows:
        st = "MET" if (r["state"] == "assessed" and r["score"] >= MET_AT) else "NOT_MET" if r["state"] == "assessed" else "NOT_ASSESSED"
        crit.append({"id": r["id"], "name": r["name"], "dimension": r["dimension"], "status": st, "score": r["score"], "confidence": r["confidence"], "evidence": r["evidence"][:2], "reason": r["reason"],
                     "consequence": {"MET": "Demonstrated at or above the competent level.", "NOT_MET": "An essential requirement was not demonstrated; this is reported on its own and does not change the numerical score, but the result should not be read as ready for this opportunity.",
                                     "NOT_ASSESSED": "The interview did not test this essential requirement, so no conclusion about it is possible; it is not counted as a failure."}[st]})
    unassessed = [{"id": r["id"], "name": r["name"], "dimension": r["dimension"], "critical": r["critical"], "state": r["state"]} for d in dims for r in d["criteria"] if r["state"] != "assessed"]
    reasons = []
    if overall is None: status = "inconclusive"; reasons.append("No criterion could be assessed from verified evidence.")
    else:
        if coverage < FINAL_COVERAGE: reasons.append(f"Only {int(round(coverage * 100))}% of the planned assessment was covered (at least {int(FINAL_COVERAGE * 100)}% is needed).")
        if assessed_n < MIN_CRITERIA_FINAL: reasons.append(f"Only {assessed_n} criteria were assessed (at least {MIN_CRITERIA_FINAL} are needed).")
        na = [c["name"] for c in crit if c["status"] == "NOT_ASSESSED"]
        if na: reasons.append("Essential requirements not assessed: " + ", ".join(na) + ".")
        if disputed: reasons.append(f"{len(disputed)} criteria had conflicting independent evaluations and need human review.")
        if conf == "low": reasons.append("The evidence is too thin or too weakly verified to rely on.")
        status = "final" if not reasons else "provisional"
    return {"version": 4, "engine": ENGINE_VERSION, "overall": overall, "level": "" if overall is None else band(overall), "status": status, "provisional": status == "provisional", "status_reasons": reasons,
            "performance": {"score": overall, "before_adjustment": before, "adjustment": penalty, "adjustments": pen.get("items", []), "adjustments_skipped": pen.get("skipped", [])},
            "coverage": {"percent": int(round(coverage * 100)), "assessed": assessed_n, "planned": total_n, "unassessed": unassessed},
            "confidence": conf, "confidence_score": round(avg_conf, 2), "dimensions": dims, "weights": {d["key"]: d["weight"] for d in rubric["dimensions"]},
            "critical": {"met": sum(1 for c in crit if c["status"] == "MET"), "not_met": sum(1 for c in crit if c["status"] == "NOT_MET"), "not_assessed": sum(1 for c in crit if c["status"] == "NOT_ASSESSED"), "total": len(crit), "items": crit},
            "disputed": disputed, "review": review or {}, "excluded_turns": excluded_turns, "kind": rubric["kind"], "role": rubric.get("role", ""), "role_label": rubric.get("role_label", ""), "expected_level": rubric.get("expected_level", ""),
            "rubric_version": rubric.get("rubric_version"), "rubric_hash": rubric.get("hash"), "penalty": penalty, "penalties": pen.get("items", []), "penalties_skipped": pen.get("skipped", []), "before_penalty": before}


# ---------------------------------------------------------------- helpers used across the app
def level_for(score): return band(score)


def kind_key(kind): return kind if kind in R.PROFILES else "employment"


def dims_for(kind): return [k for k, _, _, _ in R.profile_dims(kind_key(kind))]


def weights(kind): return {k: w for k, _, w, _ in R.profile_dims(kind_key(kind))}


def weights_for(kind, position="", description="", title=""):
    """The weights this interview type AND role will use (exactly 100). The role re-weights the type's default profile."""
    return R.weights_for(kind_key(kind), position, description, title)


def role_profile(position="", description="", kind="employment", title=""):
    r = R.role_for(kind_key(kind), position, title, description); return r["id"] if r else ""


def dim_info(kind): return {k: (l, m) for k, l, _, m in R.profile_dims(kind_key(kind))}


CATEGORY_OF = {   # which of the long-term skill categories (models.CATS) a dimension feeds; used only for the skills memory and dashboards, never for the score
    "technical": ("technical_competence", "technical_foundations", "domain_knowledge", "subject_knowledge", "subject_expertise", "technical_product", "technical_implementation", "technical_reasoning", "practical_application", "accuracy", "academic_achievement", "functionality"),
    "system_design": ("engineering_judgment", "execution_completeness"),
    "communication": ("communication", "demo_communication"),
    "behavioural": ("professionalism", "teamwork_professionalism", "motivation", "maturity_integrity", "integrity_resilience", "collaboration_integrity", "leadership", "community", "learning_ability", "learning_potential", "consistency", "professional_judgment_safety"),
    "strategic": ("judgment", "problem_solving", "critical_thinking", "market_business", "market", "business_model", "risk_judgment", "traction", "innovation", "innovation_differentiation", "innovation_originality", "purpose_goals", "purpose_of_travel", "future_vision", "execution_feasibility", "impact", "previous_impact", "problem_relevance", "academic_potential"),
    "company": ("programme_fit", "financial_arrangements", "travel_plans", "execution_ownership", "execution"),
}


def category_scores(breakdown):
    """Skill-category scores (0 to 100) derived from the assessed dimensions, weighted by the frozen dimension weights; None for a category with no assessed dimension."""
    out = {}
    for cat, keys in CATEGORY_OF.items():
        rows = [d for d in breakdown.get("dimensions", []) if d["key"] in keys and d.get("score") is not None]
        w = sum(d["weight"] for d in rows)
        out[cat] = round_half_up(sum(d["score"] * d["weight"] for d in rows) / w) if w else None
    return out
