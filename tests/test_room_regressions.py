"""Regression guards for the interview room's browser scripts (no database, no network)."""
import pathlib, re
JS = pathlib.Path(__file__).resolve().parents[1] / "core" / "static" / "js"

def _fn(src, name):
    i = src.index("function " + name); j = src.index("\nfunction ", i + 10)
    return src[i:j]

def test_interrupt_silences_the_interviewer():
    """bargeIn() once had its stopSpeech() call swallowed by a trailing // comment: Interrupt then left the interviewer talking over the candidate."""
    body = _fn((JS / "room.js").read_text(), "bargeIn")
    code = "\n".join(re.sub(r"//.*$", "", l) for l in body.splitlines())   # what actually runs, comments removed
    assert "stopSpeech()" in code and "interrupted = true" in code

def test_no_script_line_hides_statements_in_a_comment():
    """A line that is only a comment-with-code, e.g. '// ... const x = f(); g();', is how that bug happened; the interview scripts must not contain one at statement level."""
    for f in ("room.js", "live.js"):
        for n, line in enumerate((JS / f).read_text().splitlines(), 1):
            m = re.search(r"\)\s*return;\s*//[^\n]*\b(?:const|let)\s+\w+\s*=\s*[^;]+;\s*\w+\([^)]*\);", line)
            assert not m, f"{f}:{n} has statements inside a trailing comment"

def test_live_speaker_context_is_resumed():
    assert "outCtx.resume()" in (JS / "live.js").read_text()
