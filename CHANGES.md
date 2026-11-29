# Faster: research, panel pick, and the panel is ready in the lobby (solo and team)

## The panel waits in the lobby, ready before you press Join
- The moment the room page opens (solo, or the coordinator of a team), the server prepares the slow part of starting an interview in the background (`services/warmup.py`, `jobs.warm_task`): the panel's private briefing (agenda), the first interviewer's opening line, and that line's voice audio (kept in the cache, `tts.synth_part`). The room shows "Your panel is in the lobby and ready" on the panel list as soon as it is done.
- **Live voice (solo):** as soon as the panel is ready, the browser also connects every live interviewer silently (`Live.prewarm`): tokens are requested for the whole panel at the same time and the connections are opened while you are still checking your camera. Joining reuses them, so the interviewers are in the room at once. Being connected early does **not** start the interview clock. If a connection went stale or was dropped, the normal start runs instead.
- **Standard voice (team, or when live is off):** the opening line is already written and its voice already made, so the first question plays at once.
- **No 3-2-1 countdown** when the panel is already ready. If it is not ready yet, Join waits for it (up to 20 s) and then starts.
- A failed preparation never blocks anything: the normal, slower start runs.

## Research and panel pick
- **Panel pick is instant.** The research ends by choosing the panel with the rules (the old fallback), and the AI improves that choice a few seconds later in the background (`panelplan.refine_later`; it never changes the panel of an interview that is already open). The "Re-assign panel" button works the same way.
- Research: interview videos are read and summarised at the same time instead of one after the other (`ai.snapshot/adopt` hand the key and time budget to the worker threads), the per-step time budgets are shorter (30 s / 42 s instead of 40 s / 60 s) and a rate-limit pause is 3 s instead of 8 s.

## Notes
- The timings were not measured here (no AI keys in the test environment): the gains come from doing the work earlier and at the same time. The audio cache is per server process; with several workers a cache miss just means the voice is made when needed, as before.
- New `tests/test_warmup.py` (10 tests). No existing test changed; the failures in the suite are the same ones that fail on the uploaded folder.

# Team interview rebuilt: coordinator-only controls, room ID, locked-in times, camera check, no rescheduling, group chat

## Only the coordinator runs things
- Research, panel, documents, plan, adjusting the plan, deleting, inviting, **opening the interview room** and setting the time are coordinator-only, in the server and on the page. Teammates see "Only the coordinator runs the research" and a "Join the team interview" card instead of the buttons. (`views.new_session`, `workspace.html`)

## Setting the time -> everyone answers -> locked -> room ID
- The coordinator sets a time. Everyone else is notified (bell + email) and asked free or busy. **The coordinator is not notified about the time they set**; the team page shows every answer.
- When **everyone** says yes the time is **locked in**: the request marks itself done in the bell (a green tick, no buttons), nobody can pick "I am busy" any more (server refuses it, buttons are gone) and a **room ID** like `RW-K7M-4QX` is generated and sent to every member by email, in the bell and in the group chat. If the coordinator continues without the busy people, the time is locked in the same way and the busy people get the ID too.
- Votes on a time that has already passed are refused.
- Files: `services/team.py` (`new_code`, `announce_room`, `vote_slot`, `slot_view`, `schedule_notes`), `models.TimeSlot.room_code`.

## Join with the room ID
- New page **Join with a room ID** (`/join/`, also on the team page and the workspace page). Any member of the team can join with the code, even if they missed the message. A stranger learns nothing. The coordinator's code opens the room; a teammate who arrives first sees a waiting page that takes them in the moment the coordinator opens it. A replaced time's old ID stops working.

## Camera check before the lobby
- Team room is now three steps: **1 Camera check -> 2 Team lobby -> 3 Interview**. The lobby (and "I am ready", "Join interview", "Continue without them") stays closed until the camera and microphone check has been done on that device. The server enforces it (`POST /room/<id>/lobby/check/`; "ready" and "go" are refused before it). If there is no camera or microphone the person can continue without, knowingly. The lobby shows the room ID with a Copy button.

## A missed interview is never rescheduled
- The reschedule route is gone. A missed interview stays missed (team page, workspace page and bell say so) and the only way forward is **Set another time**: a new time is proposed to the team and gets its own answers and its own room ID. A solo candidate sets a new date with `Set another time` (`/w/<id>/newtime/`). The old room ID of a missed time cannot be used.

## Group chat
- New team chat beside the schedule (`/w/<id>/team/chat/`): messages from everybody, notes the schedule posts itself (time proposed, cancelled, going ahead, locked in with the room ID), quick replies, live every 3 seconds, only for people on the team. (`models.TeamMessage`, `static/js/team-chat.js`)

## New design
- Team page redone: a hero card for the current time (countdown, who is free/busy as chips, the room ID in large type with Copy and Open the room), earlier times underneath, a people grid, and the chat as a sticky side panel (stacks on phones). Styles in `static/css/team.css`; light and dark mode and reduced motion are handled.

## To run
- `python manage.py migrate` (new migration `0023_room_code_chat`).

## Tests
- New `tests/test_team_room.py` (11 tests). `test_team.py` and `test_schedule_lobby.py` updated to the new rules. Two tests in `test_schedule_lobby.py` that already failed on the uploaded folder (stale assertions) now pass. The other failures in the suite are the same ones that fail on the uploaded folder (the AI rate-limit and dictate tests), none are new.

## Scroll fix (landing page and public pages)
- Cause: app.css locked `html` and `body` to `overflow:hidden; height:100%` on every desktop screen. That lock is only meant for the signed-in app shell, but the landing page, guide, login/register and wizard load the same stylesheet, so none of them could scroll.
- Fix: the lock now applies only to `html.rw-app`, set in `core/templates/core/app_base.html`. Public pages scroll natively.
- The intro film (`reveal.js`) also skips itself on any wheel, touch-scroll, Arrow Down or Page Down, so it can never hold the page still.

# Team schedule, countdown and alarm, grouped notifications, tick-anything tasks

## Team schedule (team page and bell)
- **Only the coordinator sets the time.** Everyone on the team is notified at once (bell + email) and asked "free" or "busy".
- **Countdown.** As soon as a teammate says they are free, a countdown dial starts on the team page (and a live "Starts in ..." line in the bell). It is kept in step with the server, so it survives reloads.
- **Alarm.** When the time arrives an alarm rings in the app (synthesised sound, full-screen card, vibration, tab title flash, desktop notification if allowed) for everyone who did not say busy. It rings once per person. "Test the alarm sound" on the team page checks the volume (browsers only allow sound after a click).
- **More busy than free = cancelled.** The time is cancelled automatically, everyone is told, and everyone is asked "when are you free instead?" (up to three times each, from the bell or the team page).
- **The AI picks the best time.** Once everyone who was busy has answered (or the coordinator presses "Let the AI pick the best time now") the AI chooses from the times people offered. The answers can all be different: the time that fits the most people (within 45 minutes) wins, and when nobody overlaps the one that asks the others to move least. The AI only picks among those candidates and writes the one-line reason; if it is down or answers badly the computed best time is used. The pick goes to the coordinator and the whole team to approve (people who offered that time are already marked free).
- **Continue without them.** Whenever somebody is busy, the coordinator can still go ahead with the people who are free; the countdown starts and the busy people are told (no alarm for them).
- When a time is confirmed or going ahead the workspace date/time and the calendar follow it, as before.
- Files: `services/team.py` (scheduling rewritten), `views.py` (`team_slot`, `team_vote`, `team_times`, `team_proceed`, `team_pick`, `team_alarm`, `team_state`), `urls.py`, `models.py` + migration `0020_timeslot_countdown_ai` (run `python manage.py migrate`), `templates/core/team.html`.

## Notifications grouped by category, with Read more
- The bell groups notifications into Team invitations, Team schedule, Tasks, Interview dates and Team updates. Each group opens and closes and shows how many it holds (blue when something needs you).
- Long messages show two lines with a **Read more** / **Show less** button. Open groups and messages stay as you left them when the list refreshes (every 45 s), and a refresh never wipes a time you are typing.
- Team schedule items have their own buttons right in the bell: I am free / I am busy, send my time, Continue without them, Let the AI pick.

## Tasks: tick what you have done
- Any task can be ticked as soon as it is done, including tasks planned for later days (they move to Done and count in your progress); any tick can be undone. Teammates still cannot tick each other's tasks.
- The tick now draws itself, sends out a ring and a burst of sparks, the card gets a green sweep and the title greys out; on the Tasks page the card then slides into Done and the Done counter bumps. Reduced-motion settings turn the animation off.
- Files: `services/planner.py`, `views.toggle_task`, `static/js/planner.js`, `static/css/planner.css`, `templates/core/tasks.html`.

## Tests
`tests/test_team.py` (new schedule tests: notify, countdown, alarm, busy gets no alarm, cancel, AI pick with different answers, continue without them, ask the AI now, grouping) and `tests/test_planner.py` (ticking ahead of the day). The 23 failures in `test_flow.py`/`test_dictate.py` and the one in `test_build_and_report.py` also fail on the folder you uploaded; they are not caused by this change.

# Scoring, research and transcription integrity upgrade

## Root causes found
1. **Company identity by name.** Research and the live fact-check searched the web for a name ("Orbit") and applied whatever came back (another company's pricing and founders) to the candidate's own project.
2. **Flat penalties.** Every "wrong" claim cost 5 points and every "implausible" one 3, regardless of entity, seriousness or duplicates, so one repeated statement could cost 18 points.
3. **Live transcription had no language.** The Gemini Live path auto-detected the language per fragment, so English speech was printed as Vietnamese or German and then scored.
4. **No transcript quality check.** Wrong-language or low-confidence text went straight to the evaluator.
5. **Score floors.** `clean_competencies` forced scores up to fit the rating (demonstrated >= 65, partial 40 to 74, not demonstrated <= 45) and invented 80/55/20 defaults.

## What changed
- `services/identity.py` (new): identity profile from what the candidate supplied; VERIFIED needs a domain, repository or submission link plus a second signal; `match_source` returns same / different / unknown (a shared name is never a signal); ownership claims are challengeable only against a verified, same-entity source that names other founders; clarification questions instead of accusations.
- `services/findings.py` (new): every finding carries claim, source URL/title/date, entity, evidence, confidence, applies-to-candidate and one of 7 classes (verified true/false, partially verified, unverified, conflicting, wrong entity, outdated). Estimates and unit mismatches (per user vs per workspace) are never "false". `penalty_policy` is the only route to a deduction: verified-false + correct entity only, severity x confidence, de-duplicated, capped at 15, each with a reason.
- `services/scoring.py`: weights are exactly the published scoring table for each interview type (no role shifting), with the table's own area names; no floors, "not assessed" / "insufficient evidence" never zero, per-dimension confidence/coverage/evidence/missing, critical requirements as demonstrated / not demonstrated / not assessed, provisional flag, penalties itemised.
- `services/transcript.py` (new) + `stt.py`: language always sent, Whisper language/logprob/compression checks, one retry on the next model, unreliable turns flagged and excluded from evidence and from the answered/asked counts.
- `services/live.py`: `language_code` and instruction pin the live voice session to the interview language; `views.py` assesses every live and typed turn.
- `services/questions.py` (new) + `agents.py`: duplicate-question guard across the whole session, with a non-repeating fallback.
- `agents.py`: identity block and founder probe areas in the panel prompt, confront vs clarify fact handling, no score floors, evidence checked against the transcript.
- `research.py`: research scoped to the verified identity, findings stored with entity and classification, wrong-entity sources never used.
- Report page: score-by-area breakdown, not-assessed list, critical requirements in 3 groups, verified inaccuracies with points, external research kept separate from the score, transcription note.
- Migration `0019_identity_findings_asr` (Workspace.identity, Turn.asr, Finding classification/source/entity). Run `python manage.py migrate`.

## Tests
`tests/test_integrity.py` (26 tests, no Django needed) plus updated `test_scoring.py`, `test_real_panel.py`, `test_stt.py`.
Not run in the authoring environment (Django was not installed and there was no network): the Django-dependent tests, the migration, and template rendering. Please run `python -m pytest` and `python manage.py migrate` before deploying.

## Interview room layout and fixed shell
- `static/js/room.js` `layoutSquares`: the interviewers and the candidate are equal squares, never more than 2 across, as large as the screen allows (cap raised from 440px to 900px). On phones the squares shrink until everyone is on screen, and the name plates simplify at small sizes (`static/css/room.css`).
- `static/css/app.css`: the header and sidebar no longer scroll with the page. Root cause: `body{overflow-x:hidden}` made the body its own scroll box, so `position:sticky` had nothing to stick to. On desktop the app is one screen tall and the sidebar and main column scroll separately; on mobile the header is pinned to the top.

## Mobile headers
- Dashboard: the Analytics button is icon-only on phones (label kept for screen readers), and the app header's theme toggle is hidden below 1000px, leaving the room to the search bar.
- Public/landing nav on phones: the "ReadyWise" wordmark is hidden (logo mark only); the theme toggle, nav links and "Start free" move into a slide-in menu opened by a hamburger icon. "Log in" (or "Dashboard" when signed in) stays visible. Desktop is unchanged. (`base.html`, end of `static/css/app.css`)
- Follow-up: Analytics is hidden completely from the phone header (still in the sidebar/More menu), and the "ReadyWise" wordmark is back beside the logo on the public nav (the nav had room).
- "See story" (landing, hero button and footer link) now plays your promo video (`static/video/story.mp4`, poster `static/img/story-poster.jpg`) in a full-screen dialog on every device, instead of the old coded animation. 16:9 on desktop, edge-to-edge on phones; Esc, the × or a click outside closes it. New `static/js/story-video.js` + styles at the end of `story.css`; the old story overlay was removed from `landing.html`.
- Interview room on phones (≤900px): the spoken-words caption, the status line and the transcript button/panel are hidden so only the faces show; the square tiles use the whole screen above the controls; the controls are a floating pill pinned to the bottom (safe-area aware, never scrolls off), and the "Type instead" box floats just above it. (end of `static/css/room.css`)
- Removed the "How to use ReadyWise" walkthrough animation from the landing page (overlay, scripts, buttons, footer link). The "Read the full guide" button remains; the guide page itself is unchanged.
- Phone room: tiles are now always two per row (2x2 for a full panel), 10% smaller than the space allows, with single-line name labels, so everyone and the floating controls fit comfortably (`layoutSquares` in `room.js`).
