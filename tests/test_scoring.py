"""The scoring engine's building blocks: profiles, role adaptation, rubric validation and freezing, criterion evidence checks, independent evaluation and the deterministic maths."""
import copy, pytest
from types import SimpleNamespace
from core.services import rubric as R, scoring as S, grading as G

SPEC = {  # the published default weights, exactly
    "employment": {"technical_competence": 25, "problem_solving": 20, "execution": 20, "communication": 15, "judgment": 10, "professionalism": 10},
    "startup": {"innovation": 15, "technical_product": 15, "execution_ownership": 20, "market_business": 15, "traction": 15, "problem_solving": 10, "judgment": 5, "communication": 5},
    "internship": {"technical_foundations": 15, "learning_ability": 25, "problem_solving": 15, "execution": 15, "communication": 10, "motivation": 10, "professionalism": 10},
    "graduate": {"domain_knowledge": 15, "critical_thinking": 20, "problem_solving": 20, "learning_potential": 15, "communication": 10, "motivation": 10, "teamwork_professionalism": 10},
    "admission": {"subject_knowledge": 25, "critical_thinking": 20, "academic_potential": 20, "programme_fit": 15, "communication": 10, "maturity_integrity": 10},
    "scholarship": {"academic_achievement": 15, "impact": 20, "leadership": 15, "purpose_goals": 15, "community": 15, "communication": 10, "integrity_resilience": 10},
    "visa": {"purpose_of_travel": 25, "consistency": 25, "financial_arrangements": 20, "travel_plans": 15, "communication": 15},
    "fellowship": {"subject_expertise": 20, "innovation": 15, "previous_impact": 20, "future_vision": 15, "execution_feasibility": 10, "communication": 10, "collaboration_integrity": 10},
    "pitch": {"innovation_differentiation": 20, "market": 15, "traction": 15, "business_model": 15, "technical_product": 10, "communication": 10, "risk_judgment": 10, "execution": 5},
    "hackathon": {"technical_implementation": 25, "innovation_originality": 20, "functionality": 20, "problem_relevance": 10, "execution_completeness": 10, "technical_reasoning": 5, "demo_communication": 5, "engineering_judgment": 5},
    "certification": {"subject_knowledge": 40, "practical_application": 30, "problem_solving": 15, "professional_judgment_safety": 10, "accuracy": 5},
}
QUOTE_TURN = "I designed the queue myself and chose Kafka over SQS after we measured the latency under load"


def full_evals(rubric, score=80, conf="high", n_ev=2):
    return {c["id"]: {"state": "assessed", "score": score, "confidence": conf, "evidence": [{"turn_id": 1, "quote": f"q{i}", "type": "statement", "question_id": 0} for i in range(n_ev)]} for d, c in R.criteria_of(rubric)}


@pytest.mark.parametrize("kind", sorted(SPEC))
def test_every_interview_type_has_its_exact_default_profile_and_a_valid_rubric(kind):
    assert {k: w for k, _, w, _ in R.PROFILES[kind]} == SPEC[kind] and sum(SPEC[kind].values()) == 100
    r = R.build(kind); assert R.validate(r) == [] and {d["key"]: d["weight"] for d in r["dimensions"]} == SPEC[kind]
    for d in r["dimensions"]:
        assert sum(c["weight"] for c in d["criteria"]) == 100 and len(d["criteria"]) >= 1
        for c in d["criteria"]:
            assert c["id"] and c["description"] and c["instructions"] and c["positive"] and c["weakness"] and c["expected_level"] in R.LEVELS and set(c["anchors"]) == {"90", "75", "60", "40", "20", "0"}


def test_innovation_is_only_a_dimension_where_the_type_calls_for_it():
    has = lambda k: any("innovation" in d for d in SPEC[k])
    assert {k for k in SPEC if has(k)} == {"startup", "fellowship", "pitch", "hackathon"}
    for k in ("employment", "internship", "graduate", "admission", "scholarship", "visa", "certification"): assert not any("innovation" in d["key"] for d in R.build(k)["dimensions"])


EMP = {"Backend Engineer": "backend_engineer", "Frontend Engineer": "frontend_engineer", "Full-Stack Developer": "fullstack_developer", "Data Scientist": "data_scientist", "Machine Learning Engineer": "ml_engineer", "Electrical Engineer": "electrical_engineer",
       "Product Manager": "product_manager", "Sales Executive": "sales_executive", "Business Analyst": "business_analyst", "Cybersecurity Analyst": "cybersecurity_analyst", "Project Manager": "project_manager"}


@pytest.mark.parametrize("position,rid", sorted(EMP.items()))
def test_every_employment_role_changes_the_actual_weights_and_criteria(position, rid):
    r = R.build("employment", position); assert r["role"] == rid and R.validate(r) == [] and sum(d["weight"] for d in r["dimensions"]) == 100
    w = {d["key"]: d["weight"] for d in r["dimensions"]}; assert w != SPEC["employment"]
    assert R.weights_for("employment", position) == w and S.weights_for("employment", position) == w          # weights_for really applies the role
    base = {c["id"] for d, c in R.criteria_of(R.build("employment", "Receptionist"))}; assert {c["id"] for d, c in R.criteria_of(r)} != base


def test_roles_of_every_family_and_unrelated_positions():
    for pos, rid in (("Technical Founder", "technical_founder"), ("Business Founder", "business_founder"), ("Solo Founder", "solo_founder"), ("Co-founder", "cofounder"), ("Operations lead", "startup_operator")):
        assert R.build("startup", pos)["role"] == rid
    for pos, rid in (("AI/ML Project", "ai_ml_project"), ("Software Engineering Project", "software_project"), ("Hardware project", "hardware_project"), ("Social impact", "social_impact_project"), ("Fintech payments", "fintech_project"), ("HealthTech", "healthtech_project")):
        r = R.build("hackathon", pos); assert r["role"] == rid and R.validate(r) == []
    assert R.build("employment", "Receptionist")["role"] == "" and R.weights_for("employment", "Receptionist") == SPEC["employment"]
    be, sales = R.weights_for("employment", "Backend Engineer"), R.weights_for("employment", "Sales Executive")
    assert be["technical_competence"] > SPEC["employment"]["technical_competence"] > sales["technical_competence"] and sales["communication"] > be["communication"]
    assert "innovation" in {d["key"] for d in R.build("employment", "Machine Learning Engineer")["dimensions"]}      # a role may add a dimension the type lacks
    assert R.weights_for("hackathon", "Fintech payments")["engineering_judgment"] > SPEC["hackathon"]["engineering_judgment"]


def test_backend_rubric_has_the_required_criteria_and_critical_security():
    r = R.build("employment", "Backend Engineer"); ids = {d["key"]: [c["id"] for c in d["criteria"]] for d in r["dimensions"]}
    assert ids["technical_competence"] == ["system_architecture", "api_design", "database_design", "security", "performance_scalability", "error_handling", "testing"]
    assert ids["problem_solving"] == ["problem_identification", "root_cause", "alternatives", "logical_reasoning", "tradeoffs"] and ids["execution"] == ["practical_implementation", "code_quality", "testing_strategy", "debugging", "deployment_understanding"]
    assert r["critical"] == ["security"] and R.build("data_scientist" and "employment", "Data Scientist")["critical"] == ["statistical_reasoning", "data_integrity"]
    assert "originality" in [c["id"] for c in next(d for d in R.build("startup")["dimensions"] if d["key"] == "innovation")["criteria"]]


def test_default_critical_competencies_by_type():
    assert R.build("certification")["critical"] == ["core_concepts", "safety_awareness"] and R.build("scholarship")["critical"] == ["integrity"] and "working_core" in R.build("hackathon")["critical"] and R.build("employment")["critical"] == []


def test_job_description_sets_requirements_emphasis_and_critical_skills():
    jd = "Requirements:\n- 5+ years of experience with Python\n- Must have strong PostgreSQL and API design skills\nNice to have:\n- Kubernetes deployment\nWe value teamwork and communication."
    q = R.extract_requirements(jd); assert q["experience"]["years"] == 5 and "python" in q["technical"] and any("PostgreSQL" in m for m in q["mandatory"]) and any("Kubernetes" in m for m in q["preferred"]) and q["behavioural"] and q["critical_skills"]
    plain, tuned = R.build("employment", "Backend Engineer"), R.build("employment", "Backend Engineer", description=jd)
    wt = lambda r, cid: next(c["weight"] for d, c in R.criteria_of(r) if c["id"] == cid); jdv = lambda r, cid: next(c["jd"] for d, c in R.criteria_of(r) if c["id"] == cid)
    assert wt(tuned, "database_design") > wt(plain, "database_design") and jdv(tuned, "database_design") == "mandatory" and jdv(tuned, "deployment_understanding") == "preferred" and R.validate(tuned) == []
    assert len(tuned["critical"]) <= 3 and tuned["requirements"]["mandatory"]


def test_expected_level_changes_the_standard_and_the_anchors():
    assert R.expected_level("internship", "Software Intern") == "entry" and R.expected_level("employment", "Senior Backend Engineer") == "senior" and R.expected_level("employment", "Principal Engineer") == "expert"
    assert R.expected_level("employment", "Junior Developer") == "junior" and R.expected_level("employment", "Developer", difficulty="expert") == "senior"
    a, b = R.build("employment", "Junior Backend Engineer"), R.build("employment", "Senior Backend Engineer")
    ca, cb = R.criteria_of(a)[0][1], R.criteria_of(b)[0][1]; assert ca["expected_level"] == "junior" and cb["expected_level"] == "senior" and ca["anchors"]["75"] != cb["anchors"]["75"]
    assert "NOT expected" in R.LEVEL_TEXT["entry"] and "only Developing" in R.LEVEL_TEXT["senior"]


def test_rubric_validation_freezing_and_integrity():
    r = R.build("employment", "Backend Engineer"); f = R.freeze(r); assert f["frozen"] and f["hash"] and R.is_intact(f)
    bad = copy.deepcopy(r); bad["dimensions"][0]["weight"] += 1; assert any("not 100" in e for e in R.validate(bad))
    with pytest.raises(R.RubricError): R.freeze(bad)
    bad2 = copy.deepcopy(r); bad2["dimensions"][1]["criteria"][0]["weight"] += 5; assert R.validate(bad2)
    bad3 = copy.deepcopy(r); bad3["critical"] = ["nonexistent"]; assert R.validate(bad3)
    bad4 = copy.deepcopy(r); bad4["dimensions"][0]["criteria"][1]["id"] = bad4["dimensions"][0]["criteria"][0]["id"]; assert any("duplicate" in e for e in R.validate(bad4))
    t = copy.deepcopy(f); t["dimensions"][0]["weight"] = 99; assert not R.is_intact(t)
    t = copy.deepcopy(f); t["dimensions"][0]["criteria"][0]["weight"] += 1; assert not R.is_intact(t)
    assert R.norm_int({"a": 1, "b": 1, "c": 1}) == {"a": 34, "b": 33, "c": 33} and sum(R.norm_int({"a": 7.3, "b": 2.1, "c": 0.4, "d": 11}).values()) == 100


def test_a_broken_role_overlay_falls_back_to_the_plain_profile(monkeypatch):
    real = R._build; calls = []
    def flaky(kind, position, *a, **k):
        calls.append(position)
        if position: raise ValueError("bad overlay")
        return real(kind, position, *a, **k)
    monkeypatch.setattr(R, "_build", flaky); r = R.build("employment", "Backend Engineer"); assert r["role"] == "" and "bad overlay" in r["fallback_reason"] and R.validate(r) == []


# ---------------------------------------------------------------- the maths
def test_three_level_calculation_by_hand():
    r = R.freeze(R.build("employment")); ev = {}
    for d, c in R.criteria_of(r):
        if d["key"] == "technical_competence": ev[c["id"]] = {"state": "assessed", "score": {"role_knowledge": 90, "role_depth": 70, "role_tools": 50, "role_standards": 30}[c["id"]], "confidence": "high", "evidence": [1, 2]}
        if d["key"] == "communication": ev[c["id"]] = {"state": "assessed", "score": 60, "confidence": "high", "evidence": [1, 2]}
    b = S.compute(r, ev); dims = {d["key"]: d for d in b["dimensions"]}
    assert dims["technical_competence"]["score"] == round((90 * 30 + 70 * 25 + 50 * 25 + 30 * 20) / 100) == 63 and dims["communication"]["score"] == 60
    assert b["overall"] == round((63 * 25 + 60 * 15) / 40) == 62 and b["weights"] == SPEC["employment"] and b["coverage"]["percent"] == 40


def test_missing_evidence_is_not_zero_and_gives_provisional_not_final():
    r = R.freeze(R.build("employment")); ev = full_evals(r, 70); first = next(iter(ev)); ev = {k: v for k, v in list(ev.items())[:6]}
    b = S.compute(r, ev); assert b["overall"] == 70 and b["status"] == "provisional" and b["coverage"]["unassessed"] and b["status_reasons"]
    assert S.compute(r, {})["overall"] is None and S.compute(r, {})["status"] == "inconclusive"
    one = S.compute(r, {first: {"state": "assessed", "score": 12, "confidence": "high", "evidence": [1, 2]}}); assert one["overall"] == 12 and one["status"] == "provisional" and one["confidence"] == "low"


def test_full_high_confidence_coverage_is_final_and_weights_renormalise():
    r = R.freeze(R.build("employment")); b = S.compute(r, full_evals(r, 80)); assert b["overall"] == 80 and b["status"] == "final" and b["coverage"]["percent"] == 100 and b["confidence"] == "high"
    ev = full_evals(r, 80)
    for d, c in R.criteria_of(r):
        if d["key"] in ("judgment", "professionalism"): ev[c["id"]]["state"] = "not_assessed"
    b = S.compute(r, ev); assert b["overall"] == 80 and b["coverage"]["percent"] == 80    # the rest is rescaled, untested areas neither help nor hurt


def test_critical_competency_gates_are_separate_from_the_score():
    r = R.freeze(R.build("employment", "Backend Engineer")); ev = full_evals(r, 85)
    ev["security"].update(score=30); b = S.compute(r, ev); item = b["critical"]["items"][0]
    assert item["status"] == "NOT_MET" and b["critical"]["not_met"] == 1 and "does not change the numerical score" in item["consequence"]
    ev2 = full_evals(r, 85); ev2["security"].update(score=85); assert S.compute(r, ev2)["critical"]["items"][0]["status"] == "MET"
    ev3 = {k: v for k, v in full_evals(r, 85).items() if k != "security"}; b3 = S.compute(r, ev3); assert b3["critical"]["items"][0]["status"] == "NOT_ASSESSED" and b3["status"] == "provisional" and any("Essential" in x for x in b3["status_reasons"])
    solo = dict(full_evals(r, 85)); solo["security"] = dict(solo["security"], score=30); no_gate = dict(solo, security=dict(solo["security"], score=85))
    drop = S.compute(r, no_gate)["overall"] - S.compute(r, solo)["overall"]; assert drop == round(S.compute(r, no_gate)["overall"] - S.compute(r, solo)["overall"]) and S.compute(r, solo)["overall"] > 70   # only the criterion's own weight moves the score: no arbitrary cap


def test_disputed_criteria_are_excluded_and_force_review():
    r = R.freeze(R.build("visa")); ev = full_evals(r, 75); ev["answer_consistency"] = {"state": "disputed", "score": None, "disagreement": {"a": 85, "b": 30}}
    b = S.compute(r, ev); assert b["status"] == "provisional" and b["disputed"] == ["answer_consistency"] and b["critical"]["items"][0]["status"] == "NOT_ASSESSED" and any("human review" in x for x in b["status_reasons"])


def test_the_model_cannot_supply_the_overall_or_bad_scores():
    r = R.freeze(R.build("employment")); ev = full_evals(r, 60); ev["role_knowledge"]["score"] = True; ev["role_depth"]["score"] = "high"
    b = S.compute(r, ev); st = {c["id"]: c["state"] for d in b["dimensions"] for c in d["criteria"]}
    assert st["role_knowledge"] == "insufficient_evidence" and st["role_depth"] == "insufficient_evidence" and b["overall"] == 60
    hi = full_evals(r, 150); assert S.compute(r, hi)["overall"] == 100                                          # clamped, never above the scale
    with pytest.raises(ValueError): S.compute({"dimensions": []}, {})


def test_the_only_deduction_is_the_documented_one_and_it_is_shown():
    r = R.freeze(R.build("employment")); pol = {"items": [{"points": 5, "claim": "x", "reason": "r"}], "total": 5, "skipped": []}
    b = S.compute(r, full_evals(r, 80), pol); assert b["overall"] == 75 and b["before_penalty"] == 80 and b["penalty"] == 5 and b["performance"]["adjustments"][0]["claim"] == "x"
    assert S.compute(r, full_evals(r, 80), 99)["overall"] == 80 and S.compute(r, {}, pol)["overall"] is None   # a bare number is not a policy; nothing to deduct from


def test_calculation_is_deterministic_and_rounding_is_consistent():
    r = R.freeze(R.build("startup")); ev = full_evals(r, 63)
    assert S.compute(r, ev)["overall"] == S.compute(r, dict(reversed(list(ev.items()))))["overall"] == 63 and S.round_half_up(62.5) == 63 and S.round_half_up(62.49) == 62 and S.band(74) == "Competent" and S.band(75) == "Strong"
    assert [S.band(x) for x in (95, 80, 65, 45, 25, 5)] == ["Exceptional", "Strong", "Competent", "Developing", "Weak", "Insufficient demonstrated performance"]


def test_category_scores_for_the_skills_memory():
    r = R.freeze(R.build("employment")); b = S.compute(r, full_evals(r, 70)); c = S.category_scores(b); assert c["technical"] == 70 and c["communication"] == 70 and c["system_design"] is None


# ---------------------------------------------------------------- evidence checks
def turns():
    return [SimpleNamespace(id=1, role="interviewer", text="Why Kafka?", topic="x"), SimpleNamespace(id=2, role="candidate", text=QUOTE_TURN + ".", topic=""), SimpleNamespace(id=3, role="interviewer", text="And testing?", topic="x"),
            SimpleNamespace(id=4, role="candidate", text="Garbled words from the recogniser", topic="")]


def raw_for(r, rows): return {"criteria": rows}


def one(cid, score, quote, tid=2, **k): return dict({"id": cid, "state": "assessed", "score": score, "evidence": [{"turn_id": tid, "quote": quote, "type": "explanation"}], "confidence": "high"}, **k)


def test_quotations_are_verified_against_the_real_transcript():
    r = R.build("employment"); tr = G.Transcript(turns(), lambda t: t.id != 4)
    ev = G.clean_pass(raw_for(r, [one("role_knowledge", 80, "chose Kafka over SQS after we measured the latency"), one("role_depth", 85, "I led forty engineers at a bank"), one("role_tools", 70, "Garbled words from the recogniser", tid=4),
                                  one("role_standards", 75, "chose kafka over sqs", tid=99), one("clarity", 150, "I designed the queue myself"), {"id": "explanation", "state": "not_assessed", "score": 0}]), r, tr)
    assert ev["role_knowledge"]["state"] == "assessed" and ev["role_knowledge"]["evidence"][0]["question_id"] == 1 and ev["role_knowledge"]["evidence"][0]["turn_id"] == 2
    assert ev["role_depth"]["state"] == "insufficient_evidence" and ev["role_depth"]["score"] is None and ev["role_depth"]["confidence"] == "" and any("could not be found" in n for n in ev["role_depth"]["notes"])   # fabricated: dropped with its score
    assert ev["role_tools"]["state"] == "insufficient_evidence"                                                  # an unreliably transcribed turn is not evidence
    assert ev["role_standards"]["state"] == "assessed" and ev["role_standards"]["evidence"][0]["turn_id"] == 2   # wrong turn id, but exactly one turn contains it
    assert ev["clarity"]["state"] == "insufficient_evidence"                                                      # a score outside 0 to 100 is invalid
    assert ev["explanation"]["state"] == "not_assessed" and ev["explanation"]["score"] is None and ev["responsiveness"]["state"] == "not_assessed"   # not tested is never zero


def test_a_score_without_a_quotation_is_dropped_and_malformed_output_is_safe():
    r = R.build("employment"); tr = G.Transcript(turns(), lambda t: True)
    ev = G.clean_pass({"criteria": [{"id": "role_knowledge", "state": "assessed", "score": 90, "evidence": []}]}, r, tr); assert ev["role_knowledge"]["state"] == "insufficient_evidence"
    for junk in (None, "x", [], {"criteria": "no"}, {"criteria": [1, None, "a"]}):
        out = G.clean_pass(junk, r, tr); assert all(v["state"] == "not_assessed" for v in out.values())


def test_one_quotation_is_never_double_counted_inside_a_dimension():
    r = R.build("employment"); tr = G.Transcript(turns(), lambda t: True); q = "I designed the queue myself and chose Kafka over SQS"
    ev = G.dedupe_evidence(r, G.clean_pass(raw_for(r, [one("role_knowledge", 90, q), one("role_depth", 80, q), one("clarity", 70, q), one("accountability", 60, q)]), r, tr))
    states = {k: v["state"] for k, v in ev.items() if k in ("role_knowledge", "role_depth", "clarity", "accountability")}
    assert states["role_knowledge"] == "assessed" and states["role_depth"] == "insufficient_evidence"               # same dimension: the second use is not counted
    assert states["clarity"] == "assessed" and states["accountability"] == "insufficient_evidence"                  # across dimensions: at most two uses


def test_comparison_agreement_conflict_and_tiebreak():
    r = R.build("employment"); tr = G.Transcript(turns(), lambda t: True); q = "I designed the queue myself"; q2 = "chose Kafka over SQS after we measured"
    a = G.clean_pass(raw_for(r, [one("role_knowledge", 80, q), one("role_depth", 85, q2), one("role_tools", 70, q)]), r, tr); b = G.clean_pass(raw_for(r, [one("role_knowledge", 74, q2), one("role_depth", 40, q), {"id": "role_tools", "state": "not_assessed"}]), r, tr)
    agreed, conflicts, st = G.compare(a, b)
    assert agreed["role_knowledge"]["score"] == 77 and "role_depth" in conflicts and conflicts["role_depth"]["difference"] == 45 and agreed["role_tools"]["confidence"] == "medium" and st["compared"] == 2 and st["agreement"] == 0.5
    third = G.clean_pass(raw_for(r, [one("role_depth", 50, q2)]), r, tr); res = G.resolve(conflicts, third, a, b); assert res["role_depth"]["state"] == "assessed" and res["role_depth"]["score"] == 50   # median of 85, 40, 50
    far = G.clean_pass(raw_for(r, [one("role_depth", 5, q2)]), r, tr); far = G.resolve(conflicts, far, a, b); assert far["role_depth"]["state"] == "disputed" and far["role_depth"]["score"] is None   # never a blind average
    assert G.resolve(conflicts, None, a, b)["role_depth"]["state"] == "disputed"


def test_second_pass_policy(settings):
    ev = {"x": {"state": "assessed", "score": 70}}
    settings.EVAL_INDEPENDENT = "never"; assert not G.needs_second_pass("visa", ev)
    settings.EVAL_INDEPENDENT = "always"; assert G.needs_second_pass("employment", ev)
    settings.EVAL_INDEPENDENT = "auto"; assert G.needs_second_pass("visa", ev) and not G.needs_second_pass("employment", ev) and G.needs_second_pass("employment", {"x": {"state": "assessed", "score": 93}})


def test_independent_passes_use_separate_calls_and_failures_are_recorded(monkeypatch, settings):
    settings.EVAL_INDEPENDENT = "always"; r = R.freeze(R.build("employment")); tr = G.Transcript(turns(), lambda t: True); q = "I designed the queue myself"; seen = []
    first = raw_for(r, [one("role_knowledge", 80, q)])
    monkeypatch.setattr(G, "_call", lambda prompt, *a, **k: seen.append(prompt) or raw_for(r, [one("role_knowledge", 78, q)]))
    ev, rev = G.run_independent(r, "employment", tr, "[turn 2] CANDIDATE: " + QUOTE_TURN, "", first, 1)
    assert rev["passes"] == 2 and len(seen) == 1 and "INDEPENDENT SECOND ASSESSMENT" in seen[0] and "80" not in seen[0].split("TRANSCRIPT")[1][:5] and ev["role_knowledge"]["score"] == 79
    def boom(*a, **k): raise RuntimeError("provider down")
    monkeypatch.setattr(G, "_call", boom); ev, rev = G.run_independent(r, "employment", tr, "t", "", first, 1)
    assert rev["passes"] == 1 and rev["second_pass_failed"] and rev["errors"] and ev["role_knowledge"]["score"] == 80 and rev["needs_human_review"] is False


# ---------------------------------------------------------------- planning
def test_planner_maps_dimensions_to_stages_and_names_untested_criteria():
    r = R.build("employment", "Backend Engineer"); stages = [{"key": "panel", "label": "Panel"}, {"key": "technical_task", "label": "Technical task"}, {"key": "system_design", "label": "System design"}]
    pm = R.plan_map(r, stages); assert "Technical task" in pm["dimensions"]["technical_competence"] and "System design" in pm["dimensions"]["problem_solving"] and pm["dimensions"]["professionalism"] == ["Panel"]
    only = R.plan_map(r, [{"key": "rapid_fire", "label": "Rapid"}]); assert "security" not in only["unplanned"] and "practical_implementation" in only["unplanned"]
    left = R.untested(r, {"api_design"}); assert left[0]["id"] == "security" and left[0]["critical"] and all(x["id"] != "api_design" for x in left) and len(left) == 6
    rows = R.competency_rows(r); assert [x["key"] for x in rows] == [d["key"] for d in r["dimensions"]] and rows[0]["criteria"][0]["id"]
    assert R.methods_available(stages) >= {"technical", "practical", "system_design", "behavioural"}


def test_fairness_rules_travel_with_every_rubric_and_vision_never_reaches_the_score():
    r = R.build("visa"); text = " ".join(r["fairness"]).lower()
    for w in ("accent", "nationality", "gender", "facial", "camera", "background", "disability", "nervous"): assert w in text
    assert "never predicts visa approval" in r["disclaimer"]
    import inspect, pathlib, re; from core.services import agents; root = pathlib.Path(__file__).resolve().parent.parent
    for f in ("scoring.py", "grading.py"): assert not re.search(r"\bvision\b|\bEnvEvent\b", (root / "core/services" / f).read_text(), re.I)
    assert not re.search(r"\bvision\b|\.vision\b|EnvEvent|EnvSummary", inspect.getsource(agents.evaluate))      # camera, facial and room observations never enter the evaluation
