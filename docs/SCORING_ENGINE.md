# ReadyWise scoring engine (rubric engine v4)

ReadyWise scores an interview from **criterion-level evidence** against a **rubric that is frozen before the first question**. The model supplies
assessments and quotations; **Python validates them and calculates every number**. The model never supplies the overall score.

## Pipeline

1. **Rubric build** (`core/services/rubric.py`, at `agents.build_agenda`): interview type profile → role specialisation → job description / published
   requirements → expected level. The result is validated (`rubric.validate`) and frozen with a hash (`rubric.freeze`) into `Session.assessment["frozen"]`.
   An invalid role overlay falls back to the plain type profile; a stored rubric that fails its integrity check is rebuilt (`agents.frozen_rubric`).
2. **Live interview** (`agents.next_turn`): the panel plans against the rubric's dimensions (every dimension is placed on the agenda), records which
   criteria each answer gave evidence on, and is shown the **criteria still without evidence** so follow-ups target missing evidence instead of repeating questions.
3. **Evaluation** (`agents.evaluate`): Evaluator A assesses every criterion with exact quotations. `grading.clean_pass` verifies every quotation against the
   real transcript (unreliably transcribed turns are not evidence), drops fabricated quotes together with their scores, and `dedupe_evidence` refuses to count
   one quotation twice in a dimension (or more than twice overall).
4. **Independent evaluation** (`grading.run_independent`): for high-stakes types (visa, scholarship, admission, fellowship, certification), when a critical
   criterion is near its threshold, or when any score is 90+, a separate Evaluator B call (different criterion order, no sight of A) is made. Criterion scores
   are compared; gaps above `EVAL_DISAGREE_POINTS` (20) trigger a third, tiebreak call on only those criteria. If the third score is not within the
   threshold of either earlier score the criterion is **DISPUTED**: excluded from the score and flagged for human review. Conflicting scores are never blindly averaged.
5. **Deterministic scoring** (`core/services/scoring.py`, `scoring.compute`):
   * Level 1: criterion scores → dimension score (criterion weights, over assessed criteria)
   * Level 2: dimension scores → overall (frozen dimension weights, rescaled over assessed dimensions)
   * Level 3: one rounding (half up), minus the documented verified-fact adjustment from `findings.penalty_policy` (the only deduction, shown separately)
6. **Stored result**: `Evaluation.breakdown` (version 4), `Evaluation.rubric` (frozen copy), `status`, `engine_version`, `rubric_version`, `evaluated_at`.
   The same transcript scored against the same frozen rubric is never evaluated twice.

## Four separate measurements

| Measure | Meaning |
|---|---|
| Performance | what the candidate demonstrated, 0–100 |
| Coverage | share of the planned assessment (by weight) actually assessed |
| Confidence | reliability of the evidence (evidence count, verification, evaluator agreement) |
| Critical status | `MET` / `NOT_MET` / `NOT_ASSESSED` per essential criterion; never a score deduction |

A result is **final** only if coverage ≥ 75 %, ≥ 4 criteria were assessed, no critical criterion is NOT_ASSESSED, nothing is disputed and confidence is not low.
Otherwise it is **provisional** (with the exact reasons and the list of unassessed criteria) or **inconclusive** (nothing assessable). Untested criteria are
`not_assessed`, never zero. Unreliable transcription is missing evidence, not poor performance.

## Bands

90–100 Exceptional · 75–89 Strong · 60–74 Competent · 40–59 Developing · 20–39 Weak · 0–19 Insufficient demonstrated performance
(0–19 is only for an attempted but fundamentally wrong answer). Every criterion also carries its own anchors (90/75/60/40/20/0) and an expected level
(entry/junior/mid/senior/expert) derived from the position, interview type and difficulty.

## Profiles, roles, criteria

* `rubric.PROFILES`: the 11 interview types with the default dimension weights (each totals exactly 100). Innovation is a dimension only in startup,
  fellowship, pitch and hackathon (and a role may add it, e.g. ML Engineer).
* `rubric.ROLES`: 11 employment roles, 5 startup roles, 6 hackathon project types. A role re-weights dimensions (bounded 0.6×–1.9×, then renormalised to 100),
  can replace a dimension's criteria and adds critical criteria (e.g. Backend → `security`; Data Scientist → `statistical_reasoning`, `data_integrity`).
* `rubric.CRIT`: the criterion library; each criterion has id, description, weight, expected level, evaluation instructions, positive and weakness
  indicators, anchors, critical flag and the assessment methods that can test it.
* Job description / published requirements (`rubric.extract_requirements`) yield mandatory, preferred, technical, practical, behavioural, experience and
  critical skills. Mandatory requirements raise matching criteria's weights (×1.5; preferred ×1.15) and at most two matching criteria become critical.
* Default critical competencies: certification (core concepts, safety), scholarship (integrity), admission (academic integrity), visa (answer consistency),
  hackathon (working core), fellowship (research integrity).

## Fairness

Every rubric carries the fairness rules; the evaluator prompt repeats them. Vision, camera, emotion, room observations, accent, nationality, appearance and
nervousness never enter scoring (`scoring.py`, `grading.py` and `agents.evaluate` contain no vision or room-event input; a test enforces it). Visa assessments
judge the clarity and consistency of the information given and never predict an approval.

## Configuration (`config/settings.py`, environment variables)

| Variable | Default | Effect |
|---|---|---|
| `EVAL_INDEPENDENT` | `auto` | `never` (one call), `auto` (see step 4), `always` |
| `EVAL_DISAGREE_POINTS` | `20` | criterion score gap that counts as disagreement |
| `EVAL_TIEBREAK` | `1` | third call on disputed criteria (`0` sends them to human review) |

The default configuration makes **one** evaluation call for ordinary interviews and up to three for high-stakes ones; no extra model or paid dependency is needed.

## Calibration

`python manage.py calibrate [--cases reviewed.json] [--json out.json]` runs benchmark cases through the real pipeline and reports mean absolute error, band
agreement (Cohen's κ), evaluator agreement, ICC(2,1) inter-rater reliability, evidence-citation accuracy, score consistency (order-shuffled reruns),
missing-evidence handling, critical-status accuracy and status accuracy. The built-in 57 cases (all 11 types × weak/average/strong/exceptional, plus incomplete
assessment, theory-vs-practice, concise-excellent, long-irrelevant, conflicting evidence, missing evidence, bad transcription, misleading claims, and a failed
critical competency) are **SYNTHETIC**. Their reference scores are written by the engineers, so passing them shows the engine's arithmetic and safeguards work.
**It is not scientific validation.** Supply human-reviewed cases (schema in `core/services/calibration.py`) to measure real quality.

## Versioning and migration

`Evaluation.rubric` keeps the exact rubric each result was scored against; recomputing from it reproduces the score even after profiles change. Migration
`0027_scoring_engine_v4` adds the fields and labels existing evaluations `legacy-v3` (scores and breakdowns untouched; the report still renders them in the old layout).
Interviews already in progress when this version is deployed get their rubric frozen at evaluation time and the report says so (`frozen_late`).

## Removed legacy behaviour

Model-supplied overall scores and the `final_score` fallback, answer-count and word-count caps, rating-anchor scores (75/55/25), the generic dimension
classifier (`dimension_for`), model-invented rubrics, and the unused role table that `weights_for` ignored.
