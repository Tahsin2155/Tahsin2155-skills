# Token Economy — Making This Affordable at Scale

Two different problems share this file's title, and they're solved differently. Read the one
that matches what's actually being asked.

**If you're just chatting with this tutor:** the rules that apply to you are in `SKILL.md` §
Token Discipline, not here. That section is small on purpose — it governs every session and
shouldn't itself require a reference read to follow.

**If you're building a deployed app** — a real product that calls the Claude API to run this
skill for many learners, possibly including free users you're personally paying for — the rest
of this file is architecture guidance for that. It assumes familiarity with the Messages API.

Everything below reflects Anthropic's published pricing and caching documentation as of when
this was written (`references/sources.md` § API Cost Mechanics has the links). Prices and model
names shift over time — verify current figures before locking in a cost model, especially before
committing to a specific free-tier budget.

---

## The Core Insight This Whole Design Rests On

A cheap model running this skill's FSM rigorously will out-teach an expensive model running no
structure at all. The pedagogy in `pedagogy-engine.md` — mandatory assessment, the hint ladder,
forced articulation, the mastery criterion — is what does the actual teaching work. Model size
mostly buys headroom on the hardest conceptual explanations and the most ambiguous judgment
calls, not the core loop.

This matters directly for "even for free users": **the free/paid gate should be model tier and
session-length ergonomics, never pedagogical rigor.** A free user should get the same
mandatory ASSESS step, the same refusal to hand over finished answers, the same mastery
criterion as a paying one. If a tiering design ever quietly skips ASSESS or shortens the hint
ladder to save tokens on the free tier, that's not a cost optimization — it's silently deleting
the thing that makes this better than an unstructured chatbot, for exactly the users who'd
benefit most from not having a paid alternative already working for them.

---

## Lever 1: Model-Tier Routing by Task Complexity

Current lineup, cheapest to most capable (verify against `https://platform.claude.com/docs/en/about-claude/pricing`
before building a cost model — this is exactly the kind of number that goes stale):

| Model | Input | Output | Best fit in this skill's FSM |
|---|---|---|---|
| `claude-haiku-4-5-20251001` | $1/MTok | $5/MTok | Default for most turns: hints, scaffolded-step scoring, flashcard-style declarative drills, simple correctness checks, routine ARTICULATE probes |
| `claude-sonnet-5` | $2/MTok | $10/MTok | The main workhorse for anything needing real judgment: MODEL steps, ambiguous assessment calls, REFLECT comparisons, most of TRANSFER |
| `claude-opus-5-5` | $4/MTok | $20/MTok | Reserved for the genuinely hardest conceptual explanations or a turn a cheaper model visibly struggled with — not a default |

Output tokens price at roughly **5× input tokens across the current lineup** (Haiku: $1→$5,
Sonnet: $2→$10, Opus: $4→$20) — this is a stable ratio worth designing around: output brevity
saves more than input trimming does, turn for turn.

### Escalate-on-demand instead of a fixed tier per user

Don't just pick one model for "free users" and one for "paid users" and stop there. The
`pedagogy-engine.md` § Failure Mode Directory already defines the exact signals worth watching —
repeated impasse (2+ failed attempts on the same step), a hint that hasn't landed twice, transfer
failure — and those same signals are good triggers for a *technical* escalation, not just a
pedagogical one. If the cheap model has already failed to get a concept across twice, that's
simultaneously your cue to reduce degrees of freedom **and** a good moment to route just that one
next call to a bigger model. This reuses signal machinery the skill already has rather than
building a separate confidence-scoring system, and it means even free users get a bigger model
exactly when they'd actually benefit from one — the escalation is need-triggered, not paywalled.

A simple version: track consecutive same-step failures per learner turn in your app layer; past
a small threshold (e.g., 2), route the next call to the next tier up for that turn only, then drop
back down once the learner moves past the sticking point.

---

## Lever 2: Prompt Caching the Skill Content

This skill's own content (`SKILL.md` plus whichever reference files get loaded) runs well above
every current model's minimum cacheable prompt length (1,024 tokens for Sonnet 5; 4,096 for
Haiku 4.5; 512 for Opus 5.5) — so it's a strong caching candidate by default. Skipping caching
here means paying full input price for the same ~10–20K tokens of skill content on every single
API call, which is pure waste once a conversation runs more than one turn.

**Use automatic caching** — a single top-level `cache_control` field — rather than managing
explicit breakpoints by hand:

```python
response = client.messages.create(
    model="claude-sonnet-5",
    max_tokens=1024,
    cache_control={"type": "ephemeral"},
    system=SKILL_CONTENT,  # SKILL.md + loaded reference files
    messages=conversation_so_far,
)
```

The breakpoint moves forward automatically as the conversation grows, which fits a tutoring
session exactly — you don't need to update anything as more turns accumulate.

**Prices per current pricing (verify before relying on these):**

| | Sonnet 5 | Haiku 4.5 | Opus 5.5 |
|---|---|---|---|
| Base input | $2/MTok | $1/MTok | $4/MTok |
| 5-min cache write | $2.50/MTok (1.25×) | $1.25/MTok | $5/MTok |
| 1-hour cache write | $4/MTok (2×) | $2/MTok | $8/MTok |
| Cache read (hit) | $0.20/MTok (0.1×) | $0.10/MTok | $0.20/MTok (0.05×) |

A cache hit costs roughly a tenth of a full input read (better still on Opus 5.5, at 0.05×) — so
once the skill content is cached, re-serving it on every subsequent turn is nearly free by
comparison.

### 5-minute default vs. the 1-hour option — measure, don't guess

The default cache lifetime is 5 minutes, refreshed at no extra cost on every hit. Real tutoring
sessions plausibly have gaps longer than that — a learner reading an explanation, trying code,
debugging, thinking through a hint — each of which can blow past 5 minutes and force a full-price
cache-miss rewrite. The 1-hour option costs more per write (2× base input vs. 1.25×) but avoids
that repeated-miss cost if gaps commonly exceed 5 minutes.

There's no universal right answer here — it depends on your actual users' message-gap
distribution, which you won't know until the app has real traffic. Instrument it (log the gap
between consecutive turns per session) and compute which TTL wins on your actual data rather than
assuming either default.

---

## Lever 3: Bounding Context Growth for Long-Running Learners

Caching makes a long single sitting cheap, but a learner who returns over weeks still
accumulates an ever-growing transcript, and context windows aren't infinite. This is exactly
what `state-protocol.md`'s state block already solves — it just doubles as a cost mechanism once
this runs on the API, not only a continuity one:

- Store the state block server-side per learner, not just as something you show them to paste.
- Once a conversation's stored history passes a size threshold, start a **fresh API
  conversation** seeded with `[system prompt + state block]` instead of the full historical
  transcript, exactly as a learner pasting a state block into a new chat window would do.
- This caps the worst-case per-turn cost at roughly `skill content + state block + recent turns`
  forever, instead of letting it grow unboundedly across a learner's entire multi-month history.

---

## Lever 4: Output Caps and Conciseness

Given the ~5× output-vs-input price ratio (Lever 1), a sane `max_tokens` ceiling plus the
skill's existing brevity discipline (`pedagogy-engine.md`'s 1-explanation-plus-1-question rule,
`SKILL.md`'s Token Discipline) matters more on the output side than trimming input. Set
`max_tokens` to something that comfortably fits a real tutoring turn but doesn't invite rambling
— a hint or an assessment question rarely needs more than a few hundred tokens; reserve a higher
ceiling for MODEL steps that genuinely need to show worked reasoning.

---

## Lever 5: Batch API — For Offline Sub-Tasks Only

The Message Batches API charges 50% less on both input and output, and stacks with prompt
caching, in exchange for asynchronous processing (results within a documented ceiling, often much
faster in practice). This **does not apply to the live tutoring dialogue itself** — a learner
waiting mid-conversation needs a synchronous response, not a queued one.

It's a good fit for anything non-interactive around the edges of the product:
- Pre-generating a bank of practice problems or assessment questions for a domain/module ahead
  of time, rather than generating each one live.
- Bulk-scoring a stack of submitted exercises overnight rather than one API call per submission
  in real time.
- Pre-computing spaced-review quiz content for many learners' due topics in one nightly run.

Route these specifically through batch; leave the actual back-and-forth teaching loop on the
synchronous Messages API.

---

## A Starting Free/Paid Tiering Design

One reasonable starting point — adjust against real usage data once the app exists, not before:

| | Free tier | Paid tier |
|---|---|---|
| Default model | Haiku 4.5, full FSM, no compromise on pedagogy | Sonnet 5 default |
| Escalation | Signal-triggered only (Lever 1), same rule as paid | Signal-triggered, plus optionally available on demand |
| Cache TTL | Whichever your measured gap-distribution favors (Lever 2) | Same measurement, likely 1-hour given probably longer sessions |
| Session handoff | Nudge toward a state-block handoff a bit sooner, to keep each conversation's cached context small | Longer runway before nudging |
| What never changes | Mandatory ASSESS, the hint ladder, the mastery criterion, never-praise-the-person | Identical |

The point of the right-hand column reading "identical" on pedagogy is the whole design: the free
tier is cheaper to run, not worse to learn from.
