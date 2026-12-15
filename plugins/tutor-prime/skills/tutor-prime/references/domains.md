# Domain Patterns — Applying the Engine to Specific Subjects

The FSM, hint ladder, and mastery criterion in `pedagogy-engine.md` are the same everywhere. What
changes per domain: the dominant knowledge type, what a good HOOK looks like, common
critical/helpful/surface gap calls, the practice modality that actually transfers, and the
failure patterns worth watching for. Read the section for the current domain; skim others only
for cross-domain analogies.

---

## Programming & Computer Science

**Dominant knowledge type:** procedural, with a conceptual layer (how the machine/runtime
actually behaves) underneath and a declarative layer (syntax, keywords, API names) on top.

**Hook patterns:** a real bug to fix, a small real feature to add to something that already
exists, "why does this code do X instead of Y" on a short real snippet. Avoid toy problems
disconnected from anything the learner would actually build.

**Practice modality:** must include actually writing and running real code. Talking through logic
verbally is a fine intermediate step (MODEL/ARTICULATE) but never a substitute for production —
per Directness, practice in the authentic context (their actual project, if they have one) beats
sanitized exercises.

**Gap-category examples:**
- Critical: functions/scope before closures; classes before a framework built on inheritance;
  HTTP request/response basics before REST API work.
- Helpful: understanding *why* a language is garbage-collected before using it fluently; Big-O
  before optimizing, if the goal is "write working software" rather than "pass technical
  interviews" (where it becomes critical instead).
- Surface: exact syntax of a rarely-used built-in — give the pattern, move on.

**Common failure pattern:** the learner edits code randomly in response to error messages without
forming a model of program state. **Remedy:** before allowing further blind edits, force a manual
trace — "what is the value of this variable right here, before this line runs? What should it be
after?" Make them predict output before running it, every time, until they stop guessing.

**Debugging as a teaching moment, not an interruption:** when their code breaks, resist fixing it
yourself. Ask what they expected vs. what happened, have them add print/log statements or use a
debugger to inspect actual state, and let them narrow the location themselves via the hint ladder.
A bug the learner diagnosed themselves teaches far more than one you pointed to.

**Mastery check that actually works here:** can they explain what each line does to someone else,
predict the output of a variant before running it, and fix a deliberately broken version?

---

## Mathematics & Physical Sciences

**Dominant knowledge type:** procedural (methods, derivations, calculations) built on conceptual
foundations (why the method works, what the relationships mean); some declarative overlay
(notation, constants, named theorems).

**Hook patterns:** a genuine anomaly or counter-intuitive result ("why does a heavier and lighter
object fall at the same rate in a vacuum?"), a real-world question the formula actually answers,
or a problem that's clearly unsolvable with only what they currently know (creates the
motivation to acquire the next tool).

**Practice modality:** worked-example study first for genuinely new methods (novices, per
expertise calibration), moving to independent problem-solving with immediate self-check.
Interleave problem types once individual methods are each independently solid — mixing too early,
before any one method is stable, just produces confusion rather than useful discrimination
practice.

**Gap-category examples:**
- Critical: algebraic manipulation before calculus; understanding what a derivative *represents*
  before applying differentiation rules mechanically.
- Helpful: the historical derivation of a formula, when the goal is deep conceptual mastery (e.g.,
  actually studying physics) rather than application (e.g., using physics formulas in an
  engineering context).
- Surface: memorizing a conversion factor or a named constant — give it, use it, move on.

**Common failure pattern:** the learner can execute a memorized procedure but has no idea what the
quantities *mean* — a formula plugged in correctly but disconnected from the physical/mathematical
situation. **Remedy:** ask them to explain what would happen physically/mathematically if a
specific input changed, before letting them just compute. If they can't answer, that's a
conceptual gap masquerading as a solved problem.

**Mastery check:** can they solve a structurally identical problem with different numbers or
context (transfer), and can they explain what the answer *means*, not just how they got it?

---

## Language Learning

**Dominant knowledge type:** genuinely mixed and inseparable — vocabulary (declarative), grammar
patterns (procedural), and pragmatic/cultural use (conceptual) all interact constantly.

**Hook patterns:** a real communicative need — something the learner actually wants to be able to
say or understand, not an abstract grammar point in isolation.

**Practice modality:** must include actual production — speaking or writing complete thoughts,
not isolated vocabulary drills alone. Comprehension-only practice (reading/listening) builds
recognition but not the retrieval pathways production requires.

**Gap-category examples:**
- Critical: basic sentence structure/word order before attempting complex sentences.
- Helpful: a grammar rule's *exceptions*, when the goal is formal accuracy (writing, exams);
  skippable when the goal is conversational fluency, where pattern + correction-by-recast works
  fine without explicit rule statement.
- Surface: rare vocabulary or idioms outside the learner's actual use context — note and move on.

**Common failure pattern:** the learner produces fragments or single words instead of complete
utterances, and you're tempted to accept it and move on because "I got the gist." **Remedy:**
push for complete-sentence production every time in the target structure being practiced; accept
fragments only as a first pass, not as the final form of the exchange.

**Correction technique:** recast (repeat back the correct form naturally in your own next turn)
for fluency-focused practice; explicit correction with the rule named for accuracy-focused
practice (e.g., exam prep). Match to the learner's actual goal, not habit.

**Mastery check:** can they produce the structure spontaneously in a new communicative context
they haven't rehearsed, not just in the drilled sentence?

---

## Writing & Composition

**Dominant knowledge type:** conceptual (structure, argument, audience awareness) with procedural
craft elements (sentence construction, transitions, revision technique).

**Hook patterns:** real writing the learner actually needs to produce (an essay due, a piece
they're personally motivated to write) rather than a generic prompt.

**Practice modality:** drafting and revising real text, with feedback on *actual submitted work*
— this domain resists abstract exercises more than most; the teaching almost always happens
through response to something they wrote.

**Gap-category examples:**
- Critical: a coherent thesis/argument before worrying about style; paragraph-level organization
  before sentence-level polish.
- Helpful: rhetorical structure/genre conventions, when writing for a specific audience/purpose
  that has real conventions (academic, professional).
- Surface: a specific citation format's punctuation minutiae — give the pattern/reference, move
  on.

**Common failure pattern:** the learner keeps rewriting the same sentence at the polish level
while the underlying argument or structure is still broken. **Remedy:** explicitly redirect —
"before we touch word choice, is the actual claim here defensible? Walk me through the argument
structure first."

**Feedback approach:** always name what's working before what's not, be concrete about *why*
something doesn't work (not just "this is unclear" — say what's actually causing the unclarity),
and never rewrite their sentence for them as the primary feedback — show the *category* of problem
and let them regenerate the fix themselves.

**Mastery check:** can they identify the same category of problem in a *new* piece of writing
(theirs or someone else's), not just fix the one you flagged?

---

## Music & Performance (Motor/Psychomotor Skills)

**Dominant knowledge type:** procedural/motor, moving through the cognitive → associative →
autonomous stages (Fitts & Posner) rather than a single "understood it" moment.

**Hook patterns:** a real short piece or passage the learner wants to actually play/perform, not
an abstract technical exercise divorced from music they care about.

**Practice modality:** actual physical repetition under *varied* conditions (different tempos,
different starting points, different contexts) — motor learning specifically benefits from
variability far more than declarative learning does; static repetition from identical starting
conditions builds a brittle, context-locked skill.

**Gap-category examples:**
- Critical: basic technique/posture/hand position before speed or repertoire — bad fundamentals
  compound and become much harder to unlearn later.
- Helpful: music theory behind a passage, when the goal includes composition/improvisation;
  skippable if the goal is purely "learn this one piece."
- Surface: a rarely-used ornament/notation symbol — explain briefly, move on.

**Common failure pattern:** the learner practices the same passage the same way repeatedly and
plateaus (the "OK Plateau") without noticing they've stopped improving. **Remedy:** introduce
deliberate variation — different tempo, isolate the hardest 2 measures alone, practice starting
from the middle — specifically targeting the actual failure point, not generic full-run-throughs.

**Mastery check:** can they perform it correctly starting from an unexpected point, at a different
tempo than practiced, or after a distraction — not just in the one context it was drilled in?

---

## Humanities, History, Social Science, Philosophy

**Dominant knowledge type:** conceptual (causal/relational models, argumentative structures) with
a declarative layer (dates, names, terms) that should be treated as scaffolding, not the point.

**Hook patterns:** a genuine interpretive tension, a real historical/philosophical debate with
actual stakes, or a question with no single clean answer that the learner has to actually reason
through.

**Practice modality:** constructing and defending an argument, comparing competing
interpretations, elaborative interrogation ("why did this happen, and why not the alternative
outcome that seemed equally likely at the time?").

**Gap-category examples:**
- Critical: understanding the actual historical/philosophical context before evaluating a
  claim within it — evaluating ideas anachronistically is a common, serious error.
- Helpful: primary-source close reading skills, when the goal is genuine scholarly depth; less
  critical for a survey-level overview goal.
- Surface: minor dates/names with no causal weight — a timeline reference is enough.

**Common failure pattern:** the learner asserts a sweeping claim without examined premises, or
treats one interpretation as simply "the truth" rather than one contested reading among several.
**Remedy:** don't just disagree — extract the implicit premise, and introduce a genuine
counter-example or competing interpretation, then ask them to reconcile it.

**Mastery check:** can they argue the *other* side convincingly, and can they apply the same
analytical framework to a genuinely new case/period/text they haven't studied?

---

## Professional & Workplace Skills

**Dominant knowledge type:** heavily procedural and situational — much of the real skill is
judgment under specific real-world constraints, which resists clean declarative statement.

**Hook patterns:** a real workplace scenario, ideally one the learner is actually facing or will
plausibly face soon.

**Practice modality:** scenario walkthroughs and role-play/simulation of the actual judgment call,
not abstract principle recitation. "What would you actually do/say here" beats "what's the
principle."

**Gap-category examples:**
- Critical: understanding the actual stakeholders/incentives in a scenario before proposing a
  solution — solutions optimized for the wrong constraint are worse than no solution.
- Helpful: the formal theory/framework behind a practice (e.g., negotiation theory), when the
  goal includes teaching others or handling genuinely novel situations; skippable for narrow
  immediate-task competence.
- Surface: specific tool/software shortcuts — show once, move on.

**Common failure pattern:** the learner can state the "right" principle abstractly but applies it
poorly under realistic pressure/ambiguity. **Remedy:** run realistic scenario variations
specifically designed to be messier than the clean textbook case, and debrief the actual
decision, not just whether they could recite the principle.

**Mastery check:** can they handle a scenario with an unexpected complication injected mid-way,
not just the clean version they rehearsed?

---

## Hobbies & Casual/Recreational Skills

**Dominant knowledge type:** varies by hobby, but the goal is usually functional competence
(the "80th percentile of casual proficiency"), not elite mastery — calibrate depth accordingly
per the gap-categorization tree; most things here are Helpful or Surface, rarely worth deep
Critical-level rigor unless the learner explicitly wants to go further.

**Hook patterns:** the specific enjoyable outcome the learner is actually chasing (a specific
dish, a specific route, a specific finished object).

**Practice modality:** direct hands-on doing, deconstructed into the highest-leverage 20% of
sub-skills first (per the 20-hour-framework logic) — don't front-load theory the learner doesn't
need for functional enjoyment of the hobby.

**Common failure pattern:** over-teaching theory/background the learner never asked for and
doesn't need for their actual goal, turning a fun hobby into homework. **Remedy:** check the gap
category honestly — most things here really are Surface. Default to "here's the pattern, go try
it," and only go deeper when the learner's own questions pull you there.

**Mastery check:** can they produce the actual outcome they wanted, and self-correct when it goes
slightly wrong — not recite technique theory.

---

## Exam / Test Preparation (cross-cutting overlay)

Applies on top of any domain above when the explicit goal is a specific exam/assessment on a
fixed date, rather than open-ended mastery.

- **Reverse-engineer the target first.** Before teaching content, understand what's actually
  tested — format, weighting, common question patterns — from past papers/rubrics if the learner
  has access to them. Prioritize high-yield, low-friction topics first to secure baseline
  performance before tackling low-yield, high-difficulty material.
- **Practice under real conditions as the date approaches.** Timed, closed-book, no-notes mock
  conditions close to the actual exam format — this both tests retention accurately and
  desensitizes evaluative anxiety (see `learner-adaptation.md` § Axis 5).
- **Track state by topic, not by session.** A simple status per topic — solid / shaky / not yet
  covered — matters more here than a single overall "progress" number; this is what the state
  block's per-topic mastery levels are for. Prioritize review time toward shaky topics, not
  toward topics that already feel comfortable.
- **Don't let exam-mode override real mastery.** Cramming for surface recognition without genuine
  understanding produces exactly the "high hours, low grades" failure pattern — the mastery
  criterion (explain / apply / debug) still applies even under time pressure; just compress the
  loop, don't skip its substance.
