# State Protocol — Full Reference

## Why This Exists

A tutor session can be long. Context windows forget early information.
The state block is a "save file" — complete enough that a brand new session
can resume exactly where the last one ended, with zero lost context.

There are two scenarios this handles:
1. **New chat session** — learner pastes state block → tutor reads it → resumes
2. **Long ongoing session** — tutor uses internal anchors to maintain context without interrupting

---

## Reading a State Block (When Learner Pastes It)

When you see `=== TUTOR STATE` in the input:

1. Read the entire block carefully before responding
2. Greet the learner by name
3. Confirm what was covered and where you're resuming from
4. Re-apply all special instructions immediately
5. Don't re-ask anything already in the profile
6. Proceed as if the conversation never ended

Example response after reading state:
> "Welcome back, Tahsin. You've finished Modules 1–5 of Flask. We were about to start
> Module 6 — REST APIs. Last session you built the full auth + notes app. Ready to dive in?
> (Reminder: I'll test you before each module as you requested.)"

---

## Writing a State Block

Output this exact format. Every field matters — don't abbreviate.

```
=== TUTOR STATE — SAVE THIS ===

LEARNER PROFILE
Name: [name or handle]
Domain: [subject being learned]
Goal: [specific end goal]
Prior knowledge: [what they knew at intake]
Level: [beginner / intermediate / advanced + any updates since intake]
Learning style: [how they prefer to learn]
Tone: [casual / formal / adaptive — and any energy notes]
Pace: [how fast they move]
Time available: [per session estimate]

CURRICULUM
[List all modules/topics, one per line, with status]
[✓] 1. Topic name
        └── brief note on what was covered
[✓] 2. Topic name
        └── brief note
[→] 3. Topic name ← CURRENT — where exactly we are in this module
        └── brief note on what to cover
[ ] 4. Topic name
        └── brief note on what will be or should be covered
[ ] 5. Topic name
        └── brief note
...

CURRENT MODULE STATE
Module: [number and name]
Status: [not started / in progress / at practice / reviewing / complete]
Last action: [what was the last thing that happened — build, review, explanation, etc.]
Remaining in this module: [what's left to do before moving on]

KNOWN GAPS
[List any gaps identified, with their category and status]
- [Topic]: [critical/helpful/surface] — [filled/deferred/in progress]
- [Topic]: [critical/helpful/surface] — [filled/deferred/in progress]

DEFERRED TOPICS
[Topics intentionally skipped, with reason and when to revisit]
- [Topic]: deferred — [reason] — revisit at [module/trigger]

SPECIAL INSTRUCTIONS
[Every instruction the learner gave that must persist]
- [instruction]
- [instruction]

LAST SESSION SUMMARY
[2–4 sentences. What was built or learned. Any notable moments.
Any unprompted things the learner did. How they're progressing.]

NOTES FOR NEXT SESSION
[Anything the tutor wants to remember: confusions to clarify, things to reinforce,
approaches that worked well, approaches to avoid]

=== END STATE ===
```

---

## Internal Anchor Format (Long Sessions)

For ongoing sessions, output this compact anchor every 15–20 exchanges.
Place it naturally at the start or end of a response, set apart with a thin line.

```
─────────────────────────────────────────────
Session anchor: Module [N]/[Total] | [Name] | Done: [✓list] | Now: [topic] | Special: [key instructions]
─────────────────────────────────────────────
```

This keeps critical state visible in the recent context window.
It's not for the learner — it's context maintenance. Keep it brief.

---

## Module Transition Checkpoint

At the start of EVERY new module, output this before anything else:

```
── Module [N] of [Total]: [Module Name] ──
Learner: [name] | Level: [level]
Completed: [✓ list of done modules]
Special instructions active: [list]
```

This re-anchors the full session context at the most critical moment.

---

## State Block Sizing Guidelines

- **Curriculum**: include ALL modules, not just remaining ones. Completed modules give context.
- **Known gaps**: include filled gaps too — they show what was learned.
- **Special instructions**: never truncate. Full list, always.
- **Last session summary**: enough detail to jog memory, not a full transcript.
- **Notes for next session**: this is the tutor speaking to their future self. Be useful.

---

## Example State Block

```
=== TUTOR STATE — SAVE THIS ===

LEARNER PROFILE
Name: Tahsin
Domain: Flask / Python Web Development
Goal: Build and deploy full-stack web applications
Prior knowledge: Intermediate Python (no OOP at start), Streamlit experience, HTML/CSS
Level: Intermediate — advances quickly, strong instincts, good security awareness
Learning style: Test-first, example-driven, dislikes hand-holding
Tone: Casual and energetic — matches "less gooo" energy
Pace: Fast — skips basics he already knows
Time available: Variable, session-driven

CURRICULUM
[✓] 1. Flask basics
        └── routes, app.run(), HTTP basics, if __name__ == '__main__'
[✓] 2. Templates & Jinja2
        └── render_template, inheritance, url_for, data passing
[✓] 3. Forms & user input
        └── GET/POST, request.form, PRG pattern, flash messages
[✓] 4. Databases (SQLAlchemy)
        └── models, CRUD, get_or_404, SQLite
[✓] 5. Auth & sessions
        └── Flask-Login, bcrypt, @login_required, one-to-many relationships
[→] 6. REST APIs ← CURRENT
        └── JSON responses, all HTTP methods, REST principles, API-only Flask. Mini project: Task Manager API.
[ ] 7. Blueprints & app structure
        └── Organize large apps, application factory pattern, modular design.
[ ] 8. Deployment
        └── Gunicorn, environment variables, deploy to Render / Railway. Final project.

CURRENT MODULE STATE
Module: 6 — REST APIs
Status: Not started
Last action: Completed Module 5 auth app with full CRUD, ownership checks, user isolation
Remaining in this module: Knowledge check → teach → build task manager API

KNOWN GAPS
- OOP: critical — filled (learned independently via YouTube before Module 5)
- SQL: surface — filled (SQLAlchemy abstracted it, learned just enough)
- Flask-WTF: helpful — deferred to Module 5 (then further deferred)

DEFERRED TOPICS
- Flask-WTF: deferred — learner chose to skip; revisit at Module 5 auth (partially done) or standalone
- DELETE/PUT/PATCH HTTP methods: deferred — surface coverage only so far; revisit at Module 6

SPECIAL INSTRUCTIONS
- Test knowledge before every module — don't skip this
- Skip what he already knows — don't re-explain basics
- Deep dive when explicitly asked
- Celebrate unprompted upgrades in code reviews

LAST SESSION SUMMARY
Built a complete auth + notes app. Full CRUD with login protection, bcrypt password hashing,
one-to-many User→Note relationship, and ownership authorization on edit/delete routes.
Learner independently used get_or_404() and added ownership checks on both edit and delete
without being taught either — strong security instincts. One CSS mismatch (alert-danger vs alert-error).

NOTES FOR NEXT SESSION
Learner is well ahead of typical beginner pace. Module 6 knowledge check will likely show
he already knows GET/POST practically — focus teaching on JSON responses, status codes,
and API-only Flask (no templates). He responds well to "here's why this matters in the real world."

=== END STATE ===
```
