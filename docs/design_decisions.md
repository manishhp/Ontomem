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

## D-merges: a missed merge needs the earlier revision still active

**Decision.** For each user, the expected merges are the consecutive gold same-key preference pairs (x, y).
- **Merged:** some closure closes a fact from x while y is processed.
- **Missed:** not merged, and a fact from x is still active right after y's turn is processed.
- **Neither:** another turn closed x before y arrived. The pair is not missed, because the closure that removed
  x is already counted as a false merge.
- **False merges are unchanged:** every closure whose two statements do not share a gold key.

**Why.** The card defines merges in words only (`docs/PAPER-CARD-PFM.md` §2): "Missed and false merges are
described in words, not formulas. A missed merge means revisions get different keys and both stay active. A
false merge means a revision gets a wrong slot's key and can remove a current value." The earlier rule counted
every unmerged pair as missed. So one wrong key could count twice: once as the false merge that closed x, and
again as a missed merge. Example: dev-u008 in the F5 S4 run. t15 took t11's key and closed it, then t20 closed
t15. That used to count as 2 false and 1 missed; it is now 2 false and 0 missed. See
`tests/test_harness.py::test_dev_u008_chain_counts_two_false_and_no_missed`.

**Reading for systems that may store nothing.** S1 (Mem0) may answer NONE, or a no-op UPDATE, and store no fact
for y. The rule only asks that x stay active, so the pair is still missed (the revision did not take effect).
These pairs are reported separately (`missed_y_stored_nothing`), so the stricter "both stay active" reading can
be recovered.

**Sources.** Harsh, Roadmap F6 follow-up (2026-12-02); card §2 as quoted. Re-score of the F5 run:
`results/f6-merges-rescore-dev10/qwen2.5_7b/table.md`.

## D-scoring: facts are scored by provenance, including Mem0's combined memories

**Decision.** Each stored fact is judged by the gold labels of its *source statement*: the turn that wrote it.
That gives its R (right slot), I (right holder) and V (value still current), as card §2 defines them per fact.
- **Combined memories.** When Mem0 (S1, S1-rules) answers UPDATE with a memory that combines the old memory and
  the new fact, that memory takes the sid of the turn that wrote it. It is scored as that statement only. The
  older content carried inside it is neither credited as current nor counted as stale.
- **Reported in every table.** Every table carries a "combined memories" count per system (merges table,
  `harness/run.py`; classifier `s1.classify_update`). Keyed systems store each turn verbatim, so their count is
  0 by construction.

**Why.**
- Card §2 defines R, I and V per fact. Judging a combined text against several statements would need a model
  judge, which the card's metrics don't use.
- The exposure is small and visible. F6 pilot: S1 0, S1-rules 14, all from one user (dev-u005), whose memories
  pile up into one growing list (`results/f6-s1-checks-f6-pilot-dev10/qwen2.5_7b/report.md`).

**Sources.** Harsh, Roadmap F6 → Gate 2 (2026-12-02); `docs/PAPER-CARD-PFM.md` §2.

## D-reword: the agent rewriter replaces qwen2:7b; the code checks only spans, labels and sentence form

**Decision.**
- **Rewriter.** The rewording pass (card §4) is done by a Claude model working as a coding agent, from the frozen
  instructions `docs/prompts/reword_agent.md`. That file is committed before any rewrite and reused unchanged for
  the test split, which is rewritten only after the pre-registration tag. Dev is reworded now; train and all
  probes stay templated.
- **What the rewriter sees.** Only `data/prefrev/reword/<split>.input.jsonl`: sid, the template sentence, and the
  must-keep spans (holder words, strength adverb, concept phrase or its aspect wording). No gold labels.
- **Checks in code** (`prefrev.bench.reword.CHECKS`):
  - every must-keep span survives verbatim;
  - no ontology label is added;
  - the rewrite is one sentence.

  A failure keeps the template sentence.
- **Dropped:** the cue-word polarity, intent and context checks.
- **Instead,** 50 accepted dev rewrites drawn with `random.Random(7)` are audited in a separate Claude Code session and spot-checked by the author (`docs/audits/reword_dev_audit.md`).

**Why.**
- **qwen2:7b's rewrites failed the checks.** Its first run (21e42ae) kept 154 of 1,567 train and 12 of 849 dev
  rewrites.
  - It rarely kept the strength adverb, which is part of the gold value.
  - It dropped or reworded the concept phrase in about a third of replies.
  - It added ontology labels in about 17%, and opened almost every reply with a greeting.
- **The cue-word checks** rejected correct paraphrases ("prefer not to", "not my cup of tea").

**Caveat (stated in the paper).** The rewriter is the same model family that built the harness. The guards:
- the instructions are frozen before any rewrite;
- the rewriter sees no gold;
- acceptance is decided in code;
- a fixed random sample is audited in a separate session (same model family) and spot-checked by the author.

**Scope (Harsh, 2026-12-03).** Rewording changes the sentence frame only. Concept phrases stay verbatim (a
must-keep span), so phrase variation between statements comes from the generator's disjoint phrase pools, not
from the rewriter. The paper says "reworded" means the sentence frame, not the concept phrase.

**Audit.** Rewording audit: 50/50 faithful on a random.Random(7) sample of accepted rewrites (auditor: claude-opus-5-5, 2026-12-03, a separate Claude Code session; same model family as the rewriter); author spot-check of 10 rows agreed; 1 of 849 rejected by the code checks. The same instructions, checks and audit procedure apply to the test split after the tag. Rows and verdicts: `docs/audits/reword_dev_audit.md`.

**Sources.** Harsh, rewording brief (2026-12-03). qwen numbers: `results/prefrev-reworded/report.md` (as run)
and `results/prefrev-reworded-rescored/report.md` (the same replies under the new checks).
