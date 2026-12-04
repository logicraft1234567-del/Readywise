# The ending screen now shows what the system is really doing (Dec 4 2026)

- After you close an interview, the ending screen no longer plays one generic orb with messages on a timer. The evaluation writes the phase it is really in (`core/services/progress.py`, stored in the session, no migration) and the screen polls it (`/room/<id>/job/`) and plays the matching animation, with the real numbers:
  saving what you said (file filling up) -> reading back your N answers (transcript scrolling under a reading beam) -> checking the facts you stated (documents, VERIFIED stamp) -> judging N criteria across N areas (helix) -> verifying every quote is word for word yours (quotes snap onto the transcript, invented ones are rejected) -> independent second look, only when one really happens (panel) -> calculating area scores with the fixed weights (bars and dial) -> writing your feedback.
- The steps tick off in the real order, each stays on screen long enough to see, a slow step says so, and a failed run restarts the list on Try again. Reduced-motion users get the step list without the canvas. The error screen is unchanged.
- Files: `services/progress.py` (new), `agents.evaluate`, `grading.run_independent(on_phase=...)`, `views.room_job`, `research-fx.js` (4 new scenes: save, transcript, quotes, score), `room.js`, `room.css`, `room.html`. New tests: `tests/test_end_progress.py` (6 pass).
- Research keys: `GROQ_RESEARCH_KEYS` in both `.env` and `.env.render` now holds exactly 9 different keys (the 7 you had plus the two from the old `.env.keys`, which is removed). `.env.example` is removed.

# Broader research, live animation per research step, five interviewers everywhere (Dec 4 2026)

## 1. Research is broader
- Three new angles run for EVERY interview type, in parallel with the rest: latest news and recent changes; blogs, newsletters and long write-ups; official documents, guidelines and PDFs (`kinds.EXTRA_STEPS`, `research._task_extra`).
- Every angle now cross-checks several sources and returns 8-12 notes (forums 10-14, across Reddit, Glassdoor, Blind, The Student Room, Quora, Medium and niche sites). The briefing has 5-8 items per section, 8-12 topics, up to 12 key numbers, up to 30 findings and 45 saved sources.
- More research workers run side by side (`WORKERS = 8`). The research can now report a panel of 1 to 5 people.

## 2. Two extra Groq keys
- Added as `GROQ_RESEARCH_KEY_8` and `GROQ_RESEARCH_KEY_9` in a new `.env.keys` file. `settings.py` now reads `.env` and then `.env.keys`, so your own `.env` is never overwritten. They join the research key pool, and each one is another parallel research worker.
- On Render: add them to the `GROQ_RESEARCH_KEYS` environment variable (comma separated, together with your existing keys). Do not commit `.env.keys` (it is in `.gitignore`).

## 3. The research screen shows what is being researched, with a different animation for each
- New `core/static/js/research-fx.js`: a canvas engine with 13 scenes (crawling site network, spinning globe with pings, crowd of voices with speech bubbles, radial video equaliser, glitching news ticker, document stack with a VERIFIED stamp slam, live price chart, orbiting people network, matrix rain that decodes real questions, rival radar, assessment helix, briefing being written, panel table with five seats).
- `research.js` picks the scene from the step that is running right now (by what the step is doing), switches with a shockwave and glitch when the step changes, cycles scenes when several steps run at once, and flies the real domains found so far through the scene.

## 4. Maximum five interviewers, everywhere
- Landing page, sign-in page, guide, interviewer library, the guide film (shows five portraits), the live-join badge, the research prompt and the `models.py` note all say five. The "FULL PANEL" prompt now uses the real number of interviewers.

## Tests
- No new test failures. The 36 tests that fail in this sandbox fail identically on the original v5 zip (they need network, audio or browser pieces that are not here). `tests/test_flow.py` now expects the extra research steps.

# One panel, one interview: memory, up to five interviewers, every assessment tested (Dec 4 2026)

## 1. The panel remembers the whole conversation (no more "what is your name?" twice, no restart)
- Cause: every interviewer is a separate live session. A colleague taking the floor got only the last 14 lines (2,200 characters) and nothing about what was already settled, so a new interviewer could re-ask the name, ask for the pitch again, or "start over" after a badly transcribed answer.
- Now every hand-over carries the WHOLE conversation (up to 9,000 characters) plus a server-built "ALREADY SETTLED" block: the name the candidate asked to be called (found in what they said), that they have already presented, areas finished, areas they declined. New shared rules (`CONTINUITY` in `live.py`): never restart, never ask for the name or the pitch again, ask only for the missing piece of an unclear answer, a refusal is an answer, speak only to the candidate. Only the lead asks for the name, once.
- Interviewer lines where the model narrated its own instructions ("I am silent and yield the floor", "the user requested that I close the interview based on the system prompt...") are dropped in the browser and again on the server (`panelflow.is_leak`). They were showing up in the transcript.

## 2. Up to five interviewers, all in the meeting the whole time, no waiting between them
- `MAX_PANEL` is 5 (`live.py`, `panelplan.py`, `choose_panel`, the "how many interviewers" buttons). Five male and five female voices so nobody shares a voice.
- Hand-over used to wait for the speaker to finish, wait 400 ms, then give the colleague the floor. Now the colleague gets the floor the moment the hand-over line is spoken; their first words queue behind it, so there is no silence. Hand-over lines are under ten words ("Priya, over to you."). The speaker's last words are still heard and saved under THEIR name.
- All interviewers stay connected for the whole call (a keep-warm check reopens any idle connection every 12 s, so a hand-over never waits for a reconnect). The lead introduces everyone together in one sentence; nobody is welcomed or introduced again. The screen says "<name> is up next" instead of "joining".

## 3. Every assessment is tested, one by one
- The server now runs the agenda during live interviews (`POST /room/<id>/live/agenda/`, `panelflow.py`). The agenda has an item for every dimension of the frozen rubric (the cap grows with the number of dimensions). Items are tested in order, one at a time, with the criteria of that dimension listed so each gets its own question. The owner of the current item gets the floor.
- An item finishes after enough real answers for the time left, when the candidate declines (never asked again), or when it has used 1.6x its share of the time. When time is short the panel sweeps: one sharp question per remaining item, asked by whoever has the floor, instead of leaving areas untested.
- `ASSESSMENT_TIER` now defaults to 3: every stage defined for the interview type runs. A too-short interview is lengthened when the session is created (`assessments.ensure_full_length`, the candidate is told), and `plan_for` never drops a conversation stage; only a hands-on task that cannot get its full minimum is dropped. (The 5-minute pitch in the sample report is now 25 minutes, which is why Cross-examination can no longer be "not reached".)

## Tests
- New: `tests/test_panelflow.py` (pure logic), `tests/js/live.test.js` (mock Gemini sockets: immediate hand-over, full memory, attribution, leak filter, agenda-driven hand-over). Updated: `tests/test_assessments.py` (short interviews keep every conversation stage; interviews are lengthened).
- Not run here: the Django suite (Django is not installed in this environment) and anything against the real Gemini Live API. Please run `pytest` and one live interview with 3+ interviewers before release.

# Scoring engine rebuild (rubric engine v4)

* Frozen, validated, hashed rubric per interview, built from interview type, role, job description and expected level (`core/services/rubric.py`).
* Criterion-level evidence evaluator with verified quotations, de-duplication and optional independent second/third evaluation (`core/services/grading.py`).
* Deterministic Python scoring in three levels; performance, coverage, confidence and critical status (MET / NOT_MET / NOT_ASSESSED) reported separately; provisional vs final (`core/services/scoring.py`).
* Report shows weights, dimensions, criteria, evidence, missing evidence, coverage, confidence, critical status and rubric version (`core/templates/core/_score_v4.html`).
* Calibration framework and `manage.py calibrate`; migration `0027_scoring_engine_v4`; docs in `docs/SCORING_ENGINE.md`.
* Fixed: `weights_for` ignored roles; generic dimension fallback; legacy fallback score; answer/word-count caps; model-supplied overall score; unsupported scores; duplicate evidence.

# Panel ready before Enter, end-interview recovery, floating menu, 8 new interviewers (Dec 3 2026)

## 1. The panel is in the room before you press Enter
- Before: pressing Enter played a "joined the room" animation, then the 3-2-1 countdown, and only then did the live voice connect, so you waited inside the room for the interviewers.
- Now: on the last lobby step the panel gets ready while you read the summary. Each interviewer shows "joining…" then "here" as their live connection really comes up. **Enter stays disabled until everyone is here.** If the live voice cannot connect (22 s limit) the lobby says so, switches to the standard voice and lets you enter.
- After Enter nothing connects: the microphone/speaker open from the click, the countdown plays, and the first interviewer speaks as soon as it ends. For the standard voice, the first question and its audio are fetched during the countdown.
- Going Back from the last step hangs the live connections up and restores the panel. Files: `live.js` (`prepare`, `warm`, `discard`, faster `tryStart`), `room-entry.js`, `room.js`, `room-entry.css`.

## 2. Ending an interview can no longer loop
- Cause: after End, the camera, microphone and live voice are shut down and the room waits for the report. If the evaluation failed, the old code re-enabled the room's buttons (a dead room) with a 4-second toast, so End just repeated the same failure.
- Now: `finish()` guards every step with timeouts, retries a failed evaluation automatically, and if it still fails the ending screen says so in plain words with **Try again**, **Open my report** and **Interview page**. You are never put back in the finished room.
- The report page shows "The evaluation did not finish" (or "taking longer than usual" after 4 minutes) with **Run the evaluation again** (`POST /room/<id>/retry/`). The saved reason is stored on the session (`assessment.eval_error`) and written to the server log; check it to see why an evaluation failed. The evaluation itself is retried once for a passing provider error.

## 3. Floating menu on the dashboard and every app page (desktop, over 1000 px)
- The menu rests as three small icon pills and opens when the pointer comes close: pills lean toward the cursor and a light ring wakes up as you approach, then spring open with a shock ring, sparks, icons spinning in, labels rising letter by letter, a light that glides between rows and rows that swell near the pointer. It closes when the pointer leaves. Keyboard focus opens it, Esc closes it; wide touch screens open on the first tap; reduced-motion is respected. Phones and small tablets keep the bottom tab bar. Files: `dock.css`, `dock.js`, `app_base.html`.

## 4. Eight new interviewers
- Tunde (CTO), Marcus (CTO, scale-up), Camille (fashion creative director), Antoine (executive chef), Kelechi (COO) and three board members: Ngozi, Richard and Eleanor, each with a question bank, voice and a "Board" badge. They join the existing ten (18 built-in). Photos `img/i20.jpg` to `i27.jpg`. Which three are board members is a one-word change in `SEED` (`services/logic.py`) if you want different ones.

## Tests
- New: `tests/test_end_recovery_and_panel.py`, `tests/browser/run_gate_ready.py` (slow live connection, Enter locked, no connection after Enter), `tests/browser/run_end_fail.py` (finish keeps failing, then recovers). The three older browser harnesses (`run_flow/run_live/run_barge`) click the old lobby button and already failed before this change.
- 35 other tests fail in this environment both before and after this change (missing API keys and Django version differences); no new failures.

# Live interview repair (Dec 2026)

## Cause found
- `core/static/js/room.js`, `bargeIn()`: the statements `stopSpeech(); interrupted = true;` had been pasted onto the end of a `//` comment line, so they never ran. Pressing **Interrupt** (or speaking over the interviewer when "Let me interrupt" is on) started the candidate's answer but left the interviewer's audio playing, never tagged the answer as an interruption, and when the old audio ended the room restarted the answer window a second time. The candidate could not take the floor cleanly, which reads as "the live interview does not work".
- Reproduced in Chromium before the fix (interviewer audio still playing after Interrupt, `token` and `interrupted` unchanged) and confirmed fixed after.

## Changed
- `room.js`: `bargeIn()` restored (the two statements are on their own line again).
- `live.js`: the interviewer's speaker audio context is resumed if the browser starts it suspended, so Gemini Live voice is always audible.
- `views.py`: when the live voice token cannot be created, the real cause is written to the server log (`readywise.live`) instead of being swallowed.
- Added `tests/test_room_regressions.py` and `tests/browser/` (Chromium tests with fake camera and microphone, no Django or API keys needed; see its README).

## Not changed
The live engine, standard Groq voice flow, panel, scoring, fact-check, assessment stages, animated entry sequence, room awareness and the MediaPipe vision layer are untouched.

# ReadyWise is now a solo platform, with a new visual layer

## Removed: everything that let several people share one interview
- Models `TeamMember` and `TimeSlot`, and the columns `Workspace.scheduled_at`, `PrepTask.assignee` and `Session.lobby`. Migration `0024_remove_collaboration` drops them; `0025_align_finding_fields` only brings three `Finding` fields in line with the model.
- Services `team.py` and `lobby.py`, about twenty views and their URLs, the team page, the waiting room, the "who is answering" floor, the invitation and free/busy notifications, the countdown dial, the alarm and the AI call.
- The "Teammates" question in the new-interview flow, the Team button on the workspace page, the team script `team-room.js`, and all their CSS and tests.
- Interview scheduling is now one thing: the interview date. A passed date closes the room until you reschedule it.
- Investor pitch asks for the founders; hackathon presentation asks what you personally built. Both are prepared for one presenter.
- What still contains the word "team" on purpose: interview content such as the "teamwork" competency in scoring, a question about the team you would join, and forum domain names used by the research code.

## Added: the visual layer (`static/css/polish.css`, `static/js/motion.js`)
- Landing hero lit by a slow aurora and a dot-matrix field that wakes under the cursor; the hero demo window floats; the interview types scroll as a marquee.
- Cursor spotlight and edge glow on cards, 3D tilt with glare on interviewer portraits, magnetic call-to-action, button press ripple, soft cursor orb.
- Staggered scroll reveals, count-up for the big dashboard numbers, scroll progress bar, nav that tightens on scroll, animated progress bars, page-to-page transitions.
- Interviewer cards redesigned: portrait, role, personality, three focus areas and a difficulty meter.
- Everything is switched off by `prefers-reduced-motion`, on touch screens the hover effects are skipped, and nothing runs inside the interview room.

## Checked
- `python manage.py check` is clean. The test suite has no new failures; the 6 team tests and one button-label test that failed before are gone or fixed. The remaining failures were already there and come from the sandbox (no network, locked SQLite, stale expectations).

## Second pass: scrolling and design
- Fixed pages that could not scroll. A rule meant only for the logged-in app (where the main column scrolls on its own) was locking every page at desktop width, so the landing page, guide, sign-in and the new-interview wizard had nothing to scroll. It now applies only inside the app shell. The first-visit intro also trapped scrolling for up to nine seconds; any scroll, click, Esc or Space now ends it, and a safety check releases the page if an intro ever fails.
- Dashboard opens with a "mission control" hero: greeting, streak flame, one clear next move and an animated plan-progress ring.
- Landing page: numbers band with count-up, problem cards with icons, timeline with pulsing steps, and a closing call to action over a moving aurora.
- App-wide: soft light behind every page, glass header, page-enter animation, sliding sidebar indicator, numbered step badges, and a fade between pages in browsers without view transitions.

## Assessment stages (one interview, several assessments)

An interview is now a sequence of stages chosen by interview type and fitted to the length the user sets (`Workspace.duration`).
- `core/services/assessments.py` holds the stage catalogue (panel, behavioural, role skills, technical task, written work sample, system design, business case, prioritisation, presentation defence, rapid-fire, cross-examination, role-play, academic reasoning, oral defence) and the plan for each of the 11 interview types.
- `ASSESSMENT_TIER` (env, default `1`) controls the rollout: `1` = the first three stages per type, `2` = three or four more, `3` = every stage (the final shape). No code change is needed to move between tiers.
- The plan is stored once per session (`Session.stages`, migration `0026`), so changing the tier never reshuffles an interview already under way.
- Standard room: `agents.next_turn` adds the current stage's directive to the interviewers' prompt, sets a stage's hands-on task when the stage begins (`make_challenge(sess, fmt)`), and the room's top bar shows the stage. Rapid-fire stages cap answers at 45 seconds.
- Live voice room: `live.instruction` lists the parts; `POST /room/<pk>/live/stage/` announces each new part once and sets a task stage's task. The old single optional coding exercise still applies to one-part interviews.
- The lobby shows the parts and their minutes; the report lists which parts ran.
- Tests: `tests/test_assessments.py`, plus staged cases in `tests/test_live.py` and `tests/test_room_live.py`.

## Room awareness, part two: attention, screen sharing, hands, phones

New event kinds, all going through the existing engine (`env-core.js`, mirrored in `services/environment.py`) so they get the same debouncing, privacy rules, report section and scoring isolation:
- Browser attention: `tab_hidden`, `window_blurred` (timestamps come from the page's own events, so a hidden tab is measured exactly), and optional `screen_shared`. The shared picture is never analysed, recorded or uploaded; only that sharing was on, and for how long.
- Camera objects: `phone_visible`, `other_device_visible` (MediaPipe Object Detector, EfficientDet-Lite0: cell phone, laptop, tv).
- Hand gestures: raised hand, open palm, pointing, thumbs up, thumbs down, closed fist, middle finger (MediaPipe Hand Landmarker plus `gesture-core.js`, a landmark-geometry classifier tested in Node).
- A reading must persist for seconds before it becomes an event, so single noisy detections never do. The interviewer gets at most one neutral note at a time, 15 seconds apart (major events excepted).
- Interviewer notes (live voice and standard flow): sustained second person or phone = one neutral check-in question; tab/window away for 10+ s = invite to continue; raised hand = invite to speak; middle finger = observation that may be accidental, no interpretation. Nothing here is ever an accusation, and none of it reaches scoring.
- `vision-extra.js` loads MediaPipe Tasks Vision 0.10.14 and the two models from jsDelivr and Google storage in the candidate's browser. Self-host with `window.RW_VISION = { lib, wasm, hand, object }`. If they cannot load, the panel says "Not available here" and everything else runs as before.
- The room awareness panel gained rows for hands, phone/other screens, this page and screen sharing, and a "Share my screen" button.
- Tests: `tests/js/gesture.test.js` (synthetic landmark fixtures), `tests/js/env.test.js` (engine rules), `tests/test_environment.py`.

# Animated entry into the interview + true light/dark live room (Dec 2026)
- New entry sequence (`core/static/js/room-entry.js`, `css/room-entry.css`): check camera and microphone, face scan, tick what you want, enter. It sits over the original lobby (`#setup`), which stays as the source of truth: the sequence drives `checkDevices()`, `Vis.detect()`, the original checkboxes and `begin()`. If it cannot start, the original lobby shows.
- Face scan uses the real in-browser detector: brackets follow the face, a ring fills on each reading, three live checks (found, centred, light). No face found after 15 s offers Try again or Skip; skipping turns face tracking off.
- Step 3 cards are bound to the real checkboxes, with "Recommended" and "Keep it private" presets and the full notices one tap away.
- On Enter the panel "joins" one by one, the gate lifts, then the existing 3-2-1 countdown runs.
- Live room: `studio-room.css` forced navy in both themes. It now has two token sets, Daylight (light) and Night studio (dark). A colour-mode button was added to the live top bar and works mid-interview without reloading.
- All motion is off under `prefers-reduced-motion`.
