"""Assessment profiles and the frozen rubric.

A RUBRIC is built once per interview, before the first question, from four things: the interview type (its profile of dimensions and default weights), the
role specialisation (which re-weights dimensions and swaps in role-specific criteria), the job description / published requirements (which raise the weight of
the criteria they name and mark the mandatory ones critical) and the candidate's expected level (which sets the proficiency every score is read against).
It is validated, then FROZEN on the session with a hash. Nothing the candidate says during the interview can change it.

Shape of a rubric (all numbers are integers):
    dimensions[]: key, label, meaning, weight (all dimensions add to exactly 100)
        criteria[]: id, name, description, weight (a dimension's criteria add to exactly 100), expected_level, instructions, positive[], weakness[],
                    anchors {90,75,60,40,20,0}, critical, methods[], jd ("mandatory" | "preferred" | "")
"""
import copy, hashlib, json, re
from datetime import datetime, timezone

RUBRIC_VERSION = "rw-rubric-2.0"
PROMPT_VERSION = "rw-eval-2.0"

BANDS = [(90, "Exceptional"), (75, "Strong"), (60, "Competent"), (40, "Developing"), (20, "Weak"), (0, "Insufficient demonstrated performance")]
LEVELS = ["entry", "junior", "mid", "senior", "expert"]
LEVEL_TEXT = {
    "entry": "an ENTRY-level candidate (student or beginner): sound basics, curiosity and reasoning count; expert depth is NOT expected",
    "junior": "a JUNIOR candidate: solid fundamentals and some applied experience; limited depth and independence are normal",
    "mid": "a MID-level professional: independent, applied, correct on common problems, aware of trade-offs",
    "senior": "a SENIOR professional: deep, independent, anticipates failure modes and trade-offs; basic knowledge alone is only Developing",
    "expert": "an EXPERT: sets direction, handles ambiguity and edge cases, teaches others; competence at mid level is only Competent",
}
METHODS = ("technical", "behavioural", "practical", "system_design", "business_case", "presentation", "role_play", "cross_examination", "oral_defence", "problem_solving")
STAGE_METHODS = {"panel": ("behavioural",), "behavioural": ("behavioural",), "role_skills": ("technical",), "technical_task": ("practical", "technical"), "written_task": ("practical",),
                 "system_design": ("system_design", "technical"), "case": ("business_case", "problem_solving"), "prioritisation": ("problem_solving",), "presentation": ("presentation",),
                 "rapid_fire": ("technical",), "cross_exam": ("cross_examination",), "roleplay": ("role_play", "behavioural"), "academic": ("problem_solving", "technical"), "oral_defence": ("oral_defence",)}
FAIRNESS = ["Score only job- or opportunity-relevant evidence from what the candidate said or submitted.",
            "Never lower a score for accent, nationality, ethnicity, gender, appearance, camera, background, nervousness or disability-related communication differences.",
            "Facial expression, emotion and vision observations are never evidence of honesty, intelligence or competence and never enter the score.",
            "A criterion the interview never tested is NOT_ASSESSED, not zero. Unreliable transcription is missing evidence, not poor performance."]


class RubricError(Exception):
    pass


def _c(row, default_w=10):
    """'id|Name|what good looks like|what weak looks like|weight[|critical]' -> a criterion template."""
    p = [x.strip() for x in row.split("|")]
    return {"id": p[0], "name": p[1], "good": p[2], "bad": p[3], "weight": int(p[4]) if len(p) > 4 and p[4] else default_w, "critical": len(p) > 5 and p[5] == "critical"}


def _cs(*rows): return [_c(r) for r in rows]


# ---------------------------------------------------------------- criteria library (keyed by dimension key; a dimension key means the same thing in every profile that uses it)
CRIT = {
 "technical_competence": _cs("role_knowledge|Core role knowledge|accurate, applied knowledge of the tools and concepts the role needs|recites terms without applying them|30", "role_depth|Depth and correctness|explains how and why, handles probing correctly|stays at surface level or makes errors|25",
                              "role_tools|Tools and methods|chooses and justifies fit-for-purpose tools and methods|names tools without reasons|25", "role_standards|Standards and best practice|knows professional standards and applies them|ignores or misstates standards|20"),
 "problem_solving": _cs("problem_identification|Problem identification|clarifies the real problem and constraints before solving|jumps to a solution without understanding the problem|20", "root_cause|Root-cause analysis|separates symptoms from causes with a method|guesses or treats symptoms|20",
                         "alternatives|Alternative solutions|compares more than one workable option|offers one option only|20", "logical_reasoning|Logical reasoning|steps follow and conclusions are supported|contradictions or leaps|20", "tradeoffs|Trade-off evaluation|states costs and benefits of the choice|no awareness of trade-offs|20"),
 "execution": _cs("practical_implementation|Practical implementation|describes concrete, real work with specifics and outcomes|vague or purely theoretical|35", "quality_standards|Quality of work|checks quality, handles edge cases|no quality checks|25",
                   "delivery|Delivery and follow-through|finishes, measures and learns from results|cannot show finished work|25", "debugging_recovery|Handling problems in practice|diagnoses and fixes real issues methodically|no method when things go wrong|15"),
 "communication": _cs("clarity|Clarity and structure|organised, direct, answers the question asked|rambling, evasive or off-topic|40", "explanation|Explaining complex ideas|adapts explanation to the listener|jargon without meaning or oversimplification|35", "responsiveness|Responsiveness|listens, answers follow-ups, admits gaps honestly|ignores the question or bluffs|25"),
 "judgment": _cs("risk_awareness|Risk awareness|names risks and mitigations|ignores consequences|35", "prioritisation|Prioritisation|ranks with clear reasoning|no basis for priorities|35", "decisions_uncertainty|Decisions under uncertainty|decides with stated assumptions|freezes or decides without reasons|30"),
 "professionalism": _cs("accountability|Accountability and ownership|owns outcomes and mistakes|blames others|35", "collaboration|Teamwork and collaboration|works constructively with others, takes feedback|dismissive of others|35", "conduct|Professional conduct|honest, respectful, reliable|unprofessional or evasive conduct|30"),
 "innovation": _cs("originality|Originality|ideas that are new in the relevant context|a copy of existing solutions|25", "differentiation|Differentiation|clear, specific difference from alternatives|cannot say what is different|25", "novel_application|Novel application|applies known methods in a new way that works|novelty without function|20",
                    "creative_problem_solving|Creative problem-solving|finds a non-obvious route to a real problem|only conventional answers|15", "idea_validation|Validation of ideas|tests the idea with users, data or experiments|untested assumptions only|15"),
 "technical_product": _cs("product_knowledge|Product and technology knowledge|exactly how the product works and why it was built that way|cannot explain how it works|40", "technical_feasibility|Technical feasibility|credible build plan, known limits|hand-waving about feasibility|30", "product_decisions|Product decisions|can justify choices and what was cut|no reasons for choices|30"),
 "execution_ownership": _cs("shipped_work|Things shipped end to end|built and shipped real things personally|only plans or others' work|35", "speed_initiative|Speed and initiative|acts with little guidance, iterates fast|waits for direction|25", "ownership_scope|Ownership and responsibility|owns results across functions|no clear personal contribution|25", "resourcefulness|Resourcefulness|achieves results with few resources|blocked by missing resources|15"),
 "market_business": _cs("customer_understanding|Customer and problem understanding|knows who the customer is and the real pain|vague customer|30", "market_size|Market understanding|credible sizing, competitors and timing|inflated or unsupported numbers|25", "business_model|Business model|knows how it earns, costs and margins|no revenue logic|30", "go_to_market|Go-to-market|realistic plan to reach customers|no acquisition plan|15"),
 "traction": _cs("user_evidence|User and customer evidence|real users, pilots or interviews with specifics|none or anecdotal|35", "metrics|Metrics and results|knows and defends its numbers|no numbers or numbers that do not add up|35", "validation_learning|Validation and learning|changed course on evidence|has not tested assumptions|30"),
 "technical_foundations": _cs("fundamentals|Fundamentals of the field|correct basics, applied to a simple problem|basic errors|40", "applied_basics|Applying the basics|uses the basics on a new example|knows definitions only|35", "tools_basics|Tools and methods|has used the standard tools in projects or study|no hands-on contact|25"),
 "learning_ability": _cs("learning_speed|Learning speed|gives an example of learning something hard quickly|no example of learning|30", "feedback|Taking feedback|changed work because of feedback|defensive about feedback|25", "curiosity|Curiosity and self-direction|explores beyond the requirement|only does what is assigned|25", "reflection|Reflection|says what went wrong and what changed|no self-awareness|20"),
 "motivation": _cs("specific_reasons|Specific reasons|concrete reasons for this opportunity|generic or flattering reasons|50", "research_effort|Preparation and understanding|knows what the opportunity involves|knows nothing of it|30", "commitment|Commitment|shows sustained effort toward this goal|no sustained effort|20"),
 "domain_knowledge": _cs("subject_grounding|Subject grounding|accurate knowledge of the academic or domain basics|major gaps in the basics|40", "domain_application|Applying knowledge|applies theory to a practical question|theory with no application|35", "domain_breadth|Breadth|connects topics within the field|isolated facts only|25"),
 "critical_thinking": _cs("argument_quality|Argument quality|claims backed by reasons and evidence|assertions without support|30", "questioning|Questioning assumptions|spots assumptions and weak points|accepts everything|25", "evaluating_evidence|Evaluating evidence|weighs the quality of sources and data|treats all evidence equally|25", "counterarguments|Handling counterarguments|engages with the strongest opposing view|ignores or dismisses it|20"),
 "learning_potential": _cs("growth_examples|Evidence of growth|shows development over time with examples|no trajectory|40", "adaptability|Adaptability|adapts to new contexts and tools|rigid|30", "self_awareness|Self-awareness|accurate view of strengths and gaps|no or inflated self-view|30"),
 "teamwork_professionalism": _cs("team_contribution|Team contribution|specific contribution to a shared result|cannot separate own role|40", "reliability|Reliability|keeps commitments, communicates early|misses commitments|30", "respect|Respect and openness|respectful, open to other views|dismissive|30"),
 "subject_knowledge": _cs("core_concepts|Core concepts|correct, precise understanding of the central concepts|errors in central concepts|35", "depth_precision|Depth and precision|accurate detail, correct terminology|loose or wrong detail|35", "breadth_connections|Connections|links concepts across the subject|isolated facts|30"),
 "academic_potential": _cs("independent_thinking|Independent thinking|original questions and own interpretations|repeats taught material|35", "intellectual_curiosity|Intellectual curiosity|pursues ideas beyond the syllabus|only curriculum|30", "study_readiness|Readiness for the programme|study habits and ability to work independently|unprepared for independent study|35"),
 "programme_fit": _cs("programme_knowledge|Knowledge of the programme|knows specifics of this programme and why it suits them|generic reasons|50", "goals_alignment|Goals alignment|goals fit what the programme offers|goals unrelated|50"),
 "maturity_integrity": _cs("academic_integrity|Academic integrity|honest about work, sources and help received|misrepresents work|50|critical", "maturity|Maturity and responsibility|handles setbacks and responsibility|blames others or avoids|50"),
 "academic_achievement": _cs("results_rigour|Academic results and rigour|accurate account of results and the effort behind them|inflated or vague|50", "intellectual_depth|Intellectual depth|can discuss their field in depth|surface only|50"),
 "impact": _cs("achievements|Achievements|specific achievements with their own role|vague claims|40", "measurable_impact|Measurable impact|results with numbers or beneficiaries|no evidence of effect|35", "initiative|Initiative|started or drove the work|only participated|25"),
 "leadership": _cs("influence|Influence and direction|rallied others toward a goal|no example of leading|40", "responsibility|Responsibility|took responsibility for others' outcomes|avoids responsibility|30", "developing_others|Developing others|helped others grow|no focus on others|30"),
 "purpose_goals": _cs("goal_clarity|Goal clarity|specific, realistic goals|vague ambitions|40", "plan_feasibility|Plan feasibility|concrete steps and timeline|no plan|35", "link_to_opportunity|Link to the opportunity|explains how this opportunity enables the goals|no link|25"),
 "community": _cs("service_record|Record of service|sustained contribution to others|none or one-off|40", "community_understanding|Understanding of needs|understands the community's actual needs|assumes needs|30", "giving_back|Plan to give back|credible plan to contribute|no plan|30"),
 "integrity_resilience": _cs("integrity|Integrity|honest about achievements and failures|exaggerates or evades|50|critical", "resilience|Resilience|recovered from a real setback and learned|no setback or no learning|50"),
 "purpose_of_travel": _cs("purpose_clarity|Clarity of purpose|a specific, plausible purpose for the trip|vague or shifting purpose|40", "purpose_detail|Detail of the plan|can describe what they will do and where|cannot give specifics|35", "purpose_fit|Fit with background|purpose fits their history and profile|purpose does not fit|25"),
 "consistency": _cs("answer_consistency|Consistency of answers|answers agree with each other|contradicts earlier answers|40|critical", "document_consistency|Consistency with documents|answers match the documents provided|conflicts with documents|35", "plausibility|Plausibility of details|details are specific and believable|implausible details|25"),
 "financial_arrangements": _cs("funding_source|Source of funds|clear, specific funding source|cannot say who pays|40", "cost_awareness|Cost awareness|knows the costs and how they are covered|unaware of costs|35", "financial_evidence|Financial evidence|can point to supporting documents|no supporting evidence|25"),
 "travel_plans": _cs("itinerary_knowledge|Knowledge of the plan|knows dates, places and duration|cannot give the basics|45", "return_ties|Plans after the trip|specific plans and commitments after the trip|no stated plans|30", "destination_understanding|Understanding of the destination|knows the programme or place concerned|knows nothing of it|25"),
 "subject_expertise": _cs("field_depth|Depth in the field|expert-level knowledge of the field|general knowledge only|40", "field_currency|Currency|knows current work in the field|outdated or none|30", "methods_rigour|Methods and rigour|sound methods and awareness of limits|weak methods|30"),
 "previous_impact": _cs("track_record|Track record|specific results delivered|vague track record|40", "impact_evidence|Evidence of impact|numbers, adoption or citations|no evidence|35", "own_contribution|Personal contribution|separates own work from the team's|cannot separate it|25"),
 "future_vision": _cs("vision_clarity|Clarity of vision|clear direction for the work|unclear direction|40", "vision_significance|Significance|explains why it matters|cannot say why it matters|30", "fit_to_fellowship|Fit with the fellowship|uses the fellowship period specifically|generic use|30"),
 "execution_feasibility": _cs("plan_realism|Realistic plan|milestones, resources and risks fit the period|unrealistic scope|50", "capability_to_deliver|Capability to deliver|has the skills and track record to deliver|no basis for delivery|50"),
 "collaboration_integrity": _cs("collaboration_record|Collaboration|worked well with others and credits them|takes all credit|50", "research_integrity|Integrity|honest about limits and sources|misrepresents work|50|critical"),
 "innovation_differentiation": _cs("novelty|Novelty|specific new element|nothing new|35", "differentiation_vs_alternatives|Differentiation|knows competitors and the specific difference|ignores competitors|35", "defensibility|Defensibility|reason it is hard to copy|none given|30"),
 "market": _cs("market_problem|Problem and customer|a specific customer with a real problem|generic customer|30", "market_sizing|Market sizing|bottom-up, credible sizing|top-down inflated numbers|30", "competitor_knowledge|Competitors|names real competitors accurately|says there are none|40"),
 "business_model": _cs("revenue_model|Revenue model|clear pricing and who pays|no revenue logic|35", "unit_economics|Unit economics|knows costs, margins, payback|no figures|35", "scaling_plan|Path to scale|credible growth path|no path|30"),
 "risk_judgment": _cs("risk_identification|Risk identification|names the real risks honestly|claims no risk|50", "risk_response|Mitigation|credible response to risk|no response|50"),
 "technical_implementation": _cs("architecture|Architecture and build|explains how it is built and why|cannot explain the build|30", "tech_stack_use|Technology choices|justifies the tools used|cannot justify them|25", "own_work|What the team built vs reused|clear about what is original and what is reused|claims reused work as own|25", "code_depth|Depth|explains key components in detail|surface only|20"),
 "innovation_originality": _cs("idea_originality|Originality of the idea|new angle on the problem|a copy of known tools|40", "technical_novelty|Technical novelty|new technical approach that works|nothing technically new|30", "creative_use|Creative use of tools|inventive use of available technology|conventional only|30"),
 "functionality": _cs("working_core|Working core solution|the core function works in the demo|the core function does not work|50|critical", "feature_completeness|Feature completeness|stated features really work|features are mocked or faked|30", "reliability_demo|Reliability|works repeatedly and handles inputs|fragile or scripted|20"),
 "problem_relevance": _cs("problem_fit|Problem relevance|real problem, real users|invented problem|50", "impact_potential|Impact potential|plausible effect if adopted|no plausible effect|50"),
 "execution_completeness": _cs("scope_delivery|Scope delivered|delivered what was promised|large gap between claim and result|50", "polish_readiness|Readiness|usable by others|unusable beyond the demo|50"),
 "technical_reasoning": _cs("design_reasoning|Design reasoning|explains why choices were made|no reasoning|50", "limits_known|Known limitations|states the limits honestly|claims no limits|50"),
 "demo_communication": _cs("demo_clarity|Demo clarity|clear story and walkthrough|confusing demo|60", "audience_fit|Audience fit|adjusts to the judges|ignores the audience|40"),
 "engineering_judgment": _cs("engineering_tradeoffs|Engineering trade-offs|time-boxed decisions with reasons|no trade-off awareness|50", "safety_security|Safety and security awareness|considers misuse, privacy, safety|none considered|50"),
 "practical_application": _cs("scenario_application|Scenario application|applies knowledge correctly to a realistic case|knows theory but cannot apply it|50", "procedure_correctness|Correct procedure|follows the correct procedure|wrong or unsafe procedure|30", "tool_use|Tool and method use|correct use of standard tools|misuse of tools|20"),
 "professional_judgment_safety": _cs("safety_awareness|Safety awareness|identifies hazards and safeguards|ignores hazards|50|critical", "ethics_standards|Professional standards and ethics|knows and follows professional standards|ignores standards|50"),
 "accuracy": _cs("precision|Precision and accuracy|exact figures, terms and steps|careless errors|100"),
}
# ---------------------------------------------------------------- profiles: key -> (label, weight, meaning)
def _d(*rows): return [(k, l, w, m) for k, l, w, m in rows]

PROFILES = {
 "employment": _d(("technical_competence", "Technical / role competence", 25, "can do what the role technically requires"), ("problem_solving", "Problem-solving", 20, "reasons through problems and decides between options"),
                  ("execution", "Practical execution", 20, "has actually done the work, to a good standard"), ("communication", "Communication", 15, "explains thinking clearly"),
                  ("judgment", "Judgment", 10, "sees risks, priorities and consequences"), ("professionalism", "Professionalism", 10, "accountable, collaborative, honest")),
 "startup": _d(("innovation", "Innovation", 15, "original ideas that are validated"), ("technical_product", "Technical and product knowledge", 15, "knows how the product works"), ("execution_ownership", "Execution and ownership", 20, "ships things and owns results"),
               ("market_business", "Business model and market understanding", 15, "knows customers, market and how it earns"), ("traction", "Traction and validation", 15, "real evidence it works"),
               ("problem_solving", "Problem-solving", 10, "reasons through problems"), ("judgment", "Judgment", 5, "decides well under uncertainty"), ("communication", "Communication", 5, "explains clearly")),
 "internship": _d(("technical_foundations", "Technical foundations", 15, "has the basics"), ("learning_ability", "Learning ability", 25, "learns quickly and takes feedback"), ("problem_solving", "Problem-solving", 15, "reasons through problems"),
                  ("execution", "Practical execution", 15, "has done real work in projects or study"), ("communication", "Communication", 10, "explains clearly"), ("motivation", "Motivation", 10, "genuine reasons for this internship"), ("professionalism", "Professionalism", 10, "reliable and open to feedback")),
 "graduate": _d(("domain_knowledge", "Academic and domain knowledge", 15, "knows the domain basics"), ("critical_thinking", "Critical thinking", 20, "reasons from evidence"), ("problem_solving", "Problem-solving", 20, "reasons through problems"),
                ("learning_potential", "Learning potential", 15, "will grow quickly"), ("communication", "Communication", 10, "explains clearly"), ("motivation", "Motivation", 10, "genuine reasons for this programme"), ("teamwork_professionalism", "Teamwork and professionalism", 10, "works well with others")),
 "admission": _d(("subject_knowledge", "Subject knowledge", 25, "understands the subject"), ("critical_thinking", "Critical thinking", 20, "reasons from evidence"), ("academic_potential", "Academic potential", 20, "can do independent study"),
                 ("programme_fit", "Programme fit", 15, "fits this programme"), ("communication", "Communication", 10, "explains clearly"), ("maturity_integrity", "Maturity and academic integrity", 10, "honest and responsible")),
 "scholarship": _d(("academic_achievement", "Academic achievement", 15, "results and rigour"), ("impact", "Impact and achievements", 20, "what they achieved and its effect"), ("leadership", "Leadership", 15, "leads others"),
                   ("purpose_goals", "Purpose and future goals", 15, "clear goals and plan"), ("community", "Community contribution", 15, "contribution to others"), ("communication", "Communication", 10, "explains clearly"), ("integrity_resilience", "Integrity and resilience", 10, "honest and resilient")),
 "visa": _d(("purpose_of_travel", "Purpose of travel", 25, "clear and plausible purpose"), ("consistency", "Consistency of information", 25, "answers and documents agree"), ("financial_arrangements", "Financial arrangements", 20, "credible funding"),
            ("travel_plans", "Understanding of travel plans", 15, "knows the plan"), ("communication", "Clear communication", 15, "answers directly")),
 "fellowship": _d(("subject_expertise", "Subject expertise", 20, "depth in the field"), ("innovation", "Innovation", 15, "original work"), ("previous_impact", "Previous impact", 20, "delivered results"), ("future_vision", "Future vision", 15, "direction for the work"),
                  ("execution_feasibility", "Execution and feasibility", 10, "can deliver the plan"), ("communication", "Communication", 10, "explains clearly"), ("collaboration_integrity", "Collaboration and integrity", 10, "honest and collaborative")),
 "pitch": _d(("innovation_differentiation", "Innovation and differentiation", 20, "what is new and different"), ("market", "Market understanding", 15, "customers, market, competitors"), ("traction", "Traction and validation", 15, "evidence it works"),
             ("business_model", "Business model", 15, "how it earns"), ("technical_product", "Technical and product understanding", 10, "knows the product"), ("communication", "Communication", 10, "tells the story clearly"),
             ("risk_judgment", "Risk and judgment", 10, "honest about risk"), ("execution", "Execution", 5, "has built and delivered")),
 "hackathon": _d(("technical_implementation", "Technical implementation", 25, "how it is built"), ("innovation_originality", "Innovation and originality", 20, "originality"), ("functionality", "Functionality", 20, "what really works"),
                 ("problem_relevance", "Problem relevance and impact", 10, "real problem and impact"), ("execution_completeness", "Execution and completeness", 10, "delivered scope"), ("technical_reasoning", "Technical reasoning", 5, "why choices were made"),
                 ("demo_communication", "Demonstration and communication", 5, "clear demo"), ("engineering_judgment", "Engineering judgment", 5, "sound trade-offs and safety")),
 "certification": _d(("subject_knowledge", "Subject knowledge", 40, "correct knowledge of the material"), ("practical_application", "Practical application", 30, "applies it correctly"), ("problem_solving", "Problem-solving", 15, "reasons through new cases"),
                     ("professional_judgment_safety", "Professional judgment and safety", 10, "safe, professional choices"), ("accuracy", "Accuracy", 5, "precision")),
}
# dimension -> assessment methods that can test it (used by the planner)
DIM_METHODS = {"technical_competence": ("technical", "practical", "system_design"), "problem_solving": ("problem_solving", "business_case", "system_design", "technical"), "execution": ("practical", "behavioural", "cross_examination"),
               "communication": ("behavioural", "presentation", "role_play", "technical"), "judgment": ("business_case", "role_play", "behavioural", "problem_solving"), "professionalism": ("behavioural", "role_play", "cross_examination"),
               "innovation": ("presentation", "oral_defence", "business_case", "technical"), "technical_product": ("technical", "presentation", "oral_defence"), "execution_ownership": ("behavioural", "practical", "cross_examination"),
               "market_business": ("business_case", "presentation", "cross_examination"), "traction": ("cross_examination", "presentation", "oral_defence"), "technical_foundations": ("technical", "problem_solving"),
               "learning_ability": ("behavioural", "problem_solving"), "motivation": ("behavioural", "oral_defence"), "domain_knowledge": ("technical", "problem_solving"), "critical_thinking": ("problem_solving", "oral_defence", "cross_examination"),
               "learning_potential": ("behavioural", "problem_solving"), "teamwork_professionalism": ("behavioural", "role_play"), "subject_knowledge": ("technical", "problem_solving", "oral_defence"), "academic_potential": ("problem_solving", "oral_defence", "behavioural"),
               "programme_fit": ("behavioural", "oral_defence"), "maturity_integrity": ("behavioural", "cross_examination", "oral_defence"), "academic_achievement": ("behavioural", "oral_defence"), "impact": ("behavioural", "cross_examination", "oral_defence"),
               "leadership": ("behavioural", "role_play"), "purpose_goals": ("behavioural", "oral_defence"), "community": ("behavioural", "oral_defence"), "integrity_resilience": ("behavioural", "cross_examination"),
               "purpose_of_travel": ("behavioural", "cross_examination"), "consistency": ("cross_examination", "behavioural"), "financial_arrangements": ("cross_examination", "behavioural"), "travel_plans": ("behavioural", "cross_examination"),
               "subject_expertise": ("technical", "oral_defence", "problem_solving"), "previous_impact": ("behavioural", "cross_examination", "oral_defence"), "future_vision": ("presentation", "oral_defence"), "execution_feasibility": ("oral_defence", "business_case"),
               "collaboration_integrity": ("behavioural", "cross_examination"), "innovation_differentiation": ("presentation", "cross_examination", "oral_defence"), "market": ("business_case", "cross_examination", "presentation"), "business_model": ("business_case", "cross_examination"),
               "risk_judgment": ("cross_examination", "business_case"), "technical_implementation": ("technical", "presentation", "oral_defence"), "innovation_originality": ("presentation", "oral_defence"), "functionality": ("practical", "presentation"),
               "problem_relevance": ("presentation", "business_case"), "execution_completeness": ("practical", "presentation"), "technical_reasoning": ("technical", "oral_defence"), "demo_communication": ("presentation",), "engineering_judgment": ("technical", "oral_defence"),
               "practical_application": ("practical", "problem_solving", "technical"), "professional_judgment_safety": ("problem_solving", "business_case", "technical"), "accuracy": ("technical", "practical")}

# ---------------------------------------------------------------- role specialisations
# (id, label, regex on position + title, {dimension: multiplier}, {dimension: [criteria]} replacing that dimension's criteria, [critical criterion ids], {new dimension: weight} taken proportionally from the rest)
def _role(id_, label, rx, mult=None, crit=None, critical=(), add=None): return dict(id=id_, label=label, rx=re.compile(rx, re.I), mult=mult or {}, crit=crit or {}, critical=list(critical), add=add or {})

ROLES = {
 "employment": [
  _role("backend_engineer", "Backend Engineer", r"back-?end|server[- ]side|api developer|python developer|java developer|golang|node\.?js (engineer|developer)", {"technical_competence": 1.25, "problem_solving": 1.1, "communication": 0.8},
        {"technical_competence": _cs("system_architecture|System architecture|designs components, boundaries and data flow that fit the requirements|boxes-and-arrows with no reasons|18", "api_design|API design|resource modelling, versioning, idempotency, error contracts|inconsistent or unsafe interfaces|15",
                                      "database_design|Database design|schema, indexing, transactions, migrations chosen with reasons|no understanding of data modelling|15", "security|Security|authentication, authorisation, input validation, secrets, common attacks|no awareness of basic security|20|critical",
                                      "performance_scalability|Performance and scalability|finds bottlenecks, caching, concurrency, capacity|guesses or ignores load|12", "error_handling|Error handling|failure modes, retries, timeouts, observability|assumes the happy path|10", "testing|Testing|unit, integration and contract testing with intent|no testing practice|10"),
         "problem_solving": _cs("problem_identification|Problem identification|clarifies symptoms, scope and constraints|jumps to fixes|20", "root_cause|Root-cause analysis|isolates the cause with measurements|guesses|25", "alternatives|Alternative solutions|compares options|one option|20", "logical_reasoning|Logical reasoning|steps are sound|leaps|15", "tradeoffs|Trade-off evaluation|latency vs consistency vs cost with reasons|no trade-offs|20"),
         "execution": _cs("practical_implementation|Practical implementation|has built and run real services|only tutorials|30", "code_quality|Code quality|readability, structure, review habits|no quality practice|20", "testing_strategy|Testing strategy|what to test at which level|no strategy|20", "debugging|Debugging|methodical, uses logs and metrics|trial and error|15", "deployment_understanding|Deployment understanding|CI/CD, config, rollbacks, monitoring|never deployed|15")}, ["security"]),
  _role("frontend_engineer", "Frontend Engineer", r"front-?end|ui developer|react developer|web developer|vue|angular", {"technical_competence": 1.2, "execution": 1.15, "communication": 0.95},
        {"technical_competence": _cs("web_fundamentals|Web fundamentals|HTML, CSS, JavaScript semantics and the browser model|framework use without fundamentals|25", "state_architecture|State and component architecture|structures state, data flow and components with reasons|tangled state|20",
                                      "accessibility|Accessibility|semantics, keyboard, contrast, ARIA used correctly|not considered|20|critical", "frontend_performance|Performance|rendering cost, bundles, loading strategy|no performance awareness|15", "frontend_security|Client security|XSS, CSRF, token handling|no awareness|10", "browser_testing|Testing|component and end-to-end tests|no testing|10")}, ["accessibility"]),
  _role("fullstack_developer", "Full-Stack Developer", r"full[- ]?stack", {"technical_competence": 1.2, "execution": 1.1},
        {"technical_competence": _cs("frontend_competence|Frontend competence|builds and structures UI correctly|weak UI knowledge|20", "backend_competence|Backend competence|designs APIs and services correctly|weak server knowledge|20", "data_modelling|Data modelling|schema and queries chosen with reasons|no data modelling|15", "security|Security|authentication, authorisation, input validation|no basic security|20|critical", "integration|Integration and deployment|connects and ships the whole stack|cannot ship end to end|15", "testing|Testing|tests across layers|no testing|10")}, ["security"]),
  _role("data_scientist", "Data Scientist", r"data scientist|research scientist|statistician|quantitative", {"technical_competence": 1.2, "problem_solving": 1.25, "communication": 1.05},
        {"technical_competence": _cs("statistical_reasoning|Statistical reasoning|hypothesis testing, uncertainty, bias and variance used correctly|misreads statistics|25|critical", "data_integrity|Data integrity|data quality, leakage, sampling and provenance checks|trusts data blindly|20|critical", "modelling|Modelling|selects, validates and compares models properly|no validation|20",
                                      "experimentation|Experiment design|controls, metrics, power|no controls|15", "data_tooling|Data tooling|SQL, Python or R used fluently|weak tooling|10", "interpretation|Interpretation|turns results into decisions|numbers without meaning|10")}, ["statistical_reasoning", "data_integrity"]),
  _role("ml_engineer", "Machine Learning Engineer", r"machine learning|ml engineer|ai engineer|deep learning|mlops", {"technical_competence": 1.25, "execution": 1.1, "communication": 0.85},
        {"technical_competence": _cs("ml_fundamentals|ML fundamentals|loss, optimisation, generalisation, evaluation|buzzwords only|22|critical", "data_pipeline|Data and feature pipeline|builds reliable, leak-free pipelines|ignores leakage|18", "model_evaluation|Model evaluation|right metrics, validation, error analysis|accuracy only|20", "ml_systems|Training and serving systems|deployment, monitoring, drift|notebook only|20", "ml_responsible|Responsible AI|bias, privacy, failure impact|not considered|10", "ml_tooling|Frameworks and tooling|fluent in the standard stack|weak|10")}, ["ml_fundamentals"], add={"innovation": 5}),
  _role("electrical_engineer", "Electrical Engineer", r"electrical|electronics|embedded|power systems|hardware engineer|circuit|firmware", {"technical_competence": 1.3, "execution": 1.1, "communication": 0.8},
        {"technical_competence": _cs("circuit_theory|Circuit and systems theory|analyses circuits and systems correctly|cannot analyse basic circuits|25", "design_standards|Standards and compliance|applies relevant standards and codes|ignores standards|20|critical", "component_selection|Component selection|chooses parts against requirements and margins|no margins|15", "measurement_testing|Measurement and testing|correct use of instruments and test plans|no test method|20", "safety_design|Safety in design|protection, grounding, failure modes|safety not considered|20|critical")}, ["design_standards", "safety_design"]),
  _role("product_manager", "Product Manager", r"product manager|product owner|head of product|\bpm\b", {"judgment": 1.4, "communication": 1.2, "technical_competence": 0.7},
        {"technical_competence": _cs("product_discovery|Product discovery|finds real user problems with evidence|builds from opinion|30", "prioritisation_frameworks|Prioritisation|ranks with explicit criteria|no criteria|25", "metrics_analytics|Metrics and analytics|defines and reads product metrics|vanity metrics|25", "tech_collab|Working with engineering|understands constraints and trade-offs|ignores engineering reality|20")}),
  _role("sales_executive", "Sales Executive", r"sales|account executive|business development|account manager|customer success", {"communication": 1.4, "execution": 1.2, "technical_competence": 0.6, "problem_solving": 0.9},
        {"technical_competence": _cs("sales_process|Sales process knowledge|qualifies, handles objections and closes with a method|no process|35", "product_knowledge|Product and market knowledge|knows what is sold and to whom|vague product knowledge|30", "pipeline_forecasting|Pipeline management|forecasts with real numbers|no pipeline discipline|20", "negotiation|Negotiation|trades value without discounting by reflex|gives away value|15"),
         "execution": _cs("quota_results|Results against targets|specific numbers against quota|no numbers|40", "prospecting|Prospecting and follow-through|consistent outreach with a method|sporadic|30", "relationship_building|Relationship building|long-term customer relationships|transactional only|30")}),
  _role("business_analyst", "Business Analyst", r"business analyst|systems analyst|requirements analyst", {"problem_solving": 1.2, "communication": 1.15, "technical_competence": 0.9},
        {"technical_competence": _cs("requirements_elicitation|Requirements elicitation|draws out real needs and constraints|takes requests at face value|30", "process_modelling|Process and data modelling|models processes and data correctly|no models|25", "data_analysis|Data analysis|SQL, spreadsheets, BI used correctly|weak analysis|25", "stakeholder_mgmt|Stakeholder management|aligns conflicting needs|avoids conflict|20")}),
  _role("cybersecurity_analyst", "Cybersecurity Analyst", r"cyber|security analyst|soc analyst|infosec|penetration|security engineer", {"technical_competence": 1.3, "problem_solving": 1.15, "communication": 0.85},
        {"technical_competence": _cs("threat_modelling|Threat modelling|identifies assets, threats and attack paths|lists tools only|20", "detection_response|Detection and incident response|triage, containment, evidence handling|no response method|25|critical", "vulnerability_mgmt|Vulnerability management|assesses and prioritises by risk|scans without judgment|15", "network_systems_security|Network and systems security|hardening, segmentation, identity|basic gaps|20", "security_ethics|Ethics and legality|authorised, lawful, responsible practice|disregards authorisation|20|critical")}, ["detection_response", "security_ethics"]),
  _role("project_manager", "Project Manager", r"project manager|programme manager|program manager|delivery manager|scrum master", {"judgment": 1.3, "communication": 1.2, "execution": 1.1, "technical_competence": 0.7},
        {"technical_competence": _cs("planning_scheduling|Planning and scheduling|breaks work down, sequences, estimates|no plan structure|30", "risk_management|Risk management|maintains a risk register and mitigations|reacts to problems only|25", "scope_change|Scope and change control|manages change without losing control|scope creep|25", "budget_resources|Budget and resources|tracks cost and capacity|no tracking|20")}),
 ],
 "startup": [
  _role("technical_founder", "Technical Founder", r"technical founder|cto|co-?founder.*(tech|engineer)", {"technical_product": 1.4, "execution_ownership": 1.1, "market_business": 0.85}),
  _role("business_founder", "Business Founder", r"business founder|ceo|commercial founder|co-?founder.*(business|commercial|sales)", {"market_business": 1.35, "traction": 1.2, "technical_product": 0.7}),
  _role("solo_founder", "Solo Founder", r"solo founder|sole founder|single founder|founder and only", {"execution_ownership": 1.25, "judgment": 1.4, "traction": 1.1}),
  _role("cofounder", "Co-founder", r"co-?founder", {"execution_ownership": 1.1, "professionalism": 1.0, "judgment": 1.3}),
  _role("startup_operator", "Startup Operator", r"operator|operations|chief of staff|growth|generalist|head of", {"execution_ownership": 1.25, "problem_solving": 1.3, "innovation": 0.8, "technical_product": 0.75}),
 ],
 "hackathon": [
  _role("ai_ml_project", "AI/ML Project", r"\bai\b|\bml\b|machine learning|llm|model|neural|computer vision|nlp", {"technical_implementation": 1.2, "functionality": 1.1}, {"technical_implementation": _cs("model_approach|Model and method|appropriate model, data and method with reasons|picks a model without reasons|30", "data_handling|Data handling|sources, quality, leakage and licensing handled|ignores data issues|25", "evaluation|Evaluation|measures it with a real metric|no evaluation|25", "ai_build_own|Original build vs API calls|clear about what is trained or built vs called|passes off an API call as a model|20")}),
  _role("software_project", "Software Engineering Project", r"software|web app|mobile app|platform|saas|developer tool|api", {"technical_implementation": 1.15}),
  _role("hardware_project", "Hardware Project", r"hardware|iot|robot|embedded|sensor|circuit|device|drone", {"technical_implementation": 1.15, "functionality": 1.2, "engineering_judgment": 1.6},
        {"engineering_judgment": _cs("hardware_safety|Safety|electrical and physical safety considered|ignores safety|50|critical", "hardware_tradeoffs|Constraints and trade-offs|power, cost, size, reliability trade-offs|none|50")}, ["hardware_safety"]),
  _role("social_impact_project", "Social Impact Project", r"social impact|community|education|climate|sustainab|nonprofit|accessib", {"problem_relevance": 1.9, "innovation_originality": 0.9, "technical_implementation": 0.85}),
  _role("fintech_project", "Fintech Project", r"fintech|payment|banking|lending|insurance|wallet|trading|crypto", {"engineering_judgment": 1.8, "problem_relevance": 1.2},
        {"engineering_judgment": _cs("financial_security|Security and fraud|protects money, identity, data|ignores fraud and security|40|critical", "compliance_awareness|Compliance awareness|knows relevant regulation|unaware of regulation|30", "engineering_tradeoffs|Engineering trade-offs|time-boxed decisions with reasons|none|30")}, ["financial_security"]),
  _role("healthtech_project", "HealthTech Project", r"health|medical|clinical|patient|wellness|diagnos", {"engineering_judgment": 1.8, "problem_relevance": 1.2},
        {"engineering_judgment": _cs("patient_safety|Patient safety and privacy|protects patients and health data|ignores privacy and safety|50|critical", "clinical_validity|Clinical validity|claims backed by evidence and limits|unsupported health claims|50")}, ["patient_safety"]),
 ],
}
# criteria that are mandatory by default for an interview type regardless of role (they are in the library flagged "critical"); other kinds have none unless a role or the job description adds them
DEFAULT_CRITICAL = {"certification": ["core_concepts"], "scholarship": ["integrity"], "admission": ["academic_integrity"], "visa": ["answer_consistency"], "hackathon": ["working_core"], "fellowship": ["research_integrity"]}


# ---------------------------------------------------------------- experience level
def expected_level(kind, position="", description="", difficulty="standard"):
    t = f"{position} {description[:600]}".lower()
    if kind == "internship": lv = "entry"
    elif kind in ("graduate", "admission"): lv = "junior" if kind == "graduate" else "entry"
    elif re.search(r"\b(principal|staff|distinguished|head of|director|vp\b|chief|cto|ceo|expert)\b", t): lv = "expert"
    elif re.search(r"\b(senior|sr\.?|lead|manager|architect)\b", t): lv = "senior"
    elif re.search(r"\b(junior|jr\.?|associate|entry|trainee|intern|graduate)\b", t): lv = "junior"
    else: lv = "mid" if kind in ("employment", "startup", "fellowship", "certification") else "junior"
    if difficulty == "expert" and lv in ("mid", "senior"): lv = LEVELS[LEVELS.index(lv) + 1]
    return lv


# ---------------------------------------------------------------- job description / published requirements
TERM_MAP = [  # regex on a requirement line -> criterion ids (any criterion in the rubric with that id gets the emphasis)
 (r"security|oauth|encrypt|owasp|authenticat|authoris|iam\b|pentest|vulnerab", ["security", "frontend_security", "financial_security", "network_systems_security", "vulnerability_mgmt"]),
 (r"sql|postgres|mysql|database|nosql|mongodb|schema|orm\b", ["database_design", "data_modelling", "data_tooling"]), (r"\bapi\b|rest\b|graphql|grpc|microservice", ["api_design", "backend_competence", "system_architecture"]),
 (r"test|\bci\b|qa\b|tdd", ["testing", "testing_strategy", "browser_testing"]), (r"scal|performance|latency|throughput|cach|concurren", ["performance_scalability", "frontend_performance"]),
 (r"docker|kubernetes|deploy|ci/cd|terraform|aws|azure|gcp|cloud|devops", ["deployment_understanding", "integration", "ml_systems"]), (r"react|vue|angular|css|html|javascript|typescript|accessib", ["web_fundamentals", "frontend_competence", "accessibility", "state_architecture"]),
 (r"statistic|probabilit|hypothesis|a/b|experiment", ["statistical_reasoning", "experimentation"]), (r"machine learning|deep learning|pytorch|tensorflow|model", ["ml_fundamentals", "modelling", "model_evaluation", "model_approach"]),
 (r"stakeholder|requirements|elicit", ["stakeholder_mgmt", "requirements_elicitation"]), (r"risk|compliance|regulat", ["risk_management", "compliance_awareness", "risk_awareness"]),
 (r"lead|mentor|manage people|team leadership", ["developing_others", "influence"]), (r"communicat|present|writing|storytelling", ["clarity", "explanation"]),
 (r"quota|pipeline|forecast|prospect|negotiat", ["quota_results", "pipeline_forecasting", "negotiation", "prospecting"]), (r"roadmap|prioriti|product discovery|metrics", ["product_discovery", "prioritisation_frameworks", "metrics_analytics"]),
 (r"debug|troubleshoot|incident|on-?call", ["debugging", "debugging_recovery", "detection_response"]), (r"design|architect", ["system_architecture", "design_reasoning"]), (r"safety|standard|iec|ieee|iso\b", ["safety_design", "design_standards", "safety_awareness"]),
]
MAND = re.compile(r"\b(must|required|requires?|essential|mandatory|minimum|proven|strong (knowledge|experience|background)|need to|you will need|at least)\b", re.I)
PREF = re.compile(r"\b(preferred|nice to have|bonus|a plus|desirable|advantage|ideally|familiarity with)\b", re.I)
PRAC = re.compile(r"\b(hands-on|build|built|deploy|ship|maintain|production|implement|operate|deliver)\w*", re.I)
BEHAV = re.compile(r"\b(team ?work|collaborat|communicat|leadership|ownership|adaptab|proactive|stakeholder|mentor|self-motivated|attention to detail)\w*", re.I)
TECH = re.compile(r"\b(python|java(script)?|typescript|golang|go|rust|c\+\+|c#|sql|postgres(ql)?|mysql|mongodb|redis|kafka|docker|kubernetes|aws|azure|gcp|react|vue|angular|django|flask|fastapi|node\.?js|graphql|rest|terraform|linux|git|pytorch|tensorflow|spark|pandas|tableau|power ?bi|excel|matlab|verilog|vhdl|plc|scada|autocad)\b", re.I)
EXP = re.compile(r"(\d{1,2})\s*\+?\s*(?:-\s*\d{1,2}\s*)?(?:years?|yrs?)", re.I)


def extract_requirements(text):
    """Deterministic reading of a job description or published assessment requirements: mandatory, preferred, technical, practical, behavioural, experience and critical skills."""
    out = {"mandatory": [], "preferred": [], "technical": [], "practical": [], "behavioural": [], "experience": {"years": None, "text": ""}, "critical_skills": []}
    section = ""
    for raw in re.split(r"[\r\n]+|(?<=[.;])\s+(?=[A-Z])", str(text or "")[:8000]):
        line = re.sub(r"^(?:[\s\-\*\u2022#]+|\d{1,2}[.)]\s+)+", "", raw).strip()
        if not line: continue
        low = line.lower().rstrip(":")
        if len(line) < 60 and (raw.rstrip().endswith(":") or raw.lstrip().startswith("#")):
            section = "pref" if re.search(r"nice|prefer|bonus|plus|desirable", low) else "mand" if re.search(r"requirement|qualification|must|essential|you (have|bring)|what we.re looking", low) else ""
            continue
        mand = bool(MAND.search(line)) or (section == "mand" and not PREF.search(line)); pref = bool(PREF.search(line)) or section == "pref"
        item = line[:160]
        if pref and item not in out["preferred"]: out["preferred"].append(item)
        elif mand and item not in out["mandatory"]: out["mandatory"].append(item)
        for t in TECH.findall(line):
            t = (t[0] if isinstance(t, tuple) else t).lower()
            if t not in out["technical"]: out["technical"].append(t)
        if PRAC.search(line) and item not in out["practical"]: out["practical"].append(item)
        if BEHAV.search(line) and item not in out["behavioural"]: out["behavioural"].append(item)
        m = EXP.search(line)
        if m and out["experience"]["years"] is None: out["experience"] = {"years": int(m.group(1)), "text": item}
    out["critical_skills"] = [m for m in out["mandatory"] if TECH.search(m) or re.search(r"security|statistic|safety|licen[cs]e|certif", m, re.I)][:4]
    for k in ("mandatory", "preferred", "practical", "behavioural"): out[k] = out[k][:12]
    out["technical"] = out["technical"][:20]
    return out


def requirements_text(ws):
    r = ws.research if isinstance(getattr(ws, "research", None), dict) else {}
    parts = [str(getattr(ws, "job_description", "") or "")]
    d = getattr(ws, "details", None)
    if isinstance(d, dict): parts += [str(v) for v in d.values() if isinstance(v, str)][:12]
    a = r.get("assessment") if isinstance(r.get("assessment"), dict) else {}
    parts += [str(a.get("why", "")), " ".join(str(x) for x in (a.get("requirements") or []) if isinstance(x, str))]
    parts += [str(t.get("label", "")) for t in (r.get("topics") or []) if isinstance(t, dict)]
    return "\n".join(p for p in parts if p.strip())


# ---------------------------------------------------------------- building
def norm_int(raw, total=100, floor=1):
    """Scale positive weights to integers that add to exactly `total` (largest remainder); every item keeps at least `floor` when possible."""
    keys = list(raw); s = sum(max(0.0, float(raw[k])) for k in keys) or 1.0
    exact = {k: max(0.0, float(raw[k])) * total / s for k in keys}
    fl = {k: max(floor, int(exact[k])) for k in keys}
    diff = total - sum(fl.values())
    order = sorted(keys, key=lambda k: exact[k] - int(exact[k]), reverse=True)
    i = 0
    while diff != 0 and keys:
        k = order[i % len(order)]; step = 1 if diff > 0 else -1
        if step > 0 or fl[k] > floor: fl[k] += step; diff -= step
        i += 1
        if i > 5000: break
    return fl


def role_for(kind, position="", title="", description=""):
    """The role specialisation of this opportunity, from the position first, then the title, then the opening of the description. None when nothing matches (the type's own profile applies)."""
    roles = ROLES.get(kind) or []
    for text in (str(position or ""), str(title or ""), str(description or "")[:300]):
        if not text.strip(): continue
        for r in roles:
            if r["rx"].search(text): return r
    return None


def profile_dims(kind): return PROFILES.get(kind) or PROFILES["employment"]


def _weights(kind, role):
    w = {k: float(wt) for k, _, wt, _ in profile_dims(kind)}
    if role:
        for k, v in role["add"].items():
            w.setdefault(k, 0.0); rest = sum(x for kk, x in w.items() if kk != k) or 1.0
            for kk in list(w):
                if kk != k: w[kk] = w[kk] * (100 - v) / rest
            w[k] = float(v)
        for k, m in role["mult"].items():
            if k in w: w[k] = w[k] * min(1.9, max(0.6, m))
    return norm_int(w, 100, floor=3)


def weights_for(kind, position="", description="", title=""):
    """Dimension weights for this interview type AND role: the type's default profile, re-weighted by the role, adding to exactly 100."""
    kind = kind if kind in PROFILES else "employment"
    return _weights(kind, role_for(kind, position, title, description))


def _anchors(name, good, bad, level):
    lt = LEVEL_TEXT[level].split(":")[0]
    return {"90": f"Exceptional for {lt}: {good}; precise and independent, correct under probing, clearly above the expected level.",
            "75": f"Strong: {good}, with only small gaps; at or above what is expected of {lt}.",
            "60": f"Competent: meets the expected standard for {lt}; {good} for the main points but with some gaps.",
            "40": f"Developing: some understanding of {name.lower()} but partial, needs support; {bad} in places.",
            "20": f"Weak: major gaps or errors in {name.lower()}; {bad}.",
            "0": f"Insufficient demonstrated performance: attempted {name.lower()} but the answer was fundamentally wrong or off the question. (Never used for something the interview did not test.)"}


def _criterion(t, dim_key, level, jd=""):
    methods = list(DIM_METHODS.get(dim_key, ("technical",)))
    return {"id": t["id"], "name": t["name"], "description": f"{t['name']}: {t['good']}.", "weight": t["weight"], "expected_level": level,
            "instructions": f"Judge {t['name'].lower()} only from what the candidate said or submitted, against the expectations of {LEVEL_TEXT[level].split(':')[0]}. Accuracy, depth, practical application, completeness, reasoning, examples and trade-offs all count.",
            "positive": [t["good"]], "weakness": [t["bad"]], "anchors": _anchors(t["name"], t["good"], t["bad"], level), "critical": bool(t.get("critical")), "methods": methods, "jd": jd}


def build(kind, position="", title="", description="", difficulty="standard", requirements_text_="", role_override=None):
    """Build, validate and return a rubric dict (not yet frozen). Raises RubricError if even the plain type profile is invalid."""
    kind = kind if kind in PROFILES else "employment"
    try:
        r = _build(kind, position, title, description, difficulty, requirements_text_, role_override)
        errs = validate(r)
        if not errs: return r
    except Exception as e:  # a bad overlay must never block the interview: fall back to the type's own profile
        errs = [f"build failed: {e}"]
    r = _build(kind, "", "", "", difficulty, "", None); r["fallback_reason"] = "; ".join(errs)[:300]
    errs = validate(r)
    if errs: raise RubricError("; ".join(errs))
    return r


def _build(kind, position, title, description, difficulty, req_text, role_override):
    role = role_override or role_for(kind, position, title, description)
    level = expected_level(kind, position, description, difficulty); req = extract_requirements(req_text or description)
    w = _weights(kind, role)
    labels = {k: (l, m) for k, l, _, m in profile_dims(kind)}
    for k, v in (role["add"].items() if role else []): labels.setdefault(k, (k.replace("_", " ").title(), "role-specific addition"))
    dims = []
    jd_emph = {}
    for line_kind, lines in (("mandatory", req["mandatory"]), ("preferred", req["preferred"])):
        for line in lines:
            for rx, ids in TERM_MAP:
                if re.search(rx, line, re.I):
                    for i in ids: jd_emph[i] = "mandatory" if (line_kind == "mandatory" or jd_emph.get(i) == "mandatory") else "preferred"
    n_jd_crit = 0
    default_crit = set(DEFAULT_CRITICAL.get(kind, [])) | set(role["critical"] if role else [])
    for dk, wt in w.items():
        tmpl = copy.deepcopy((role["crit"].get(dk) if role and dk in role["crit"] else None) or CRIT[dk])
        raw = {}
        for t in tmpl:
            f = {"mandatory": 1.5, "preferred": 1.15}.get(jd_emph.get(t["id"], ""), 1.0); raw[t["id"]] = t["weight"] * f
        cw = norm_int(raw, 100, floor=3); crits = []
        for t in tmpl:
            t["weight"] = cw[t["id"]]; c = _criterion(t, dk, level, jd_emph.get(t["id"], ""))
            if t["id"] in default_crit: c["critical"] = True
            elif c["jd"] == "mandatory" and req["critical_skills"] and not c["critical"] and n_jd_crit < 2 and t["id"] in {i for rx, ids in TERM_MAP for i in ids if any(re.search(rx, s, re.I) for s in req["critical_skills"])}:
                c["critical"] = True; n_jd_crit += 1
            crits.append(c)
        dims.append({"key": dk, "label": labels[dk][0], "meaning": labels[dk][1], "weight": wt, "criteria": crits})
    dims.sort(key=lambda d: -d["weight"])
    crit_ids = [c["id"] for d in dims for c in d["criteria"] if c["critical"]]
    return {"rubric_version": RUBRIC_VERSION, "prompt_version": PROMPT_VERSION, "kind": kind, "role": role["id"] if role else "", "role_label": role["label"] if role else "", "expected_level": level, "expected_level_text": LEVEL_TEXT[level],
            "dimensions": dims, "critical": crit_ids, "requirements": req, "fairness": FAIRNESS, "scale": [{"min": lo, "label": lab} for lo, lab in BANDS],
            "disclaimer": "Practice assessment of the evidence shown in this interview. It is not a prediction of a real hiring, admission, funding or visa decision." + (" It never predicts visa approval." if kind == "visa" else "")}


def validate(r):
    """Every reason this rubric is not fit to start an interview (empty list = valid)."""
    errs = []
    if not isinstance(r, dict) or not r.get("dimensions"): return ["no dimensions"]
    if sum(d.get("weight", 0) for d in r["dimensions"]) != 100: errs.append(f"dimension weights add to {sum(d.get('weight', 0) for d in r['dimensions'])}, not 100")
    seen = set(); keys = set()
    for d in r["dimensions"]:
        if d["key"] in keys: errs.append(f"duplicate dimension {d['key']}")
        keys.add(d["key"])
        if not isinstance(d.get("weight"), int) or d["weight"] <= 0: errs.append(f"dimension {d['key']} has a non-positive weight")
        cs = d.get("criteria") or []
        if not cs: errs.append(f"dimension {d['key']} has no criteria"); continue
        if sum(c.get("weight", 0) for c in cs) != 100: errs.append(f"criteria of {d['key']} add to {sum(c.get('weight', 0) for c in cs)}, not 100")
        for c in cs:
            if c["id"] in seen: errs.append(f"duplicate criterion id {c['id']}")
            seen.add(c["id"])
            for f in ("name", "description", "instructions", "positive", "weakness", "anchors", "expected_level"):
                if not c.get(f): errs.append(f"criterion {c['id']} missing {f}")
            if c.get("expected_level") not in LEVELS: errs.append(f"criterion {c['id']} has an invalid expected level")
            if set(map(str, (c.get("anchors") or {}))) != {"90", "75", "60", "40", "20", "0"}: errs.append(f"criterion {c['id']} anchors incomplete")
            if not isinstance(c.get("weight"), int) or c["weight"] <= 0: errs.append(f"criterion {c['id']} has a non-positive weight")
    for cid in r.get("critical") or []:
        if cid not in seen: errs.append(f"critical criterion {cid} is not in the rubric")
    if r.get("kind") in DEFAULT_CRITICAL and not r.get("critical"): errs.append("this interview type requires a critical competency")
    return errs


def digest(r):
    core = {k: r[k] for k in ("rubric_version", "kind", "role", "expected_level", "dimensions", "critical")}
    return hashlib.sha256(json.dumps(core, sort_keys=True).encode()).hexdigest()[:16]


def freeze(rubric, model="", extra=None):
    """Stamp a validated rubric so it can be stored and checked later. The returned dict is what the session keeps."""
    errs = validate(rubric)
    if errs: raise RubricError("; ".join(errs))
    f = copy.deepcopy(rubric); f["hash"] = digest(f); f["frozen_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds"); f["frozen"] = True
    if model: f["evaluation_model"] = model
    f.update(extra or {}); return f


def is_intact(frozen):
    return isinstance(frozen, dict) and bool(frozen.get("hash")) and digest(frozen) == frozen["hash"] and not validate(frozen)


def build_for(ws, extra_text=""):
    return build(ws.kind, ws.position or "", ws.title or "", ws.job_description or "", ws.difficulty or "standard", requirements_text(ws) + ("\n" + extra_text if extra_text else ""))


def criteria_of(r): return [(d, c) for d in r["dimensions"] for c in d["criteria"]]


def competency_rows(r):
    """The live-interview view of a frozen rubric: one tracked competency per dimension (the panel plans and records against these)."""
    return [{"key": d["key"], "name": d["label"], "looks_like": d["meaning"], "weight": max(1, round(d["weight"] / 10)), "dimension": d["key"], "critical": any(c["critical"] for c in d["criteria"]),
             "criteria": [{"name": c["name"], "weight": max(1, round(c["weight"] / 10)), "id": c["id"]} for c in d["criteria"]]} for d in r["dimensions"]]


def methods_available(stages):
    """Assessment methods the planned stages can exercise (technical, practical, behavioural...)."""
    m = set()
    for s in stages or []:
        m.update(STAGE_METHODS.get(s.get("key"), ("behavioural",)))
    return m or {"behavioural", "technical"}


def plan_map(r, stages):
    """Which planned stages can test each dimension, and the criteria no planned stage can reach (they will remain NOT_ASSESSED unless the panel covers them in conversation)."""
    out = {"dimensions": {}, "unplanned": []}
    for d in r["dimensions"]:
        hits = [s["label"] for s in (stages or []) if set(STAGE_METHODS.get(s.get("key"), ("behavioural",))) & set(DIM_METHODS.get(d["key"], ()))]
        out["dimensions"][d["key"]] = hits
        if stages and not hits: out["unplanned"] += [c["id"] for c in d["criteria"]]
    return out


def untested(r, tested_ids, top=6):
    """Planned criteria with no evidence yet, most important first (critical first, then by overall weight). Drives follow-up questions."""
    rows = []
    for d, c in criteria_of(r):
        if c["id"] in tested_ids: continue
        rows.append((0 if c["critical"] else 1, -(d["weight"] * c["weight"]), d, c))
    rows.sort(key=lambda x: (x[0], x[1]))
    return [{"id": c["id"], "name": c["name"], "dimension": d["key"], "critical": c["critical"], "look_for": c["positive"][0]} for _, _, d, c in rows[:top]]
