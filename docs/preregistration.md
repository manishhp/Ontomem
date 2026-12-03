# Pre-registration (prereg-v1)

Status: approved by Harsh on 2026-12-03 and tagged `prereg-v1` at the commit that adds this line. The test split
does not exist at the tag; it is generated only afterwards (`require_prereg`: the tag on HEAD and a clean tree).
Rewording and system runs on test need the tag in HEAD's history (`require_after_prereg`).

## 1. Question

When an assistant's memory gets a new preference statement, which stored preference does it replace? Do slot
keys built from an ontology (S4) make fewer wrong and missed merges than a Mem0-style updater (S1) and keys a
language model makes up (S2), on realistic wording, and what does each part contribute?

## 2. Hypotheses

Every comparison is paired at the user level: one bootstrap over users, the same resampled users for both
systems. Every CI is a two-sided 95% percentile interval from 10,000 resamples (seed 7). Metrics are card §2
with the paper mix (0.8 × revised + 0.2 × unrevised), D-merges and D-scoring (§5).

### H1 (primary): S4 beats S1 and the best S2 variant on the reworded test split, qwen2.5:7b

Comparators, fixed now:
- **S1:** the Mem0-style updater.
- **S2-eager-storekeys:** the best S2 variant on dev (Gate 2, `results/gate2-dev50/qwen2.5_7b/gate2.md`). It is
  not re-chosen on test.

For each comparator X, H1 holds only if all three of these hold (an intersection-union test, so no multiplicity
correction):

1. **Clean:** the CI of clean(S4) − clean(X) lies entirely above 0.
2. **False merges:** the CI of false merges per preference statement, S4 − X, lies entirely below 0.
3. **Missed merges, non-inferior with margin 0.05:** the upper end of the CI of missed-merge rate, S4 − X, is
   below +0.05.

H1 is reported separately for S1 and for S2-eager-storekeys. Supporting one does not count as supporting the
other.

### H2: what the concept layer contributes (reworded test, qwen2.5:7b)

- **Missed merges by revision type.** For rephrasing, reversal and strength change, compare S4 with S3 and with
  S4-lookup: paired differences in missed-merge rate, with CIs. Prediction: S4 misses fewer, most clearly on
  rephrasing, where a new phrase gives S3 and S4-lookup a new key.
- **Keep-both probes.** Clean on each keep-both probe type (narrower exception, intent shift, context
  dependent, distractor), S4 vs S3 and vs S4-lookup, paired CIs, reported descriptively.

**Secondary tests** (each reported on its own; they do not change the H1 verdict):

1. **Narrower exceptions:** clean on narrower-exception probes, S4 non-inferior to S3 with margin 0.05. Holds if
   the lower end of the CI of clean(S4) − clean(S3) is above −0.05. On dev this did not hold
   (`results/test-report-dev-check/test_report.md`, "Secondary tests"); we report it whatever test shows.
2. **Rephrasings:** missed-merge rate on rephrasings, S4 below S3 and below S4-lookup. Holds against each X if
   the upper end of the CI of S4 − X is below 0.

**Key-part ablations by replay** (descriptive). S4's recorded keys are passed through the store again with one
key part (holder, aspect, intent or context) replaced by a wildcard, one at a time; no model calls
(`prefrev.harness.replay`). Reported: missed and false merges, and paired differences against S4 (clean,
missed-merge rate, false merges per preference statement).

**Stance probes** (ours; secondary, descriptive). From each narrower-exception case: (a) a probe on the narrower
concept, where the specific preference must win; (b) a probe on a sibling concept the user never stated, which
must inherit the parent's preference at strength × 0.5. Generated with the split (`stance_probes.jsonl`,
`prefrev.bench.stance_probes`); each expected answer is checked against `Store.stance` on gold facts and
dropped if they disagree. Scored from stored facts with `Store.stance` for S4 and Oracle; S3 has no hierarchy
and answers exact key matches only. Reported: accuracy per probe kind with user-level CIs, plus agreement on
the inherited flag and the strength.

**Ablations the harness supports** (only these are reported):

| system | what it removes | in H2 |
| --- | --- | --- |
| S3 | the ontology: flat typed fields and a free-text "what" | yes |
| S4-lookup | the model chooser: exact label lookup instead | yes |
| `--gold-fields` | extraction errors: gold fields for S3, S4 and S4-lookup | diagnostic only, never a headline |
| Oracle | all key errors: gold keys (ceiling) | reference |
| Sim(p, q) | injected missed (p) and false (q) merges on gold keys | reference |

| S4 minus holder / aspect / intent / context | one key part, by replay | yes (descriptive) |

**Not supported, so not claimed:**
- **Read-time rules in the answers.** Retrieval reads facts directly; the read-time rules are measured only by
  the stance probes above, not in probe or PersonaMem answers.
- **A hierarchy-free chooser.**

### H3: robustness (secondary)

- **Template wording:** H1's clean comparison repeated on the template test split, qwen2.5:7b.
- **Other model:** H1's clean comparison repeated on the reworded test split with llama3.2:3b. S1-rules and the
  S2-strict variants are left out of that run (`--skip`). S2-eager-storekeys stays the comparator.
- **PersonaMem (exploratory)**, qwen2.5:7b, systems S0, S2-eager-storekeys, S3 and S4. S1 is left out for
  cost: it was the costliest pass at Gate 2, and PersonaMem is about 3.4× dev in user turns.
  - Ingestion: user turns only ("User: " prefix stripped; persona and assistant messages skipped). A question
    sees the facts active before its position in the conversation (`prefrev.harness.personamem`).
  - Answering: the fixed prompt `docs/prompts/personamem_answer.md`, from the shared memory-block format with
    **k = 6 facts and B = 6,000 characters for PersonaMem only** (PrefRev keeps k = 6, B = 800). Reason:
    PersonaMem user turns have a median of 680 characters against 55 in PrefRev (`results/turn-lengths/table.md`),
    so at B = 800 the block held at most one fact (`results/personamem-smoke/`); the base paper also used a larger
    budget on public corpora (1,200; card §1). A JSON reply is checked against the option letters. Failed or
    invalid answers are counted as wrong and reported, never replaced.
  - Reported: accuracy by question type with persona-level CIs; S4 − X on the two update-related types
    (`track_full_preference_evolution`, `recalling_the_reasons_behind_previous_updates`), paired over personas.
    Exploratory: no verdict.
  - The smoke test before the tag (`make personamem-smoke`, one persona) answered only the control types we do
    not score as update-related (`suggest_new_ideas`, `generalizing_to_new_scenarios`,
    `provide_preference_aligned_recommendations`, `recalling_facts_mentioned_by_the_user`). Done at B = 800
    (`results/personamem-smoke/`) and at B = 6,000 (`results/personamem-smoke-b6000/`), both complete.

H3 results are reported whatever they show. They do not change the H1 verdict.

## 3. Runs

| run | split | model | users | systems |
| --- | --- | --- | --- | --- |
| **primary** | reworded test | qwen2.5:7b | 50 new users | all |
| secondary | template test | qwen2.5:7b | the same 50 users | all |
| secondary | reworded test | llama3.2:3b | the same 50 users | all except S1-rules, S2-strict-stateless, S2-strict-storekeys |
| exploratory | PersonaMem 32k | qwen2.5:7b | 20 personas | S0, S2-eager-storekeys, S3, S4 (S1 left out for cost) |

- **Test split.** Generated after the tag by `scripts/gen_prefrev.py --split test`, with seed **303**
  (`SEEDS["test"]` in `src/prefrev/bench/generate.py`, never used so far), 50 users and the test-only phrase
  pools. It is generated once, validated with `scripts/validate_prefrev.py`, and never regenerated.
- **Reworded test.** Rewritten after the tag by the agent rewriter, from the unchanged
  `docs/prompts/reword_agent.md`. It is checked in code (`prefrev.bench.reword.CHECKS`); a rejected rewrite
  keeps its template sentence. The rewriter sees only the input file (sid, sentence, must-keep spans).
  - **Test audit, the same procedure as dev.** 50 accepted rewrites drawn with `random.Random(7)`
    (`docs/audits/reword_test_audit.md`), audited in a separate Claude Code session, and an author spot-check of
    10 rows, before any system runs on the reworded test split.
  - **If 3 or more of the 50 are unfaithful,** the rewriter instructions are **not** revised and nothing is
    rewritten again. The error rate is reported, and the template-split results (H3) are given equal weight to
    the reworded-split results in the paper.
  - The acceptance rate and the audit result are reported.
  - **Scope.** Rewording changes the sentence frame only. Concept phrases stay verbatim (a must-keep span), so
    phrase variation between statements comes from the generator's disjoint phrase pools, not from the
    rewriter. The paper says so.
  - **Dev result.** Rewording audit: 50/50 faithful on a random.Random(7) sample of accepted rewrites (auditor:
    claude-opus-5-5, 2026-12-03, a separate Claude Code session; same model family as the rewriter); author
    spot-check of 10 rows agreed; 1 of 849 rejected by the code checks. The same instructions, checks and audit
    procedure apply to the test split after the tag. (`docs/audits/reword_dev_audit.md`)
- **Run hygiene.** One Ollama server at a time. Temperature 0, seed 7, explicit `num_ctx`. All cassettes are
  committed, and every run's `summary.json` must say `complete: true`. A failure is retried once, then counted;
  a run with failures is reported as incomplete, never patched.

## 4. Estimated runtime per run

Basis: Gate 2 took 6.0 h for 50 dev users, with users 0–9 served from the cache
(`results/gate2-dev50/qwen2.5_7b/gate2.md`, wall-clock section). Scaling each pass to all-live calls:

| run | estimate | note |
| --- | --- | --- |
| reworded test, qwen2.5:7b | about 8–9 h | S1 and S1-rules take about 60% of it; the 10-user reworded-dev pilot took 1 h 42 min |
| template test, qwen2.5:7b | about 8–9 h | small-talk turns are shared with the reworded run and come from the cache |
| reworded test, llama3.2:3b, reduced | 3–5 h | unmeasured; a 2-user timing run first |
| PersonaMem, qwen2.5:7b | about 7–8 h | 3,363 user turns, about 3.4× dev, without S1; plus 589 answers per system (about 1.7 s each in the smoke) |
| test report | about 1 min | offline (`scripts/test_report.py`, 10,000 resamples) |
| rewording the test split | under 1 h | agent rewriter, no GPU |

## 5. Frozen at the tag

- **Prompts.** Every file in `docs/prompts/` at the tagged commit, unchanged:
  - field prompt revision 1 (`f5_fields_v2.md`) with its 11 coverage examples;
  - the S4 chooser prompt;
  - Mem0 v1.0.11 prompts and the S1-rules addendum;
  - S2 prompts;
  - the agent rewriter's instructions;
  - the PersonaMem answer prompt.

  The tag's commit hash identifies their content.
- **Metrics:** card §2 definitions, the paper mix, and the probe design (one slot per probe, 80% on revised
  slots).
- **D-merges:** a pair is missed only if x is still active right after y is stored. Pairs where Mem0 stored
  nothing for y are reported separately.
- **D-scoring:** facts are scored by their source statement, and every table carries a combined-memories count.
- **Retrieval:** k = 6 facts and B = 800 characters on PrefRev, k = 6 and B = 6,000 on PersonaMem; the shared
  store, update rule and memory-block format.
- **Statistics:**
  - user-level paired bootstrap, 10,000 resamples, seed 7 (`gate2_report.py --n-boot 10000`; the test report
    uses the same function);
  - the non-inferiority margin 0.05;
  - per-system CIs in `table.md` stay descriptive (1,000 resamples).
- **Systems:** Oracle and Sim settings (Sim at (0.1, 0), (0, 0.1), (0.05, 0.05), seed 7, common random numbers);
  S1 no-op UPDATE treated as NONE.
- **Analysis code:** `scripts/test_report.py` at the tag (H1 rule, margins, by-type CIs, failure modes); the
  stance-probe rule (`prefrev.bench.stance_probes`: narrower and sibling probes, × 0.5 per level); the ablation
  list (holder, aspect, intent, context). Checked on dev: `results/test-report-dev-check/`.
- **Models:** qwen2.5:7b and llama3.2:3b by Ollama digest (recorded in every `summary.json`), and
  nomic-embed-text for the S4 shortlist.

## 6. Failure modes named in advance

Seen on dev; counts in `results/prereg-failure-modes/table.md` (`scripts/prereg_failure_modes.py`, Gate 2 run).
We expect them on test too and will report each one, whatever its size:

1. **The S4 chooser picks the parent concept.** Most wrong concept choices on dev were an ancestor (a more
   general concept) of the gold one. That produces false merges when two preferences sit under one parent, and
   missed merges when the earlier fact got the specific concept.
2. **Field-extraction errors,** mainly aspect and context; S4's missed merges with a field cause.
   Strength errors are frequent but strength is part of the value, not the key.
3. **Shortlist misses:** the gold concept is absent from the embedding shortlist.
4. **S4 is weakest on distractor probes.**
5. **Mem0 behaviour:**
   - UPDATEs whose text equals the old memory (counted, treated as NONE);
   - memories that combine old and new content (counted under D-scoring);
   - lost facts after DELETE or UPDATE.
6. **Retrieval-driven misattribution** in every system, Oracle included. It is a retrieval effect, not a
   key-assignment one.
7. **Rewording:** the agent rewriter drops an aspect span (1 of 849 on dev), and the hand audit finds
   meaning changes.

## 7. Deviations

Any change after the tag is logged in `notebook.md` with its date and reason, and reported in the paper as a
deviation. Analyses not listed here are labelled exploratory.

## 8. OPEN before the tag

None. Closed on 2026-12-03:
- the PersonaMem harness, system list and memory budget (H3), and its smoke test (§2, H3);
- the test report script (checked on dev);
- the H2 keep-both decision (descriptive by type, plus the two secondary tests);
- the rewording scope (§3);
- the reworded-dev pilot (`results/f7-pilot-reworded-dev10/qwen2.5_7b/`; it replays offline to the same table).

A replay now writes to `<run>/replay/` and cannot overwrite a live run's files.
