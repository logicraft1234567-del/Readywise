"""Scoring integrity: identity resolution, research evidence, penalties, role weights, transcript quality, duplicate questions.
Pure Python (no Django, network or AI). Run: python -m pytest tests/test_integrity.py --noconftest -c /dev/null"""
import sys, os; sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import date
from core.services import identity as ident, findings as fnd, scoring, transcript as tsq, questions as qq

# --- the Orbit case: a hackathon project named like a commercial company ---
def orbit(**kw):
    d = {"Project name": "Orbit", "What it does": "Turns uploaded study notes into interactive lessons for students with an AI pipeline", "Hackathon": "Local Hackathon"}; d.update(kw)
    return ident.build_profile(name="Orbit", kind="hackathon", details=d, candidate_name="Ada Obi")
SRC_OTHER = {"url": "https://orbit.love/about-us", "title": "About Orbit", "entity": "Orbit (community analytics company)", "domain": "orbit.love", "founders": ["Patrick Woods", "Josh Dzielak"],
             "description": "Orbit is a community growth platform for developer relations teams", "type": "commercial_company", "pricing": "$10 per workspace"}

def test_name_alone_never_verifies_or_matches():
    p = orbit(); assert p["status"] == ident.UNVERIFIED and "domain" not in p["signals"]
    m = ident.match_source(p, SRC_OTHER); assert m["verdict"] != ident.SAME
    assert ident.match_source(ident.build_profile(name="Orbit", kind="employment", company="Orbit"), {"url": "https://orbit.love", "title": "Orbit"})["verdict"] == ident.UNKNOWN

def test_verified_identity_needs_a_hard_signal_and_a_second_one():
    p = orbit(Website="https://orbitlearn.app", Repository="https://github.com/ada/orbit")
    assert p["status"] == ident.VERIFIED and "domain" in p["signals"]
    assert ident.match_source(p, {"url": "https://orbitlearn.app/pricing", "title": "Pricing"})["verdict"] == ident.SAME
    assert ident.match_source(p, SRC_OTHER)["verdict"] == ident.DIFFERENT      # another domain, other founders

def test_shared_hosts_do_not_identify():
    p = orbit(Repo="https://github.com/ada/orbit")
    assert ident.match_source(p, {"url": "https://github.com/someoneelse/orbit", "title": "orbit"})["verdict"] != ident.SAME
    assert ident.match_source(p, {"url": "https://github.com/ada/orbit/blob/main/README.md", "title": "readme"})["same"] == ["repository"]

def test_founder_claim_is_never_challenged_without_verified_same_entity():
    p = orbit(); m = ident.match_source(p, SRC_OTHER)
    ok, why = ident.ownership_challengeable(p, "founder", m, SRC_OTHER["founders"], "Ada Obi"); assert not ok and "unverified" in why
    pv = orbit(Website="https://orbitlearn.app", Repository="https://github.com/ada/orbit")
    same = ident.match_source(pv, {"url": "https://orbitlearn.app/about", "title": "About", "founders": ["Chidi Eze"]})
    assert ident.ownership_challengeable(pv, "founder", same, ["Chidi Eze"], "Ada Obi")[0] is True
    assert ident.ownership_challengeable(pv, "founder", same, ["Ada Obi", "Chidi Eze"], "Ada Obi")[0] is False   # she is listed
    assert "role" in ident.clarification_question(p, "I am the founder").lower()

def test_roles_are_parsed():
    assert ident.role_claim("I am the founder of Orbit") == "founder" and ident.role_claim("I'm a co-founder") == "co_founder"
    assert ident.role_claim("I built everything myself") == "project_creator"

# --- research findings ---
def test_other_companys_pricing_is_wrong_entity_not_false():
    f = fnd.classify("The cost per user is $10 for token usage", "wrong", dict(SRC_OTHER, unit="per_workspace"), orbit(), truth="Orbit charges $10 per workspace")
    assert f["classification"] in (fnd.WRONG_ENTITY, fnd.UNVERIFIED, fnd.PARTIALLY_VERIFIED) and not f["penalty_eligible"]
    assert fnd.penalty_policy([f])["total"] == 0

def test_founder_claim_against_other_company_is_wrong_entity_and_free():
    f = fnd.classify("I am the founder of Orbit", "wrong", SRC_OTHER, orbit(), truth="Founders are Patrick Woods and Josh Dzielak")
    assert f["classification"] == fnd.WRONG_ENTITY and fnd.penalty_policy([f])["total"] == 0

def test_estimates_are_never_false():
    f = fnd.classify("Our token cost is around $10 per user per month", "wrong", {"url": "https://x.com/p", "title": "Pricing", "date": "2026"}, ident.build_profile(name="X", kind="pitch"), truth="$0.40")
    assert f["classification"] == fnd.UNVERIFIED and f["needs_assumptions"] and fnd.penalty_policy([f])["total"] == 0

def test_unit_mismatch_is_not_a_contradiction():
    assert fnd.units_conflict("per_user", "per_workspace") and not fnd.units_conflict("per_user", "per_user") and not fnd.units_conflict("", "per_user")
    assert fnd.financial_unit("$10 per user") == "per_user" and fnd.financial_unit("$10 per workspace") == "per_workspace"

def test_verified_false_public_fact_costs_points_once_and_is_explained():
    src = {"url": "https://www.who.int/x", "title": "WHO", "date": "2026-02-01"}
    f = fnd.classify("The Eiffel Tower is in Berlin", "wrong", src, ident.build_profile(name="Acme", kind="employment", company="Acme"), truth="It is in Paris")
    assert f["classification"] == fnd.VERIFIED_FALSE and f["penalty_eligible"]
    dup = dict(f, claim="the eiffel tower is in berlin")
    pol = fnd.penalty_policy([f, dup]); assert len(pol["items"]) == 1 and 1 <= pol["total"] <= fnd.MAX_TOTAL and pol["skipped"][0]["why"].startswith("the same statement")
    assert pol["items"][0]["source_url"] and pol["items"][0]["reason"]

def test_penalties_are_capped_and_proportional():
    p = ident.build_profile(name="Acme", kind="employment", company="Acme"); fs = []
    for i in range(8):
        fs.append(fnd.classify(f"I worked at company{i} for {i+3} years", "wrong", {"url": f"https://e.com/{i}", "title": "t", "date": "2026-01-01"}, p, truth=f"actually {i}"))
    assert fnd.penalty_policy(fs)["total"] <= fnd.MAX_TOTAL
    minor = fnd.classify("The library has 40 contributors", "wrong", {"url": "https://e.com/l", "title": "t", "date": "2026-01-01"}, p, truth="52")
    assert fnd.penalty_policy([minor])["total"] < fnd.penalty_policy([fs[0]])["total"]

def test_outdated_and_conflicting_and_legacy_never_penalise():
    p = ident.build_profile(name="Acme", kind="employment", company="Acme")
    old = fnd.classify("The price is $20 per user", "wrong", {"url": "https://e.com", "title": "t", "date": "2019"}, p, today=date(2026, 11, 28), truth="$15")
    conf = fnd.classify("Water boils at 90C at sea level", "conflicting", {"url": "https://e.com", "title": "t"}, p)
    assert old["classification"] == fnd.OUTDATED and conf["classification"] == fnd.CONFLICTING
    legacy = {"claim": "the earth is flat", "verdict": "wrong", "truth": "round", "source": "nasa"}
    assert fnd.migrate_legacy(legacy)["classification"] == fnd.UNVERIFIED and fnd.penalty_policy([old, conf, legacy])["total"] == 0

def test_orbit_report_end_to_end_scores_no_penalty():
    claims = [("I am the founder of Orbit", "wrong"), ("The cost per user is $10", "wrong"), ("Orbit's token cost is about $10 per user", "wrong"), ("Movie memory lasts years", "partial")]
    fs = [fnd.classify(c, v, SRC_OTHER, orbit(), truth="x") for c, v in claims]
    assert fnd.penalty_policy(fs)["total"] == 0 and fnd.summarise(fs)[fnd.VERIFIED_FALSE] == 0

# (scoring tests live in tests/test_scoring.py, tests/test_scoring_pipeline.py and tests/test_calibration.py)

# --- transcripts ---
def test_english_expected_vietnamese_or_german_is_unreliable():
    vi = "Tôi đã xây dựng một hệ thống cho phép học sinh tải lên ghi chú và nhận bài học tương tác"
    de = "Ich habe ein System gebaut, das die Notizen der Schüler hochlädt und daraus interaktive Lektionen macht"
    en = "I built a system that takes student notes and turns them into interactive lessons"
    assert not tsq.assess(vi, "English")["reliable"] and not tsq.assess(de, "English")["reliable"] and tsq.assess(en, "English")["reliable"]
    assert tsq.assess(de, "German")["reliable"]

def test_short_names_and_code_are_not_false_alarms():
    for t in ("Postgres and Redis", "Yes, about six years.", "I used FastAPI with a Postgres database and Celery workers for the queue"): assert tsq.assess(t, "English")["reliable"], t

def test_whisper_signals_flag_unreliable():
    w = {"language": "vietnamese", "segments": [{"avg_logprob": -1.4, "compression_ratio": 1.2}]}
    assert not tsq.assess("I built a pipeline for lessons from notes", "English", whisper=w)["reliable"]
    assert tsq.assess("I built a pipeline for lessons from notes", "English", whisper={"language": "english", "segments": [{"avg_logprob": -0.2, "compression_ratio": 1.4}]})["reliable"]
    assert not tsq.assess("thank you thank you thank you thank you thank you thank you", "English")["reliable"]

def test_language_is_explicit_never_guessed():
    assert tsq.iso_for("English") == "en" and tsq.iso_for("en-US") == "en" and tsq.iso_for("German") == "de" and tsq.iso_for("") == "en" and tsq.BCP47["English"] == "en-US"

def test_merge_and_duplicate_fragments():
    assert tsq.merge_fragments("I built the pipeline and", "and then I tested it") == "I built the pipeline and then I tested it"
    assert tsq.squash_repeats("We shipped it. We shipped it. Users liked it.") == "We shipped it. Users liked it."
    assert tsq.is_duplicate_turn("I built the pipeline and tested it", ["x", "I built the pipeline and tested it"]) and not tsq.is_duplicate_turn("ok", ["ok"])
    assert tsq.usable({}) and tsq.usable(None) and not tsq.usable({"reliable": False})

# --- questions ---
def test_repeated_questions_are_detected_and_new_ones_pass():
    asked = ["How did you calculate the cost per user for your pipeline?", "What happens when a student uploads a very large file?"]
    assert qq.is_duplicate("Can you walk me through how you calculated the per-user cost of the pipeline?", asked)
    assert not qq.is_duplicate("Who else worked on the project with you?", asked)
    assert qq.unique(["How did you calculate the cost per user for your pipeline?", "Who tested the lessons?"], asked) == "Who tested the lessons?"
    assert "ALREADY ASKED" in qq.already_covered_note(asked)

def test_clarification_asks_for_assumptions_instead_of_accusing():
    q = qq.clarification_for_claim(orbit(), "Our token cost is around $10 per user"); assert "assumption" in q.lower()
