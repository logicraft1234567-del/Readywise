# Room awareness (multimodal interview intelligence)

Data flow: camera + microphone (browser) -> `env-audio.js` / face-api (`Vis` in room.js) -> `env-core.js` (events) -> `env.js` ->
  (a) panel in the room, (b) `POST /room/<id>/env/` (event metadata + coarse timeline), (c) short text notes to the live interviewer (`Live.note`).
Standard (non-live) interviews get the same facts through `environment.context_for()` inside the next-question prompt.

Separation from scoring: EnvEvent / EnvSummary are read only by `core/services/environment.py` and the report page. `tests/test_environment.py` asserts that scoring.py,
findings.py, jobs.py and `agents.evaluate` never reference them.

Run the tests:  `node tests/js/env.test.js`  and  `python -m pytest tests/test_environment.py`

Tuning knobs worth knowing (all first estimates, to be tuned on real recordings): thresholds in `env-core.js` `_camera/_audio` (minOn/minOff seconds, noise level 65,
background motion 0.03, movement 0.05), speech/music/traffic rules in `env-audio.js` `summary()`.
