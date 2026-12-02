# Design decisions

Each decision has an ID, the choice, why, and its sources. Sources are cited as Harsh gave them.
Nothing here quotes a source this repo has not read.

## D-intent: intent is one of {standing, past, plan}

**Decision.** The slot key's intent part takes three values:
- `standing`: an ongoing taste;
- `past`: an experience;
- `plan`: a wish, intention or purchase.

Desire and purchase intent are merged into `plan`, because both look forward.

**Why: two distinctions from psychology.**
- **Standing vs past.** Semantic memory and episodic memory are separate (Tulving, 1972). "I love
  sushi" (standing) is general knowledge about the person; "I tried the new sushi bar and loved it"
  (past) is an episode.
- **Standing vs plan.** An attitude is not an intention (Ajzen, 1991, theory of planned behaviour).
  Liking something differs from intending to do or get it: "I love sushi" (standing) vs "I want to
  eat more sushi this year" (plan).

**Why: two from existing data and vocabularies.**
- ReDial labels "seen" and "liked" separately for every movie mention (Li et al., 2018).
- schema.org keeps `LikeAction` and `DislikeAction` apart from `WantAction`.

**Why: two functional reasons.**
- **Without intent in the key, a plan would retire a taste.** "I want to eat more sushi this year"
  would retire "I love sushi", which is a false merge. With intent, the three sentences above sit on
  three different keys of the same concept (checked in
  `tests/test_store.py::test_different_intent_does_not_supersede`).
- **The earlier value set had no value for ongoing taste.**

**Sources.**
- Tulving, E. (1972). Episodic and semantic memory.
- Ajzen, I. (1991). The theory of planned behavior.
- Li, R., et al. (2018). Towards deep conversational recommendations (ReDial).
- schema.org: `LikeAction`, `DislikeAction` and `WantAction`.

## D-probes: every case is probed, and each probe has a family

**Decision** (Harsh, 2026-12-02). Every case in PrefRev is probed, and each probe is tagged with a family:
- `revised`: a later statement lands on the same gold key (reversal, strength change, rephrasing). The probe is
  on that slot.
- `keep-both`: narrower exception, intent shift, context-dependent and distractor cases. There is one probe on the
  anchor slot and one on the new slot. If a system wrongly merges them, the anchor's current value is lost, and these
  probes catch it. This family is **ours**, and is labelled that way wherever it is reported.
- `unrevised`: every single (unrevised) slot is probed, so the 20% part has useful precision.

Every metric is reported per family. **The paper-comparable figure is 0.8 × revised + 0.2 × unrevised.** This
matches card §4's literal reading: 80% of probes on slots revised at least once, 20% on unrevised slots.

**Why.** In PrefRev the keep-both revision types leave the anchor's slot unchanged, so on the card's literal
reading they would fall in the 20%. False merges would then be measured only weakly, yet they are half of
the research question. Weighting the two paper families keeps the headline comparable to the base paper, and
the keep-both family reports false-merge cost on its own.

**Sources.** Card §4 (`docs/PAPER-CARD-PFM.md`); the base paper's controlled benchmark revises 80% of chains
(§6, App. B).
