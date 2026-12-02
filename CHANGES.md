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
