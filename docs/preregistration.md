# Pre-registration (DRAFT for Harsh's review; not tagged)

Status: draft written 2026-12-03 from Harsh's brief. Nothing here is final until Harsh approves it and the
commit is tagged `prereg-*`. The test split does not exist yet; it is generated only after the tag
(`require_prereg`). Items marked **OPEN** need a decision or work before the tag.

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
- **Keep-both probes.** Clean on narrower-exception and intent-shift probes, S4 vs S3 and vs S4-lookup, paired
  CIs. Prediction: S4 is non-inferior with margin 0.05; the concept layer should not merge preferences that
  must stay apart. **OPEN:** whether these are hypothesis tests with a margin, or reported descriptively only.
  On dev, S4's narrower-exception clean was below S3's (`results/prereg-failure-modes/table.md` §5).

**Ablations the harness supports** (only these are reported):

| system | what it removes | in H2 |
| --- | --- | --- |
| S3 | the ontology: flat typed fields and a free-text "what" | yes |
| S4-lookup | the model chooser: exact label lookup instead | yes |
| `--gold-fields` | extraction errors: gold fields for S3, S4 and S4-lookup | diagnostic only, never a headline |
| Oracle | all key errors: gold keys (ceiling) | reference |
| Sim(p, q) | injected missed (p) and false (q) merges on gold keys | reference |

**Not supported, so not claimed:**
- **Read-time rules.** The read-time most-specific-wins rule and inheritance decay exist in `prefrev.store`,
  but no harness system calls `Store.stance`. Retrieval reads facts directly, so no result speaks to them.
- **Dropping single key parts** (holder, aspect, intent or context).
- **A hierarchy-free chooser.**

### H3: robustness (secondary)

- **Template wording:** H1's clean comparison repeated on the template test split, qwen2.5:7b.
- **Other model:** H1's clean comparison repeated on the reworded test split with llama3.2:3b. S1-rules and the
  S2-strict variants are left out of that run (`--skip`). S2-eager-storekeys stays the comparator.
- **PersonaMem**, qwen2.5:7b:
  - accuracy on the two update-related question types fixed on 2026-12-01 (`track_full_preference_evolution`,
    `recalling_the_reasons_behind_previous_updates`), S4 vs S1 and vs S2-eager-storekeys, with paired CIs over
    personas;
  - the other types reported as in the 2026-12-01 plan.

H3 results are reported whatever they show. They do not change the H1 verdict.

## 3. Runs

| run | split | model | users | systems |
| --- | --- | --- | --- | --- |
| **primary** | reworded test | qwen2.5:7b | 50 new users | all |
| secondary | template test | qwen2.5:7b | the same 50 users | all |
| secondary | reworded test | llama3.2:3b | the same 50 users | all except S1-rules, S2-strict-stateless, S2-strict-storekeys |
| secondary | PersonaMem 32k | qwen2.5:7b | 20 personas | S0, S1, S2-eager-storekeys, S4 (**OPEN**: final list) |

- **Test split.** Generated after the tag by `scripts/gen_prefrev.py`, with the generator's test seed
  (`SEEDS["test"]`, never used so far) and test-only phrase pools. It is generated once and never regenerated.
- **Reworded test.** Rewritten after the tag by the agent rewriter, from the unchanged
  `docs/prompts/reword_agent.md`. It is checked in code (`prefrev.bench.reword.CHECKS`); a rejected rewrite
  keeps its template sentence. 50 accepted rewrites drawn with `random.Random(7)` are audited in a separate
  Claude Code session and spot-checked by the author before any system runs on it, as on dev. The acceptance
  rate and the audit result are reported.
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
| reworded test, qwen2.5:7b | about 8 h | S1 and S1-rules take about 60% of it |
| template test, qwen2.5:7b | about 8 h | |
| reworded test, llama3.2:3b, reduced | 3–5 h | unmeasured; a 2-user timing run first |
| PersonaMem, qwen2.5:7b | 1–1.5 days | 3,363 user turns, about 3.4× dev, plus answering 589 questions per system |
| rewording the test split | under 1 h | agent rewriter, no GPU |

## 5. Frozen at the tag

- **Prompts.** Every file in `docs/prompts/` at the tagged commit, unchanged:
  - field prompt revision 1 (`f5_fields_v2.md`) with its 11 coverage examples;
  - the S4 chooser prompt;
  - Mem0 v1.0.11 prompts and the S1-rules addendum;
  - S2 prompts;
  - the agent rewriter's instructions.

  The tag's commit hash identifies their content.
- **Metrics:** card §2 definitions, the paper mix, and the probe design (one slot per probe, 80% on revised
  slots).
- **D-merges:** a pair is missed only if x is still active right after y is stored. Pairs where Mem0 stored
  nothing for y are reported separately.
- **D-scoring:** facts are scored by their source statement, and every table carries a combined-memories count.
- **Retrieval:** k = 6 facts and B = 800 characters; the shared store, update rule and memory-block format.
- **Statistics:**
  - user-level paired bootstrap, 10,000 resamples, seed 7 (`gate2_report.py --n-boot 10000`; the test report
    uses the same function);
  - the non-inferiority margin 0.05;
  - per-system CIs in `table.md` stay descriptive (1,000 resamples).
- **Systems:** Oracle and Sim settings (Sim at (0.1, 0), (0, 0.1), (0.05, 0.05), seed 7, common random numbers);
  S1 no-op UPDATE treated as NONE.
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

1. **PersonaMem.**
   - The ingestion and answering harness for PersonaMem does not exist yet; neither do its answer prompt nor its
     fake-model tests. They must be built and committed before the tag, or the PersonaMem part of H3 becomes
     exploratory.
   - The system list for the PersonaMem run is still to be fixed.
2. **The test report script.** H1–H3 on test, including:
   - paired CIs by revision type for H2;
   - the non-inferiority test;
   - `--n-boot 10000`.

   It must be built and fake-tested before the tag. `gate2_report.py` covers part of H1 today.
3. **H2 keep-both probes:** a hypothesis with a 0.05 margin, or descriptive only (see H2).
4. **Reworded-dev pilot:** should come back before the tag. The dev rewording audit is done (§3).
