"""The live panel as ONE interview: coverage one by one, memory of what is settled, and a clean record. Pure logic, no Django needed."""
import importlib.util, pathlib
spec = importlib.util.spec_from_file_location("panelflow", pathlib.Path(__file__).resolve().parents[1] / "core" / "services" / "panelflow.py")
pf = importlib.util.module_from_spec(spec); spec.loader.exec_module(pf)

ANS = "We ran a survey of one hundred and twenty students and most of them said they would pay for it"
DIMS = {"traction": {"criteria": ["sample size", "real users", "revenue"]}, "risk": {"criteria": ["biggest risk", "mitigation"]}, "market": {"criteria": ["market size"]}}
NAMES = {1: "Victoria", 2: "Peter", 3: "Tom"}

def agenda():
    return [{"owner": 1, "area": "Traction", "competency": "traction", "goal": "g", "tries": 0, "done": False},
            {"owner": 2, "area": "Risk", "competency": "risk", "goal": "g", "tries": 0, "done": False},
            {"owner": 3, "area": "Market", "competency": "market", "goal": "g", "tries": 0, "done": False}]

def test_leaked_model_narration_is_recognised_and_real_speech_is_not():
    for t in ("I am silent and yield the floor.", "The user requested that I close the interview based on the system prompt. I delivered the closing remark and called the `end_interview` tool", "No further action is required."):
        assert pf.is_leak(t), t
    for t in ("Thank you for your time today. Our team will review your pitch.", "I'm Peter, Finance Director.", "How exactly do you calculate your customer acquisition cost?"):
        assert not pf.is_leak(t), t

def test_the_name_the_candidate_asks_for_is_found_and_greetings_are_not_names():
    assert pf.stated_name(["Do you know my name?", "I want all of you to address me as Mike. Yeah, Mike."]) == "Mike"
    assert pf.stated_name(["my name is Amaka and I am building Orbit"]) == "Amaka"
    assert pf.stated_name(["I'm not going to answer that", "I'm ready", "I am building a product"]) == ""
    assert pf.stated_name(["call me Mike", "actually please call me Michael"]) == "Michael"

def test_a_greeting_is_not_an_answer_but_a_refusal_is():
    assert not pf.counts_as_answer("Do you know my name?") and not pf.counts_as_answer("")
    assert pf.counts_as_answer(ANS) and pf.counts_as_answer("I'm not going to answer that question. I think that's something really private for our business.")
    assert pf.declined("I'm not going to answer that question.") and not pf.declined(ANS)

def test_every_area_is_tested_in_order_one_by_one():
    ag = agenda(); prog = {}
    out = pf.coordinate(ag, prog, [], 0, 1800, DIMS, NAMES)
    assert out["index"] == 1 and out["owner"] == 1 and "sample size" in out["focus"] and "area 1 of 3" in out["focus"]
    answers = []; order = []
    for _ in range(40):
        answers.append(ANS); out = pf.coordinate(ag, prog, answers, len(answers) * 40, 1800, DIMS, NAMES)
        if not out["all_done"]: order.append(out["index"])
        if out["all_done"]: break
    assert out["all_done"] and all(a["done"] for a in ag) and all(a["outcome"] == "covered" for a in ag)
    assert order == sorted(order), "areas run in agenda order, never jumping back"

def test_a_refusal_closes_the_area_and_the_panel_moves_on_instead_of_asking_again():
    ag = agenda(); prog = {}; pf.coordinate(ag, prog, [], 0, 1800, DIMS, NAMES)
    out = pf.coordinate(ag, prog, ["I'm not going to answer that question, it is private."], 60, 1800, DIMS, NAMES)
    assert ag[0]["outcome"] == "declined" and out["index"] == 2 and out["owner"] == 2

def test_the_answer_to_the_previous_areas_last_question_is_not_counted_for_the_next_area():
    ag = agenda(); prog = {}; pf.coordinate(ag, prog, [], 0, 1800, DIMS, NAMES)
    a = [ANS] * 3; pf.coordinate(ag, prog, a, 200, 1800, DIMS, NAMES)   # area 1 finishes (3 answers needed with plenty of time)
    assert ag[0]["done"] and ag[1]["tries"] == 0
    a.append(ANS); pf.coordinate(ag, prog, a, 240, 1800, DIMS, NAMES)   # the interviewer's follow-up on area 1 is answered: still area 1
    assert ag[1]["tries"] == 0
    a.append(ANS); pf.coordinate(ag, prog, a, 280, 1800, DIMS, NAMES)
    assert ag[1]["tries"] == 1

def test_when_time_is_short_every_area_still_gets_a_question_and_the_floor_holder_asks_them():
    ag = agenda(); prog = {}
    out = pf.coordinate(ag, prog, [], 170, 300, DIMS, NAMES, floor_id=2)   # 130 s left, 3 areas
    assert out["mode"] == "sweep" and out["owner"] == 2 and "ONE sharp question" in out["focus"]
    answers = [ANS]; out = pf.coordinate(ag, prog, answers, 200, 300, DIMS, NAMES, floor_id=2)
    assert ag[0]["done"] and ag[0]["tries"] == 1

def test_one_stubborn_area_cannot_use_all_the_time():
    ag = agenda(); prog = {}; pf.coordinate(ag, prog, [], 0, 900, DIMS, NAMES)
    pf.coordinate(ag, prog, ["short"], 5, 900, DIMS, NAMES); ag[0]["tries"] = 1
    out = pf.coordinate(ag, prog, ["short"], 600, 900, DIMS, NAMES)
    assert ag[0]["outcome"] == "out_of_time" and out["index"] == 2

def test_what_is_settled_is_handed_to_every_interviewer_who_takes_the_floor():
    ag = agenda(); ag[0]["done"] = True
    t = pf.facts_text("Mike", ag, True, ["Traction"])
    assert "called Mike" in t and "Never ask for their name again" in t and "Never ask them to introduce themselves" in t and "Traction" in t and "Nobody has left" in t
    assert "has not been given yet" in pf.facts_text("", ag, False)
