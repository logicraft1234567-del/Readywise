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
