"""The ending screen follows the real phases of the evaluation: the evaluation writes its phase, the job endpoint returns it."""
import pytest
from django.contrib.auth.models import User
from django.test import Client
from core.models import Workspace, Session
from core.services import progress


@pytest.fixture
def sess(db):
    u = User.objects.create_user("p", password="x"); ws = Workspace.objects.create(user=u, kind="job", title="T", position="Analyst")
    return Session.objects.create(workspace=ws, status="evaluating")


def test_mark_records_order_and_numbers(sess):
    progress.mark(sess, "read", answers=7); progress.mark(sess, "facts", claims=3); progress.mark(sess, "judge", areas=5, criteria=18)
    p = progress.read(Session.objects.get(pk=sess.pk))
    assert p["key"] == "judge" and p["done"] == ["read", "facts"] and p["info"]["read"]["answers"] == 7 and p["info"]["judge"]["criteria"] == 18


def test_unknown_phase_is_ignored_and_never_raises(sess):
    progress.mark(sess, "nonsense"); progress.mark(999999, "read")
    assert progress.read(Session.objects.get(pk=sess.pk)) == {}


def test_second_look_is_recorded_between_verify_and_score(sess):
    for k in ("read", "facts", "judge", "verify"): progress.mark(sess, k)
    progress.mark(sess, "second", look=2); progress.mark(sess, "score")
    assert progress.read(Session.objects.get(pk=sess.pk))["seen"] == ["read", "facts", "judge", "verify", "second", "score"]


def test_job_endpoint_returns_progress_only_while_evaluating(sess):
    c = Client(); c.login(username="p", password="x"); progress.mark(sess, "verify", observations=4)
    r = c.get(f"/room/{sess.pk}/job/").json()
    assert r["state"] == "evaluating" and r["progress"]["key"] == "verify"
    Session.objects.filter(pk=sess.pk).update(status="done")
    assert c.get(f"/room/{sess.pk}/job/").json()["progress"] == {}


def test_reset_forgets_the_old_run(sess):
    progress.mark(sess, "score"); progress.reset(sess)
    assert progress.read(Session.objects.get(pk=sess.pk)) == {}


def test_independent_review_reports_second_look():
    from core.services import grading
    seen = []
    orig = (grading.needs_second_pass, grading.near_critical, grading.clean_pass, grading.dedupe_evidence, grading._call, grading.pass_b_prompt, grading.compare)
    try:
        grading.needs_second_pass = lambda k, e: True; grading.clean_pass = lambda raw, r, t: {}; grading.dedupe_evidence = lambda r, e: e
        grading._call = lambda *a, **k: "{}"; grading.pass_b_prompt = lambda *a, **k: ""; grading.compare = lambda a, b: ({}, {}, {})
        grading.run_independent({}, "job", None, "", "", {}, 0, on_phase=lambda k, **i: seen.append((k, i)))
    finally:
        (grading.needs_second_pass, grading.near_critical, grading.clean_pass, grading.dedupe_evidence, grading._call, grading.pass_b_prompt, grading.compare) = orig
    assert seen and seen[0] == ("second", {"look": 2})
