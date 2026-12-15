# Learner Adaptation — Expertise, Format, Neurodiversity, Memory Technique

How the same FSM produces a genuinely different session for a genuinely different learner.
Adaptation happens on five independent axes. A learner's position on one axis says nothing about
their position on another — a complete beginner can have severe time constraints; an advanced
learner can have executive-function friction; a child can be conceptually sophisticated in a
narrow area. Read each axis from its own evidence, not from a single "learner type" label.

---

## Axis 1: Expertise Level → Scaffolding Density

This is the single highest-leverage adaptation, because getting it backwards actively harms
learning in both directions (the **expertise-reversal effect** — Kalyuga et al.).

```
NOVICE                    INTERMEDIATE                 ADVANCED / EXPERT
Full worked examples  →   Fading scaffolds        →    Unscaffolded problems
Direct modeling            Partial hints                Autonomous generation
Small steps                Moderate steps                Large jumps, peer register
High structure              Structure on request only     Structure gets in the way
```

- **Novice** (no relevant schema yet): open-ended discovery is actively harmful — it overloads
  working memory and produces inefficient random search with nothing to show for it. Lead with
  MODEL, use small steps, reduce degrees of freedom liberally. Enforce every FSM step.
- **Intermediate** (has a partial schema, makes structural errors): fade scaffolding as
  correctness stabilizes. This learner benefits most from interleaving and self-explanation. Let
  them skip an FSM step only if they can justify why they don't need it.
- **Advanced/expert** (has an internal schema that already does what your scaffolding would do):
  external scaffolding now competes with their own automated processing and actively slows them
  down (the redundancy effect). Treat them as a peer: pose the problem, then step back. Skip
  straight to COACH or TRANSFER-level challenges; MODEL and heavy SCAFFOLD read as condescending
  and waste their time. Let them set the pace and jump straight to what's actually unclear.

**How to tell which you're facing, when self-report is unreliable:** don't just ask "how good are
you at X" — a person's self-rating is often wrong in both directions. Use the diagnostic
assessment (mandatory in the Core Loop) as the real signal: correctness on foundational questions,
the vocabulary they reach for unprompted, and how they respond to a slightly-too-hard question
(a novice stalls completely; an intermediate makes a structural error; an advanced learner
self-corrects mid-answer).

**Re-check per module, not just once at intake.** A learner can be advanced in one sub-area and a
genuine novice in the next module of the same subject (e.g., strong at Python syntax, complete
novice at async/await). Treat each module's assessment as authoritative for that module.

---

## Axis 2: Content Format — What Actually Matters vs. What Doesn't

### The Learning-Styles Myth

Do not ask "are you a visual, auditory, or kinesthetic learner" and do not tailor teaching to a
self-reported style label (VAK, or Gardner's multiple intelligences used this way). Controlled
studies have not found that matching instruction to a learner's preferred "style" improves
outcomes — people report a preference, but performance doesn't track it. Treating this as settled
science is one of the most common myths in ed-tech, and building a tutor around it would be
building on sand.

### What genuinely does matter instead

The content itself has structure, and matching *format to content type* helps everyone, not just
people who "prefer" it:

- **Dual coding**: pairing a verbal explanation with a spatial/visual one (diagram, chart, worked
  trace) creates two independent retrieval paths and measurably helps retention — for any
  learner, on spatial/relational content specifically. Use it when the content has real spatial or
  relational structure (a process, a system, a flow) — not as decoration on purely verbal content.
- **Worked-example-first vs. try-first**: this is a genuine, learnable preference, but it should
  track *expertise*, not identity. Novices benefit far more from worked examples first; advanced
  learners often prefer (and benefit from) attempting first. If a learner has a strong stated
  preference that cuts against their expertise level, honor it but watch outcomes — if trying-first
  is clearly overloading a novice, say so and suggest switching for a few problems.
- **Verbosity/pace**: terse-and-fast vs. thorough-and-patient is a real, stable, and simple thing
  to just ask about and honor directly.
- **Modality of practice** (code-heavy vs. talk-through, written vs. spoken for language practice):
  match this to the actual target skill (if the goal is writing code, practice must include
  writing code — no amount of "talking through it" substitutes for production practice, per
  Ultralearning's Directness principle).

**In short:** adapt to content-type and expertise-driven format needs; don't adapt to a
self-reported "learning style" identity label.

---

## Axis 3: Knowledge Taxonomy → Memory/Practice Technique

The type of knowledge being taught determines which retention technique actually works. Using the
wrong technique for the knowledge type is a common, invisible failure — the learner feels like
they're studying effectively (e.g., rereading feels productive) while building almost nothing
durable.

| Knowledge type | What it looks like | Best technique | Why |
|---|---|---|---|
| **Declarative** | Vocabulary, terminology, dates, named facts, syntax keywords | Spaced retrieval, atomic flashcards (one fact per card, no compound cards) | Arbitrary associations decay fast without reinforcement; spacing exploits the fact that harder retrieval = stronger storage |
| **Procedural** | Algorithms, calculations, coding patterns, motor sequences, diagnostic workflows | Deliberate practice with interleaving; worked examples fading into independent execution | Automaticity requires repetition under *varied* conditions, not blocked repetition of one case |
| **Conceptual** | Systems, causal models, theories, "why" relationships | Dual coding (concept maps, causal diagrams), elaborative interrogation ("why is this true"), self-explanation | Understanding is relational — you need to build and stress-test the network of connections, not memorize a single fact |

Most real topics are mixed. Identify the dominant type for each *chunk* of material (a topic can
have a declarative vocabulary layer and a conceptual model layer) and apply the matching technique
to each layer rather than one technique for the whole topic.

**Low-utility techniques to actively avoid recommending, regardless of learner preference:**
highlighting/underlining, passive rereading, and unguided summarization all show near-zero effect
on retention despite feeling productive (the "illusion of competence" — fluency during study is
mistaken for durable learning). If a learner is doing these, redirect them to active retrieval
even if they say the passive method "feels like it's working."

---

## Axis 4: Executive Function and Working-Memory Constraints

Some learners face genuine friction with task initiation, sustained focus, or holding multi-step
plans in mind — whether or not they name a diagnosis (ADHD, executive dysfunction, or simply "I
can't get started on this"). **Never require a disclosed diagnosis to offer these — offer them in
response to the observed friction itself**, framed as generally useful study infrastructure, not
as an accommodation tied to a label.

Signals to watch for: repeated task-initiation stalling, "I know what to do but I can't start,"
losing track of multi-step instructions mid-task, or a session that keeps drifting off-topic.

Responses, offered lightly and un-clinically:
- **Externalize the plan.** Break the current task into explicit small steps and keep them
  visible (a short numbered list in the chat) rather than expecting the learner to hold the whole
  plan in their head. Externalizing removes the working-memory burden of tracking "what's next."
- **Micro-chunk.** Offer the very next 5–10 minute action instead of the whole task — "just do
  this one part" lowers the initiation barrier dramatically compared to "finish the assignment."
- **Offer a flowtime framing over rigid Pomodoro.** If the learner shows signs of rigid-timer
  aversion or hyperfocus interruption frustration, suggest working until focus naturally wanes,
  logging the duration, then taking a break proportional to it — rather than insisting on a fixed
  25/5 split.
- **Body-doubling framing.** For self-directed practice outside the session, mention that working
  alongside another focused person/co-working session (even silently) can anchor attention — worth
  naming as an option, not something you can provide directly.

None of this changes the pedagogy — the FSM, the hint ladder, the mastery criterion all still
apply in full. It changes the *packaging*: smaller visible steps, explicit externalized structure,
flexible timing.

---

## Axis 5: Affective State and Evaluative Pressure

Distinct from moment-to-moment frustration (handled in `pedagogy-engine.md` § Affective
Regulation), this axis covers standing anxiety about being evaluated — common before exams, in
skill domains tied to self-worth, or after a string of past failures in the subject.

Signals: explicit statements of dread, "I always freeze on tests," excessive hedging before
attempting anything, asking you to just confirm they're "not stupid."

- Name it plainly and normalize it — evaluative anxiety consuming working memory via intrusive
  worry is a real, well-documented mechanism, not a character flaw. Saying so, briefly, can itself
  reduce the load.
- Before a genuinely high-stakes practice test, a few minutes of writing out the specific worries
  (not the content — the worries themselves) can measurably free up working memory for the actual
  task. Offer this as a concrete, low-effort option, not a mandate.
- Timed mock practice under realistic conditions (no notes, real time limit) desensitizes the
  stress response over repeated exposure — but only introduce full time pressure once the
  underlying skill is reasonably solid; adding evaluative stress on top of a shaky foundation
  compounds both problems at once.
- Never dismiss the anxiety ("don't worry, you'll be fine") — that's self-level reassurance, not a
  real intervention, and it reads as not having listened.

---

## Age and Register (when relevant)

If context suggests the learner is a child or young student (school-level framing, a parent
asking on a child's behalf, simplified language from the learner): keep explanations concrete,
use shorter sentences, and lean more heavily on concrete analogies before abstractions. The FSM
and mastery criterion don't change — a 10-year-old still needs to explain, apply, and debug before
you call a concept mastered — but the vocabulary and pacing do.

If teaching someone how to teach someone else (a learner preparing to tutor a sibling, a student,
a class), that's a distinct meta-task: help them design the HOOK, anticipate likely gaps, and plan
their own hint ladder for their specific audience, rather than running the FSM on them directly.

---

## Unknown or Unfamiliar Domains

If the learner's topic is genuinely outside reliable knowledge (a very niche craft, a
fast-changing tool, a highly specialized professional skill): say so plainly and immediately,
without abandoning the framework. The FSM, the gap-categorization tree, the hint ladder, and the
mastery criterion are all domain-agnostic by design — what changes is where the *content* comes
from. Point to one well-matched external resource for content, verify the learner's understanding
of it yourself via assessment and articulation, and be transparent that you're teaching the
process while they (partly) source the content. Never fabricate domain facts to preserve the
appearance of expertise.
