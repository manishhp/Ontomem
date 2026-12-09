# Lab notebook

Dated log, newest entries at the bottom of each day. Numbers here are only
quoted from files under `results/`; the file is named next to each.

## 2026-12-01

### Base paper PDF vs paper card
- Read `papers/Stale-Misattributed-Late.pdf` (arXiv 2610.10265v1, 25 pp.). §6 items and [GAP] notes of
  `docs/PAPER-CARD-PFM.md` now quote the PDF with page numbers. The PDF settles none of them: noise
  injection is described only as "directly after extraction" (p. 6), no verbatim key or Mem0-shaped
  prompts, turn count still 2,369 (p. 7, p. 14) vs 2,587 (p. 8), no LongMemEval licence.
- Every number in card §1–§5 that I checked matches the PDF (Tables 1, 4, 10, 16; App. A
  parameters; 1,012/1,268 rewrites = 349+333+330).

### Data download (`scripts/get_data.py`, `data/MANIFEST.json`)
- **LongMemEval.** The official README (github.com/xiaowu0162/LongMemEval, read 2026-12-01) links one
  release only: HF `xiaowu0162/longmemeval-cleaned`, which it calls "officially released". It mentions a
  2025/09 clean-up of history sessions (change log on Google Sheets) but gives no URL for the older,
  uncleaned files. So there is one oracle file to check: `longmemeval_oracle.json`, revision
  `98d7416c24c778c2fee6e6f3006e7a073259d48f`, 15.4 MB. Dataset-card licence: MIT; repo code licence:
  MIT.
  - **The base paper says only "We use the oracle release" (App. E, p. 14)**. It names neither the
    cleaned nor the original files. The cleaned oracle file has 78 knowledge-update questions
    (`results/data_inspection.md`), which matches the paper's 78, so we use it. The 2025/09 clean-up
    changed history sessions; whether the uncleaned oracle file also has 78 is untested, since we
    have no URL for it and download nothing else.
- **PERMA.** HF `ustclsc/PERMA`, Apache-2.0, 1,247 files, 885.9 MB, into `data/perma/`.
  `~/.cache/huggingface` size unchanged (1.6 GB before and after): `HF_HOME` points at
  `data/.hf_home`.
- The code repo is github.com/MINE-USTC/PERMA; the HF card and README link
  github.com/PolarisLiu1/PERMA instead.

### What the files hold (`results/data_inspection.md`)
- LongMemEval oracle: 500 questions; every turn has `has_answer` (bool). For knowledge-update
  questions only user turns are marked. Of 78 KU questions: 68 have exactly two marked turns,
  2 have three, 2 have one, 6 (the `_abs` abstention ones) have none. The KU sessions contain 915
  user turns. The paper's corpus adds user turns of 160 random distractor questions, so 2,369 or
  2,587 cannot be checked without their draw.
- PERMA, from MINE-USTC/PERMA `code/src/evaluation.py`:
  - **Loading.** It reads `tasks/user{uid}/input_data{_multi}{_c|_n|_s}.json` → `"overall"`. Each
    record's `context` is a list of `[messages, "YYYY-MM-DD <Morning|Afternoon|Evening>"]`
    sessions. Gold MCQ comes from `evaluation/user{uid}/meta/overall/{task_id}_{type}.json`.
  - **Scoring.** MCQ with eight options A–H, each a T/P/I code (task completion, preference
    consistency, information confidence). It counts exact match to `gold_label`; the answer model
    is gpt-4o-mini. Optionally there is an interactive mode with a gpt-4o user simulator: turn-1
    and turn-2 success, a gpt-4o task-completion verdict, a 1–4 memory score, and BERT-F1 against
    `user_use_topic_dialog`.
  - **Task types.** 1 = zero-memory, 2 = in-time, 3 = post-intervention.
  - **Preference annotations.** They are strings `Domain-Attribute-Value`, comma-separated, on each
    dialogue in `raw_dialogues_*.json` (`preferences`, `new_preferences`, `event_type` ∈
    {preference_emergence, preference_supplement}, `date`).

### Skeleton
- Python 3.11.14 (uv-managed) venv in `.venv/`. Direct pins are in `requirements.txt`, the
  full set in `requirements.lock`. sentence-transformers is left out on purpose, because it
  pulls in torch.

### Model plumbing (`src/prefrev/llm.py`, `recorder.py`, `ask.py`, `runinfo.py`)
- Cache identity is sha256 of {tag, digest, options, messages, schema}. Cassettes go in
  `results/cassettes/<tag ':'→'_'>-<digest12>.jsonl`. Each request has an ordered list of replies,
  and ask() try n uses reply n. Under temperature 0 a retry of the identical request would get
  the same reply, so the retry has to be a recorded second reply, which replay then reproduces.
- Transport errors (timeouts, connection refused, HTTP error status) are never written to a
  cassette. Malformed or invalid replies are. A re-run retries outages.
- `pytest -q`: 38 passed offline. `pytest -m ollama`: 1 passed against qwen2.5:7b, with its
  cassette in a temporary folder.

### PERMA profile (`scripts/profile_perma.py` → `results/perma_profile.md`, `results/perma_samples/`)
- 10 users, 20 topics each, 808 sessions, 7,074 turns (3,566 user), 1,094 MCQ questions (task_type
  1/2/3: 257/257/580).
- **Preference annotations do carry time.** Each session has a `date` and a `preferences` string. So
  for each slot = (user, domain, attribute) I compare consecutive mentions.
  - 761 of 888 slots are stated two or more times. 1,885 transitions: 995 same, 218 added,
    254 omitted, 63 partial, 355 replaced.
- **Most "replaced" values coexist rather than supersede.**
  - On slots the static profile stores as a list: 319 replaced out of 1,469 transitions. On slots
    it stores as one value: 36 out of 412.
  - For 379 of the 450 changed slots, the profile holds both the first and the last values.
  - The 36 single-valued replacements are mostly context-bound alarm exceptions ("6:00 AM for
    Wednesday", "every day during exam period", "temporary (hiking)"), often reverting a session
    later. Only a handful look like lasting changes (alarm 7:00 → 7:30 AM; communication style
    formal → humorous).
- About half the new values in partial/replaced transitions occur verbatim in that session's user
  turns.
- PERMA has 10 users, so the "20 random user timelines" are 20 (user, topic) timelines sampled with
  random.Random(0).

## 2026-12-01 (cont.): Gate 1 set-up (order of work 2)

### Corpus
- Rule from App. E (p. 14): user turns of the 78 KU questions, plus user turns of 160 questions
  drawn from the other five types. Draw: `random.Random(7).sample(422 non-KU questions in file
  order, 160)`.
- That gives 915 + 1,672 = **2,587 user turns, exactly the paper's §8 figure** (p. 8). This is
  evidence, not proof, that the paper used the same draw. Table 4's caption says 2,369.
- Stored units are **sentences** (App. E, p. 14). A key attaches to the first sentence containing
  the returned value. If no sentence contains it, the whole turn becomes one keyed fact; these
  are counted.

### Decided before the first real run (logged deviations / choices)
- No keyless Jaccard absorption (p. 4).
- The store is queried in its final state, with no cut at `question_date`.
- Key output is unconstrained: no `format` or JSON schema. An invalid reply leaves the turn
  unkeyed, with no retry and no run failure. The count is reported per variant and flagged
  above 5%. Only connection failures retry once and mark the run incomplete.
- Cross-question share = distinct keys used by turns of ≥ 2 questions ÷ distinct keys. The
  turn-level share is reported as an extra, labelled "ours".
- **Key output cap 48 tokens, as instructed.** NB: App. F (p. 15) gives 48 for the controlled
  benchmark's keys but "at most 32 tokens for an open-domain key" for §7.4. Raised with Harsh
  before the run.
- Store-keys candidates: keys from this run so far with token overlap ≥ 1 with the turn, at most
  ten, ties broken by most recent use.
- Span replies: only surrounding whitespace and one pair of enclosing quotes are stripped.

### Dry runs
- Fake model on the full corpus (`make gate1-fake`): every stage and metric runs. Identical
  turn texts are cache hits, so 136 + 2,381 + 2,539 = 5,056 model calls.
- Real probe: 20 calls per stage, qwen2:7b, in a temporary cassette folder (not committed).
  - Stateless keys took about 0.45 s/call, store-keys about 0.3 s/call (mostly `null` replies).
    Spans took 26 s for 20 calls, including model load.
  - 2 of the 10 probed questions qualified. Most spans were whole clauses not found verbatim in
    their turn. The prompts were not changed.

## 2026-12-01 (cont.): PersonaMem replaces PERMA as the public evaluation set

- Decision (Harsh): PersonaMem is the public check. The PERMA profile (`results/perma_profile.md`) stays as a
  finding: its preferences mostly coexist rather than get revised.
- Source: HF `bowen-upenn/PersonaMem` @ `a8076d5608c93ba2a28983cd78aa99b01a163ae7`, licence MIT on the
  dataset card. Only `questions_32k.csv` and `shared_contexts_32k.jsonl` were downloaded (`data/MANIFEST.json`).
- `results/personamem_inspection.md`:
  - 20 personas, 37 shared contexts, 589 questions with 4 options each.
  - Sessions start at each `role: system` message: 4–7 per context. 3,363 user turns in total, 2,192
    distinct texts.
  - There is **no `question_type` for "acknowledge latest user preferences"**. The seven types present
    are listed in the report. `recall_user_shared_facts` is the nearest candidate by option structure,
    but that is not a documented mapping.
  - `track_full_preference_evolution`: each wrong option changes one step of the narrated history.
    Some of those changes make an older stance look current; the data doesn't mark which.
  - "Picked the outdated preference" can't be counted from the release as it stands. Only a
    cue-word heuristic is possible, and it misses 1 of 3 hand-read examples. A reliable count needs
    the option roles labelled.
  - Estimated calls: 20,178 ingestion calls per model (6 per-turn systems), × 2 models = 40,356;
    answering 11,780.

### PersonaMem reporting plan (decided 2026-12-01, before any PersonaMem run)
- **Metric.** Accuracy by question type. There is no "outdated option" breakdown, because the
  release doesn't label option roles (`results/personamem_inspection.md`).
- **Groups, fixed now:**
  - *Update-related:* `track_full_preference_evolution`, `recalling_the_reasons_behind_previous_updates`.
  - *Reported separately:* `recall_user_shared_facts`. It may hold the "acknowledge latest user
    preferences" questions; this is unconfirmed.
  - *Controls:* `suggest_new_ideas`, `generalizing_to_new_scenarios`,
    `provide_preference_aligned_recommendations`, `recalling_facts_mentioned_by_the_user`.
- **Model.** PersonaMem runs use qwen2.5:7b only.

## 2026-12-01 (cont.): Gate 1, first real run (qwen2:7b), result

- `make gate1` ran from 19:26 to 20:28. Its `summary.json` records `complete: true`, 0 connection failures and
  git `c9c860f`. 5,033 model calls, plus cache hits for repeated turn texts. Results are in
  `results/gate1/table.md`; the cassette is `results/cassettes/qwen2_7b-dd314f039b9d.jsonl`.
- **Gate 1 fails 2 of 5 card §5 marks:**
  - qualifying questions are outside 25–40;
  - stateless "both keyed" is outside 0.438 ± 0.16.
  The three merge marks pass. The numbers are in `table.md`.
- **Why questions didn't qualify** (`results/gate1/span_failures.md`):
  - Most of qwen2:7b's spans aren't copied verbatim from the turn. Some are stitched together from
    turn words in a different order; some contain words the turn doesn't have.
  - Some spans run past the eight-word limit. A few are a different sentence of the turn altogether.
- **Store-keys has 7.9% invalid key replies,** above the 5% flag, which lowers its "both keyed".
- Prompts and code are unchanged, as the rule requires. These first-run results are the ones kept.

## 2026-12-01 (cont.): Gate 1 revision 1 (run 2: the only revision, final whatever it shows)

- Run 1 is tagged **`gate1-run1`** (`e6b6e54`). `make gate1-replay` reproduces it offline:
  `corpus.json`, `spans.json`, both `keys_*.jsonl` and `table.md` are byte-identical, and
  `metrics.json` is identical apart from `timing`. That still holds after the run-2 code changes.
- Run 2 uses new prompt files (`docs/prompts/*_v2.md`, selected by `--revision 2`) and writes to
  `results/gate1-run2/`. The run-1 prompt files and results are untouched. The matching rules, pass
  marks, corpus, model and options are unchanged.

### Change 1: S2 prompts (stateless and store-keys) no longer offer "return null"
- **Reason.** The paper describes the model returning an entity, attribute and value for each turn
  (App. E, p. 14), with no "null" option. It reports 1,198 keyed turns (stateless) and 1,657
  (store-keys) for qwen2:7b ("1,198, 1,657 and 438 of 2,369 turns", App. E, p. 14; "For qwen2:7b,
  1,198 turns receive keys", §7.4, p. 7). These counts are in the text, not the Table 4 caption.
  Run 1 keyed 358 and 1,018 of 2,587. Offering null was our addition, and it under-keyed the corpus.
- **Change.** The sentence "If the message states no property, return null." is deleted; nothing
  else changes. A `null`, empty or unparseable reply still leaves the turn unkeyed. The parser is
  unchanged.
- **Added.** A fidelity row in run 2's table compares keyed turns, ours vs the paper's. It is not a
  pass mark.

### Change 2: the span prompt presents the turn as quoted source text
- **Reason.** In run 1 the model often replied to the user's message instead of copying from it.
  For example, "You need 5,000 miles for a one-way economy ticket to LA from DC." is an answer to the
  user's question (`results/gate1/span_failures.md`). The paper asks the model to copy a span
  (App. E, p. 14); presenting the turn as a chat message invites a reply.
- **Change.** The turn now sits between lines "MESSAGE START" and "MESSAGE END", inside an
  instruction that calls it quoted source text to copy from, not reply to. The question follows.
  The paper's sentence "Copy, verbatim and in at most eight words, the span that answered the
  question at that time." is kept verbatim. Our closing line becomes "Reply with the span only,
  taken from the quoted message." Matching rules are unchanged: no punctuation stripping.

## 2026-12-02: Gate 1 closed (run 2 final; tag `gate1-run2`)

- **Gate 1 FAILS one mark:** stateless both keyed 0.889 against 0.438 ± 0.16. The other four marks
  pass, and 27 questions qualify. Source: `results/gate1-run2/table.md`, commit `1d38ba9`, tag
  `gate1-run2`. `make gate1-run2-replay` reproduces it offline; the outputs are byte-identical.
- **The qualitative result reproduces.**
  - Merge recall is 0.037 (stateless) and 0.111 (store-keys).
  - Cross-question share is 0.097 and 0.278, against the paper's 0.042 and 0.294.
  - Adding the store to the prompt raises both, as in the paper.
- **Cause.** The paper's key prompt is unpublished: it is described in words only (App. E, p. 14),
  and the prompts are in the authors' materials (App. F, p. 15). Our two wordings key 14% (run 1,
  null allowed) and 89% (run 2, no null option) of stateless turns, against the paper's 51%
  (1,198 of 2,369, App. E, p. 14). "Both keyed" follows the keying rate.
- **Decision: S2 keeps both wordings as variants.**
  - **S2-strict** is run 1's prompt (`docs/prompts/gate1_s2_*.md`, null allowed).
  - **S2-eager** is run 2's prompt (`docs/prompts/gate1_s2_*_v2.md`, no null option).
  - They bracket the paper's keying rate, so main-study claims must hold for both.
  - Key output cap: on PrefRev, S2 uses the paper's 48 tokens for controlled-benchmark keys ("48 for
    a key", App. F, p. 15). 32 stays for LongMemEval ("at most 32 tokens for an open-domain key",
    App. F, p. 15).
  - This is implemented when PrefRev S2 is built (Order of work 4); no code changes now.
- **Invalid key replies** (`results/gate1/invalid_replies.md`, from `scripts/gate1_invalid_report.py`):
  - Nearly all of them are truncated JSON: the reply stops mid-JSON, usually inside the value string.
  - The rest are a handful of malformed-JSON replies (`"value": "A" or "B"`) and one prose reply.
    There are no wrong-field replies.
  - Without the null option the model writes long values (whole phrases or sentences of the turn), which run past
    the 32-token cap. The cassette doesn't record `done_reason`, so the cap is the likely cause, not a
    checked one.
- **Stale exposure is higher than the paper's.** With no update resolution it is 0.926, against
  0.719.
  - This is likely a retrieval difference. Our ranker is plain BM25 over active facts, with no
    recency term. The paper's ranker adds recency, with a half-life of 30 days and a floor of 0.15
    (card §3, App. A). That would favour the newer of two matching facts.
  - Nothing is changed.

## 2026-12-02: F4 part A: ontology v0, shapes, store, competency questions (no model calls)

These decisions were made while building part A. They await Harsh's sign-off.

- **Domains.** The top-level domains are PersonaMem's 13 topic values, read from
  `results/personamem_inspection.md`. A test checks them against `questions_32k.csv`.
  - Legal, medical and therapy are advice topics rather than tastes, so their subtrees are thin
    (4, 5 and 7 concepts).
  - The food and home-decoration topics have only 2 and 3 questions, but they are kept because
    PrefRev will need them.
- **Concepts.** There are 96, hand-curated, with no outside taxonomy.
  - Only `skos:broader` is stated; `skos:narrower` is left implicit as its inverse.
  - "omakase" is an altLabel of sushi, so the D-intent example lands on one concept.
- **Namespace.** It is `http://example.org/prefrev/`, because we own no domain. It can be renamed
  before release.
- **Inheritance.** A category preference gives its members an inferred stance with confidence
  strength × 0.5 per level (`store.INHERIT_DECAY`).
  - The 0.5 is a v0 constant and is not validated.
  - It applies to likes as well as dislikes, symmetrically. The spec named only "probably dislikes".
- **Most specific wins.** "Most specific" is ordered by fewest concept levels up, then nearest
  context, then a specific aspect over `general`, then latest.
  - Aspect `general` acts as the fallback for a specific aspect, just as context `any` does for a
    specific context.
- **Validation.** SHACL runs on every add, against a copy of the whole store graph. This is fine at
  v0 sizes, but the cost grows with the store; batch validation may be needed for PrefRev runs.
- **Out-of-order adds.** An add that would close a preference before that preference started is
  rejected by SHACL. Callers must add in time order per key.
- **Competency-question example.** It is built in `tests/test_competency.py` through `Store.add`,
  not stored as a .ttl fixture, so it cannot drift from the store's own output.

## 2026-12-02 (cont.): F4 part A signed off, with three fixes

**Changes.**
- **Omakase is its own concept,** narrower than sushi; it is no longer an altLabel. This supersedes
  the "omakase is an altLabel of sushi" line in the previous entry.
- **D-intent is reworded** (`docs/design_decisions.md`):
  - the example is now "I love sushi" (standing), "I tried the new sushi bar and loved it" (past)
    and "I want to eat more sushi this year" (plan);
  - without intent in the key, the plan sentence would retire "I love sushi".
- **The ingredient branch is added** under food: seafood (prawns) and meat (chicken, beef).
  - Sushi is also under seafood, so the ontology is now a polyhierarchy, with several
    `skos:broader` allowed.
  - Loading the ontology checks for cycles.
  - "Most specific" uses the shortest path up.
- **The ontology is now 102 concepts,** over part A's "about 60–100". The additions are kept and
  nothing was dropped; the test bound is 60–110.
- **The maximum depth is 4,** and omakase (food → japanese cuisine → sushi → omakase) is the only
  4th-level concept.
- **New "mixed" stance.** When likes and dislikes tie at the most specific level, `Store.stance()`
  returns `MIXED` with all the tied preferences. For example: dislikes seafood, likes japanese
  cuisine, asked about sushi.
  - `MIXED` is read-time only. It is not in the stored polarity set, so SHACL rejects it.
  - A tie with one polarity goes to the latest preference.

**Accepted.**
- **Inference runs in both directions:** "probably likes" as well as "probably dislikes". The 0.5
  factor is `Store(inherit_decay=…)`, a parameter for the -defaults ablation.
- **Specificity order:**
  1. shortest concept distance;
  2. then nearest context;
  3. then a specific aspect over `general`;
  4. then the latest preference, within one polarity.

  Opposite polarities tied at the top give "mixed".
- **Namespace:** `http://example.org/prefrev/` stays as a placeholder.
- **D-intent sources** stay without page numbers until the writing stage.
- **Bulk runs** may run SHACL once per user (`Store(validate=False)`, then `Store.check()`) instead
  of on every add, provided every stored preference is validated before metrics are computed.

## 2026-12-02 (cont.): F4 part B: PrefRev generator (Order of work 3; no model calls)

Code: `src/prefrev/bench/` (`lexicon.toml`, `templates.toml`, `lexicon.py`, `generate.py`, `io.py`),
`scripts/gen_prefrev.py`, `scripts/validate_prefrev.py`, `make prefrev` / `make prefrev-validate`. Data:
`results/prefrev/{train,dev}/` with `MANIFEST.json`. Every number below is from `results/prefrev/validation.md`.

**Decision from Harsh: probe families** (recorded as D-probes in `docs/design_decisions.md`).
- The families are revised, keep-both (ours) and unrevised.
- The paper-comparable figure is 0.8 × revised + 0.2 × unrevised.
- Dev has 127 revised, 390 keep-both and 170 unrevised probes.

**Choices made while building (await sign-off):**
- **Container concepts are not stated.** Twelve concepts are category nodes nobody states a preference about
  ("film genres", "destinations", "lodging", "therapy formats", ...; the list is in `lexicon.toml`). They get no
  phrases. Statements use the other 90 concepts. The containers stay in the ontology for hierarchy and stance.
- **Same concept means the same phrase within a case.** All statements of a case that share a concept, and
  the probe on that slot, reuse the anchor's phrase.
  - The pools mix synonyms with instances: gyoza and donburi are both under japanese cuisine. An early run
    produced "put off by gyoza" → "detests donburi" labelled as a rephrasing, which is disputable as gold.
  - Wording varies instead through the template, the strength adverb and the context phrase.
  - Paraphrase variety of the concept noun is left to the paraphrase pass (Order of work 5).
- **Label share.** Pools put the prefLabel in train, and dev and test get at most one altLabel each.
  - A per-user hard cap keeps dev and test at or below 30% of statements.
  - Dev comes out at 81/849 = 0.095, and the cap never binds. Train has no cap: 0.419.
- **Distractor pairs.** There are 8 hand-written pairs per split. Each pair shares a word, or a 5-letter prefix
  (candles / candlelit dinners).
  - Half of the distractor cases are concept distractors and half are holder distractors.
  - The pair's domains count toward the user's 3–5 domains.
- **Aspects other than general** appear only on standing statements in taste domains (books, food, home
  decoration, movies, music, travel). Elsewhere sentences like "the spots for being in a relationship" came out.
  The aspect share is 9.1% in dev.
- **Advice domains** (legal, medical, therapy) are drawn with weight 0.15 and make up 6.2% of dev statements.
- **Strength** has three bands (0.4 / 0.7 / 1.0), and the adverbs are split per split. Neutral polarity is not
  generated in v0.
- **Test-split lock.** It refuses unless HEAD has a `prereg-*` tag, and it also refuses a dirty tree. The
  dirty-tree rule is my addition, so the tag really pins the code.
- **MANIFEST.json** holds the hashes of the outputs and of the generator inputs. It has no commit ids or
  times, so regeneration is byte-identical, including the manifest.

**Validation** (`make prefrev-validate`):
- All four checks pass:
  - gold replay through Store, with SHACL per user;
  - no wording shared across splits;
  - byte-identical regeneration and MANIFEST;
  - label share ≤ 0.30.
- A separate rerun of `make prefrev` gave identical sha256 for all four files.
- `gen_prefrev.py --split test` exits 2: "HEAD carries no prereg-* tag".

**Known weak spots:**
- Template text is grammatical but stiff. Aspect plus context can stack, as in "shellfish at the end of the day
  during the workday".
- Some dev phrases are ambiguous out of context, e.g. "group sessions" (group therapy).
- 101 of 307 dev phrases contain a whole train phrase as a token run, e.g. "a glass of wine" ⊃ "wine". This is
  reported only. Exact phrases are disjoint, but token overlap is not controlled.
- There are only 8 concept-distractor pairs per split, so the same pair recurs across users.

## 2026-12-02 (cont.): F4 part B review: five fixes (Harsh)

**Accepted as proposed:** the 12 never-stated container concepts, aspects only on standing statements in taste
domains, no neutral polarity, and the dirty-tree lock. Train and dev are regenerated. Every number below is from
`results/prefrev/validation.md`. All four checks pass, and a second `make prefrev` gave identical sha256 for
the data files and `MANIFEST.json`.

1. **Phrases name the concept, and rephrasings rephrase it.**
   - **Pools rewritten.** Every pool phrase in `lexicon.toml` is now a paraphrase of the whole concept
     ("japanese food", "japanese cooking", "food from japan"), never a member. Gyoza, tempura, punk rock, metal
     and the like are gone. This applies to leaves too, so that any two phrases of a concept name the same slot.
   - **AltLabels kept out.** 20 ontology altLabels name a member rather than the concept, so they are listed
     in `not_synonyms` and stay out of the pools. They are blues (jazz), steak (beef), sashimi and sushi rolls
     (sushi), espresso and lattes (coffee), red and white wine, shellfish, spaghetti, indie rock, epic fantasy,
     picnics, tinder, mutual funds, bitcoin, arbitration, acupuncture, anki, and video calls (phone calls).
     They are candidates for an ontology fix.
   - **Phrase policy.**
     - Rephrasing always uses another pool phrase.
     - Reversal and strength change use another phrase every other time per user, from a seeded start, so
       exactly half up to one per user.
     - A plain seeded coin gave 133/225 = 0.59 in dev, so I made the split exact.
     - **My addition:** intent shift, context-dependent and holder distractors (keep-both types on the same
       concept) follow the same half rule. A phrase change then does not signal a same-key revision.
   - **Anchors** take a label phrase only if the label cap leaves room for the case's later statements to reuse it.
   - **Probes** use a random pool phrase of the slot's concept. Distractor-pair slots keep the pair phrase.
   - **Share of revisions whose concept phrase differs from the statement before (dev):**

     | type | different | share |
     | --- | --- | --- |
     | reversal | 31/65 | 0.48 |
     | strength change | 30/59 | 0.51 |
     | rephrasing | 66/66 | 1.00 |
     | intent shift | 21/41 | 0.51 |
     | context-dependent | 20/38 | 0.53 |
     | holder distractor | 9/16 | 0.56 |
     | all same-key | 127/190 | 0.67 |

     Train: reversal 0.51, strength change 0.49, all same-key 0.66.
   - This supersedes part B's "same concept means the same phrase within a case".
2. **Plausible combinations.**
   - `lexicon.toml [plausible.<domain>]` lists the contexts and aspects that make sense per domain. Examples:
     therapy allows home and work, and finance allows only work.
   - An implausible draw is redrawn among the allowed values. If both an aspect and a context are drawn, the
     context becomes `any`, so a sentence has at most one aspect or context phrase.
   - Statements changed per rule, dev (train):
     - aspect-domain: 20/849 (8/1,567)
     - context-domain: 114/849 (178/1,567)
     - one-modifier: 15/849 (28/1,567)
     - any rule: 140/849 (214/1,567)
   - Dev context any is now 72.2%; aspect general is 90.7%.
3. **Distractor pairs.**
   - There are 21 hand-written pairs per split. Their phrases are disjoint across splits and from other splits'
     pools.
   - Each pair shares a whole word that is not a stopword. The 5-letter-prefix rule is dropped.
   - The two concepts are never ancestor and descendant.
   - Pair phrases live in the pair entry, not the pool, because "spicy thrillers" names a kind of thriller.
   - Dev cases: 21 concept and 16 holder distractors.
4. **Case mix.**
   - Families are drawn same-key 3 : keep-both 3 : single 1.
   - Dev has 158 same-key, 157 keep-both and 187 single cases; train has 285, 298 and 344.
   - Dev probes: 158 revised, 314 keep-both, 187 unrevised.
5. **Label containment** (report only). A phrase "contains a label" when any ontology label or altLabel
   appears in it as whole words.

   | phrases | exact label | contains a label |
   | --- | --- | --- |
   | dev pool and pair phrases | 0.193 | 0.719 |
   | dev statements | 0.192 | 0.687 |
   | test pool and pair phrases | 0.023 | 0.608 |

   - Dev/test phrases containing a whole train phrase: 180 of 340 dev and 145 of 277 test. Paraphrases of a
     concept naturally repeat its noun ("a coffee" ⊃ "coffee").
   - The dev exact-label share is 0.192, under the 0.30 cap.

**Still weak** (seen in the dev examples):
- Aspect wordings ignore number, as in "how much short-term holiday rentals costs".
- The possessive past template gives "A close friend of mine's last go at …".
- Plausibility is per domain, not per concept: "local places that do shows to binge" puts a place aspect on tv
  series.
- One altLabel pairing is debatable as a synonym: budgeting / "saving money".

## 2026-12-02 (cont.): lexicon review A–E (Harsh + Claude)

Every number is from `results/prefrev/validation.md`. All five checks pass, including the new dev/test
label-gap check. A second `make prefrev` is byte-identical.

**Decisions confirmed by Harsh:** concepts may have 0–3 altLabels (`tests/test_ontology.py`), so no
replacement altLabels are added. `prc:family_holidays` is renamed to `prc:family_gatherings`. The ambiguous or
non-synonym altLabels from item A are removed from the ontology, not just from the pools.

**C. Ontology** (`concepts.ttl`). 27 altLabels are removed, and no concepts are added:
- the 20 member-naming altLabels: blues, steak, sashimi, sushi rolls, espresso, lattes, red wine, white wine,
  shellfish, spaghetti, indie rock, epic fantasy, picnics, tinder, mutual funds, bitcoin, arbitration,
  acupuncture, anki, video calls;
- the 7 from item A: saving money, docs, series, learning, romance, relationships, orchestral music.

Two other changes:
- Ramen's "noodle soup" becomes "ramen noodle soup".
- Coffee, wine, sushi, beef and dating now have no altLabel.

The `not_synonyms` mechanism is gone, so every remaining label sits in a pool.

**A. Phrases that didn't name the slot**
- Replaced or dropped: noodle soup, orchestral music, symphonic music, eating well, saving money, romance,
  relationships, fish dishes, java, docs, series, pictures, playing music, learning.
- family_gatherings covers the festive sense only: "family gatherings", "festive family get-togethers",
  "family parties", "family festivities"…
- viewing is now a container, so 89 concepts are stated.

**B. Distractor pairs** (still 21 per split)
- Replaced:
  - mountains/hiking (train) → lawyers / "shows about lawyers";
  - mountains/hiking (test) → chicken "chicken recipes" / nonfiction "books of recipes";
  - "piano lessons" → houseplants "household plants" / budgeting "household budget planning".
- Reworded or remapped:
  - "sushi picnic dates", "mountain picnic dates";
  - "jazz bar dates" and "wine bar dates" now map to dating;
  - "wine-paired dinner dates".
- Label rebalancing moved three anchor phrases to another split, so they were replaced: "italian cooking",
  "family gatherings" / "family films", "self-help reads".

**D. Label placement**
- AltLabels alternate between dev and test across concepts (one each when a concept has two).
- Exact-label share in the pools: dev 0.196, test 0.205.
- Statements: dev actual 0.161. Test's expected share for dev's concept mix is 0.196, a gap of 0.035. The test
  split can't be generated before pre-registration, which is why test is an expectation.
- The dev share with pair phrases is 0.155; train is 0.258.

**E. Grammar**
- No pool or pair phrase starts with "a"/"an". Examples: "lawyers' services", "law firms", "therapists",
  "mediators", "coffee of all sorts", "hotel breaks". A new check enforces it.
- "how much {P} costs" becomes "prices for {P}".
- Holders: "a close friend of mine" becomes "my close friend", and "someone on my team" becomes "my workmate".
- Home contexts: " at home" / " when at home", " around the house" / " in the home", " in the house" /
  " while at home".
- The place aspect is now per concept (`place_concepts`): food and drink, live concerts, cinema outings,
  museums and hotels.
- Rule counts (dev): aspect-plausible 13/849, context-domain 119/849, one-modifier 11/849.

**Still weak**
- Price and quality aspects can land on genres ("prices for the horror genre").
- "Seeing people" (dating, dev) is vague.
- Pools are now 3–5 phrases per concept per split.

## 2026-12-02 (cont.): F4 part B sign-off fixes (closes F4)

Every number is from `results/prefrev/validation.md`. All six checks pass, including a new one: each
statement's aspect is allowed for its concept, appears only on standing statements, and comes with at most one
modifier. A second `make prefrev` is byte-identical, and 162 tests pass.

1. **Place aspect.**
   - **The bug.** In `lexicon.toml`, `place_concepts` sat after the `[concept.*]` tables, so TOML read it as a
     key of `[concept.group_therapy]`. `Lexicon.plausible()` never saw it, and place never occurred.
   - **The fix.** A top-level `[aspect_concepts]` table now sits before the first table. New checks require
     it, and reject concept entries holding any key other than train, dev and test.
   - **The draw.** A standing statement whose concept allows an aspect names one with probability 0.286, spread
     uniformly over the aspects that concept allows. A 20,000-draw simulation on sushi gives place 0.074,
     price 0.072, quality 0.075 and timing 0.069.
   - **Aspect distribution:**

     | aspect | train | dev |
     | --- | --- | --- |
     | general | 1454 (92.8%) | 774 (91.2%) |
     | price | 13 | 13 |
     | quality | 21 | 7 |
     | timing | 79 | 51 |
     | place | 0 | 4 |

   - **Venue concepts** (all four aspects allowed), standing statements:
     - train: price 3, quality 5, timing 7, place 0 of 147;
     - dev: price 3, quality 5, timing 11, place 4 of 102.
   - **Open: train has no place statement.** Only about 15 named aspects land on venue concepts in train, and
     place's expected count is about 4.6 free draws (P(0) ≈ 1%). This is chance, not a bug. I did not re-roll
     seeds.
2. **Price and quality per concept.**
   - Allowed only for food and drink, hotels, holiday rentals, live concerts, cinema outings, furnishings,
     lighting, minimalist and bohemian decor, online courses, therapy services (therapy, online therapy,
     group therapy) and legal services (legal help, lawyers, mediation).
   - Never on genres. CBT and mindfulness are approaches, not services, so they are left out.
   - Timing stays per domain, for books, movies, music, food and travel.
   - No statement has price or quality outside the list.
   - Rule counts, dev: aspect-plausible 38/849, context-domain 117/849, one-modifier 17/849.
3. **Phrases.** "seeing people" becomes "meeting people to date". "airbnb" is removed as a pool phrase and as an
   altLabel in `concepts.ttl`; holiday rentals keeps "vacation rentals".

**Label shares:**
- dev statements: 0.164;
- pools: dev 0.193, test 0.205;
- dev actual 0.170 vs test expected 0.192, a gap of 0.022.

F4 (ontology v0, shapes, PrefRev generator with slot probes) is closed.

**Decision (Harsh): the aspect draw stays as it is.** No rate change and no split-level balancing.
- Train has zero place statements by chance, about a 1% outcome. Train is never scored.
- Dev has 4 place statements (`results/prefrev/validation.md`).

## 2026-12-02 (cont.): F5 build: systems S0–S4 on one harness (Order of work 4; no real run yet)

Code: `src/prefrev/harness/` (store, retrieval, fields, systems, metrics, run), `scripts/f5_pilot.py`, `make f5-pilot`
(+ `-replay`, `-fake`, `-goldfields`). Prompts committed in `docs/prompts/` before any real run. 196 tests pass,
including every system with scripted fake models, a fake end-to-end run and its byte-identical offline replay.
`make gate1-run2-replay` still reproduces Gate 1 (data files and `table.md` byte-identical).

**Decisions approved with the plan, including Harsh's three changes:**
- **Metrics (card §2 on PrefRev).**
  - R = the source statement's gold (concept, aspect, intent, context) is the probe's.
  - I = same gold holder.
  - **V is value-based**: gold (polarity, strength) equals the slot's current value.
  - Lost = no active fact with R·I·V.
  - A rephrasing that misses its merge is therefore a harmless duplicate in retrieval, but still a missed merge.
- **Holder terms** added to every probe query: the holder's name plus its phrases in the pool of the split being
  scored.
- **Other-slot exposure (ours, diagnostic only):** the block holds a fact with the probe's holder and concept, a
  different intent or context, and the opposite polarity. Reported per family, never in a headline.
- **Merges (ours).**
  - Expected = consecutive gold same-key pairs. A closure is a false merge when the two gold keys differ.
  - Missed rate = expected pairs with no closure between them.
- **Stored facts.** S0, S2, S3, S4, S4-lookup, Oracle and Sim store every turn verbatim, so their retrieval pools are
  identical and only closures differ.
- **Invalid replies.** They are not retried (temperature 0) and are counted. The turn is stored keyless.
- **Transport errors.** They are retried once, then counted as failures, and the run is marked incomplete.
- **Store.** A new `FactStore` holds opaque keys (S2/S3 keys are not ontology IRIs). The RDF `Store` remains for
  read-time stance. SHACL runs once per user over the ontology-keyed facts of S4, S4-lookup and Oracle, and
  rejections are counted.

**S1 (Mem0) is pinned to v1.0.11** (`144627c`, Apache-2.0).
- Why that version: Mem0's current main (2.x) replaced the ADD/UPDATE/DELETE/NONE update path with an ADD-only
  additive prompt. v1.0.11 is the last release with the path the paper calls "Mem0-shaped".
- Prompts are verbatim (`USER_MEMORY_EXTRACTION_PROMPT`, `DEFAULT_UPDATE_MEMORY_PROMPT`, the
  `get_update_memory_messages` wrapper), with the date placeholder set to the turn's date.
- **Search** is our BM25 top 5 per new fact (card §1), not Mem0's vector search.
- **Fact text.** Mem0 stores the model's text. ADD and UPDATE facts are therefore the model's wording, and keep
  the turn's sid.
- **Invalid replies.** Unlike Mem0, which silently stores nothing on a bad reply, an invalid or failed reply stores
  the raw turn keyless and is counted. An UPDATE or DELETE naming an id that was not shown is invalid.
- **Deviation: output cap 512 tokens** for the update reply. The paper's 8-token decision cap can't hold Mem0's
  JSON memory list. The extraction cap is 256.

**S2** reuses the Gate 1 prompt files unchanged: strict = run 1, eager = run 2, each stateless and store-keys, with
a 48-token cap.

**S4.**
- The shortlist interleaves nomic-embed-text cosine ranks (best label per concept; `search_query:` /
  `search_document:` prefixes) with BM25 label hits, embedding first, giving 10 unique concepts out of all 104.
- The chooser sees each concept's labels and its broader concepts, and a schema enum of ids + NONE (cap 16).
- NONE → S3's phrase key.

**Sim (ours; the paper does not state its injection, card §6).**
- Missed merge: a repeat of a gold key gets a fresh key with probability p.
- False merge: with probability q, the statement takes the key of a random other active fact of the same holder
  (right entity, wrong slot, as in Table 11).
- One `random.Random(7)` stream. Pilot points: (0.1, 0), (0, 0.1) and (0.05, 0.05).

**Recorder.**
- `embed()` goes through the same cassettes.
- Each new line records `elapsed_s`, so seconds per call survive replay.
- `Recorder.offline` now matches `<tag>-<digest12>.jsonl` exactly; tag `x` used to pick up tag `x-embed`'s
  cassette.

**Still open:** no real numbers yet; Harsh runs `make f5-pilot`.

## 2026-12-02 (cont.): F6 pilot review (Roadmap F6)

The F5 pilot run (dev, 10 users, qwen2.5:7b) is committed as recorded in `results/f5-pilot-dev10/`, before any
F6 change.

### Item 1: S1 scoring fix (fairness)
- **Rule.** When Mem0 answers UPDATE with text equal to the shown memory after normalising case, spaces and
  punctuation (`s1.same_text`), real Mem0 leaves that memory unchanged. We now treat it as NONE: no closure, and
  the fact keeps its original sid. UPDATE with changed text is unchanged.
- **Why it matters.** Metrics judge a fact by its source sid. Before, a no-op UPDATE re-stored the old text under
  the new turn's sid, so S1 was credited with the new value it never wrote (e.g. a reversal answered by UPDATE
  with the old "detest" text).
- **Re-score without model calls.** A strict cassette replay is impossible: after a no-op the real prompts differ
  (the shown memory keeps its old sid and position), and those requests were never recorded.
  `scripts/f6_s1_rescore.py` instead re-applies the recorded replies to a fresh store
  (`s1.replay_decisions`). The old rule reproduces the committed S1/S1-rules metrics exactly (asserted). Turns
  whose real prompt would have differed are counted as "diverged turns". Numbers:
  `results/f6-s1-rescore-dev10/qwen2.5_7b/table.md`. The next real pilot run uses the new rule directly.

### Item 2: S4's missed merge with identical keys is a metric question, not a harness bug
- **Case** (dev-u008). t11 "real-life films among friends" (gold: documentaries) and t20 (same gold slot) both got
  S4 key `movies|general|standing|social`, because the chooser picked `movies` instead of `documentaries`. In
  between, t15 "fantasy movies at get-togethers" (gold: movies, a distractor) took the same key and closed t11.
  So t20 closed t15, the fact holding the key then, not t11.
- **Store is right.** One active fact per key, and the new fact closes the active one. The metric counts the
  chain as one missed merge (t11, t20) plus two false merges (t11, t15) and (t15, t20).
- **Count in every system:** `scripts/f6_merge_chains.py` → `results/f6-merge-chains-dev10/qwen2.5_7b/table.md`
  (S1 rows are from the pre-item-1 run). The metric is not changed yet.

### Item 3: timing collisions in the templates
- **Plan templates no longer mention time or schedules**, which read as the timing aspect:
  - dev `dv-pl-l1` "spend more time on" → "take up"
  - dev `dv-pl-d1` "spend less time on" → "quit"
  - test `te-pl-l1` "fit more … into my schedule" → "make … a bigger part of my life"
  - test `te-pl-d1` "phase out … from my schedule" → "phase out …"
  Train had no such wording. The new verbs avoid train's ("make room", "get into", "give up").
- **Dev timing wrapper** "{P} at the end of the day" (an idiom for "ultimately") → "{P} in the afternoon".
- **Regenerated train and dev; validator passes.** Ids, gold labels and template ids are unchanged; only text
  differs. Changed counts (dev statements and probes; train none) are in the F6 commit message, from a diff of
  the old and new jsonl. The test split stays ungenerated.

### Item 4: revision 1 of our pipeline, made on dev (shared field-extraction prompt)
- **What changed.** `docs/prompts/f5_fields_v2.md` replaces `f5_fields.md` (kept, revision 0) for S3, S4 and
  S4-lookup alike. It adds a one-line definition of every field value, with illustrative wordings from the
  train pools only (one dev-only word, "regretted", was swapped for train's "let down"). It also adds 6 fixed
  examples: `random.Random(7).sample` of 6 train statements sorted by sid, answered with their gold labels
  (`fields.examples_text`; a test checks the committed examples equal that draw). The draw is 2 small-talk
  turns and 4 standing/plan preferences; it has no past intent and no non-general aspect.
- **Unchanged.** The S1 and S2 prompts, the schema and the output cap.
- **Why it's on dev.** The F5 pilot's field accuracy (`results/f5-pilot-dev10/.../table.md` §5) showed context and
  strength as the weakest fields. This is the one documented revision; it is counted against dev, so dev is no
  longer clean for these three systems.
- **Rerun:** `make f6-pilot` → `results/f6-pilot-dev10/qwen2.5_7b`. The F5 run is left in place.
  `make f5-pilot-replay` no longer reproduces it: dev text, the S1 rule and the field prompt all changed since.

## 2026-12-02 (cont.): F6 follow-up (Roadmap F6)

### Item 1: missed merges follow the card (D-merges)
- **New rule.** A gold pair (x, y) is missed only if x is still active right after y is stored. If another fact
  closed x earlier, that closure is already a false merge, so the pair is not counted again. This settles item 2
  of the review (the dev-u008 chain). Rule and card quote: `docs/design_decisions.md` D-merges.
- **The F5 run is re-scored** from its recorded decisions (`scripts/f6_merges_rescore.py`). The rebuild
  reproduces the committed closures, old missed counts and false merges (asserted). Every system, plus S1 and
  S1-rules under the no-op rule: `results/f6-merges-rescore-dev10/qwen2.5_7b/table.md`.
- **`scripts/f6_s1_rescore.py`** now reads dev as committed at the F5 run's commit (dev was regenerated in
  F6 item 3) and scores with D-merges. Its old-rule check is now metric-independent: closures and probe results.
- **The F5 `results/` folder is unchanged.** Its missed counts use the old rule.

### Item 2: the field-prompt examples use a coverage draw (still revision 1)
- **Why.** The plain `Random(7).sample` of 6 train turns showed no aspect other than general and no past intent,
  the fields the model gets wrong most.
- **Now** `fields.example_turns`:
  - shuffle train (sorted by sid) with `random.Random(7)`;
  - walk it, taking a preference only if it shows an aspect, intent or context value not yet shown, and taking
    the first small-talk turn;
  - stop when every value that occurs in train is shown.
- **Result.** 11 examples (10 preferences, 1 small talk). Train has no `place` aspect, so no example shows it
  (`fields.missing_values`); place stays defined in the value list only.
- **Still revision 1.** Nothing has run with the old draw.

### Item 3: S1 checks (report only; nothing in S1 changed)
`scripts/f6_s1_checks.py` → `results/f6-s1-checks-f5-pilot-dev10/qwen2.5_7b/report.md`; rerun it with
`--run results/f6-pilot-dev10/qwen2.5_7b` after the F6 pilot.
- **3a.** Every UPDATE's update request was rebuilt and found in the cassette, and the cassette reply equals the
  recorded `raw`. The harness reads Mem0's `text`, never `old_memory`. The no-ops are in the raw replies: `text`
  equals the memory we showed under that id. Mem0's own `old_memory` echo sometimes misquotes the shown memory,
  so the comparison is against the shown text, which is what Mem0 would update.
- **3b.** Changed-text UPDATEs are sorted by a fixed content-word rule (replaces / combines / other), plus a gold
  check of whether the replaced memory was the same slot. Findings:
  - S1's are all "replaces", mostly of an unrelated memory.
  - S1-rules' "combines" are nearly all one user (dev-u005), whose memories pile up into one growing blob.

## 2026-12-02 (cont.): Roadmap F6 → Gate 2

### Item 1: the three Sim settings (not a bug)
- **Each (p, q) has its own rng and stores.** A test shows that running other Sims first changes nothing.
- **Outcomes do differ per probe.** The equal paper-mix current, stale and clean in the F6 pilot are an
  arithmetic coincidence. One Sim gains revised probes and loses unrevised ones in amounts that cancel under
  0.8/0.2; `lost` differs. Per-probe list: `results/f6-sim-check-f6-pilot-dev10/qwen2.5_7b/table.md`.
- **Stated in `gold.py`:** all settings use seed 7, so they read the same uniform stream (common random numbers)
  until a false-merge choice shifts it. Kept, since it lowers variance across settings. The noise is not
  independent between settings.

### Item 2: D-scoring logged; combines count in every table
- **Logged** in `docs/design_decisions.md` as D-scoring.
- **The classifier moved** from `scripts/f6_s1_checks.py` to `s1.classify_update` without change (both reports
  regenerate byte-identically).
- **New column.** The harness merges table has a "combined memories" column: S1/S1-rules from their decisions,
  0 for keyed systems.

### Item 3: Gate 2 pass mark (fixed before the run)
- **Run:** all systems on the full dev split (50 users), qwen2.5:7b (`make gate2`), then `make gate2-report`.
- **Best S2:** the S2 variant with the highest paper-mix clean on this run, of the four. Picking it on the same
  data favours S2, so the mark is conservative for S4.
- **PASS** iff the paired user-level 95% CI of clean(S4) − clean(best S2) is entirely above 0, **and** S4's
  total false merges ≤ best S2's.
- **Code.** `mx.paired_bootstrap`: 1,000 replicates, seed 7, users resampled once per replicate, both systems
  scored on the same sample.
- **The report also gives:**
  - paired S4 − best S2 and S4 − S1 differences in clean, missed rate and false merges per preference statement;
  - results by revision type;
  - field and chooser accuracy;
  - S4 errors by cause: field > concept (shortlist / chooser) > other;
  - wall-clock time.
- **Caveat.** Dev users 0–9 were used for field-prompt revision 1. The report adds the same gate on users 10–49
  as a check; it is not the mark.
- **Order of work.** CLAUDE.md now has Gate 2 on the template dev first, with the rewording pass built
  alongside (Harsh, 2026-12-02).

### Item 4: rewording pass built (fake-model tests only; no real run yet)
- **Code.** `src/prefrev/bench/reword.py`, prompt `docs/prompts/reword.md`, `scripts/reword_prefrev.py`
  (`make reword`, `make reword-fake`).
- **Rewriter.** qwen2:7b, temperature 0, seed 7, cap 80 tokens (card App. F), through the recorder.
- **Scope.** Only preference statements are rewritten. Small talk and probes are unchanged. The test split is
  refused before prereg.
- **Kept spans.** Recovered from the split pools: concept phrase, holder words, strength adverb, context
  phrase, aspect wording. The prompt asks for them word for word.
- **Acceptance.**
  - Hard (Harsh): the phrase and holder words survive verbatim; no ontology label is added.
  - Proposed, on by default and switchable with `--checks`: context (phrase kept, no new context cue), intent
    (plan/past cue words outside the kept spans), polarity (strong cue verbs decide, weak cues only if there
    is none, a negation within 3 words flips a cue), and strength and aspect verbatim.
- **Self-test.** Every train and dev template sentence, and every template form of all three splits, passes
  every check unchanged.
- **Rejected or failed rewrites keep the template sentence.** Each row records `template_text` and
  `rewrite.status` (accepted, rejected with the failing checks, invalid, failure). Failures are counted and
  mark the run incomplete.
- **Not yet run.** It needs the GPU, which `make gate2` holds; one Ollama server at a time.

### Gate 2 result (full dev, 50 users, qwen2.5:7b)
- **Run.** `make gate2` at 226968d. Complete, with no failures, invalid replies, retries or transport errors.
  `summary.json` says dirty only because the cassettes grew during the run.
- **Result: PASS** on the pre-registered mark (best S2 = S2-eager-storekeys). It also passes on users 10–49
  alone, the users not used for field-prompt revision 1.
- **Full report:** `results/gate2-dev50/qwen2.5_7b/gate2.md` (`scripts/gate2_report.py`).

### Rewording pass, first real run (qwen2:7b, all checks)
- **Run.** `make reword` at e0573b8, complete, with no failures or invalid replies.
- **Accepted:** train 154 of 1,567, dev 12 of 849 (`results/prefrev-reworded/report.md`).
- **Why so few.** The rewriter rarely keeps the strength adverb, drops or rewords the concept phrase in about
  a third of replies, sometimes adds an ontology label (e.g. "movies", "music", "cuisine"), and opens almost
  every reply with "Hey there".
- **Checks too strict.** The rule-based polarity check also rejects correct paraphrases ("prefer not to",
  "not my cup of tea").
- **Not used anywhere yet.** The check set and prompt are pending Harsh's decision; nothing runs on this corpus.

## 2026-12-03: D-reword, switching the rewriter (Harsh)

- **qwen2:7b run kept as is.** Cassette, `results/prefrev-reworded/` (21e42ae). Acceptance as run, all eight
  checks: train 154 of 1,567, dev 12 of 849.

  Failing rewrites per check (train / dev):

  | check | train | dev |
  | --- | --- | --- |
  | strength | 1,069 | 786 |
  | phrase | 580 | 343 |
  | polarity (cue words) | 553 | 353 |
  | context (cue words) | 337 | 208 |
  | holder | 275 | 170 |
  | label | 258 | 158 |
  | intent (cue words) | 132 | 64 |
  | aspect | 102 | 66 |

- **Same replies under the new checks** (cassette replay, no GPU; `results/prefrev-reworded-rescored/report.md`):
  train 138, dev 6 accepted. The new one-sentence check fails 857 and 545, mostly the "Hey there!" openers.
- **Why we switch:** see `docs/design_decisions.md` D-reword.
- **New rewriter:** Claude as a coding agent, from the frozen `docs/prompts/reword_agent.md`.
  - **Checks in code:** must-keep spans verbatim (phrase, holder, strength; aspect wording when aspect ≠
    general, added at Harsh's choice), no added ontology label, one sentence.
  - **Dropped:** the cue-word checks.
  - **Audit:** 50 accepted dev rewrites drawn with Random(7), for Harsh to check by hand.
  - **Rewritten now:** dev only. Test is rewritten after the pre-registration tag.

## 2026-12-03 (cont.): agent rewrites of dev, pilot command, pre-registration draft

- **Agent rewrites.** The frozen instructions were committed first (e5ed6b4); the 849 dev rewrites by
  claude-opus-5-5 came after (2f69048). The code checks accepted 848.
  - **The one rejection:** dev-u024-t09 split the timing aspect "on weekends" off "live performances", so its
    template stays.
  - **For Harsh:** the hand audit, `results/prefrev-reworded-agent/dev/audit.md` (50 rows, Random(7)).
- **Pilot.** `make reworded-pilot` runs the 10-user reworded-dev pilot (qwen2.5:7b). It needs the GPU.
  - New harness options: `--data-root`, and `--skip` for the planned llama run without S1-rules and S2-strict.
  - **Change:** the calls table now omits a pass with no calls. Full runs are unchanged.
- **Pre-registration draft:** `docs/preregistration.md`, for Harsh's review; not tagged.
  - Failure modes counted by `scripts/prereg_failure_modes.py` (`results/prereg-failure-modes/table.md`).
  - `gate2_report.py --n-boot` added, for the 10,000-resample paired bootstrap.
- **OPEN before the tag:**
  - the PersonaMem harness and its answer prompt;
  - the test report script;
  - the H2 keep-both decision;
  - the dev audit and the pilot.

## 2026-12-03 (cont.): pre-tag brief: stance probes, ablations, H2 tests, PersonaMem, test report

- **Stance probes** (ours, descriptive): narrower and sibling probes from each narrower-exception case, checked
  against gold `Store.stance`. Dev has 41 narrower and 20 sibling probes (21 cases have no unstated sibling).
  - Gate 2 dev accuracy, narrower / sibling: S4 0.90 / 0.90, Oracle 1.0 / 1.0, S3 0.83 / 0 (exact match
    only).
- **Key-part ablations by replay**, with no model calls. The identity replay reproduces Gate 2.
  - On dev, removing intent or context adds the most false merges.
- **PersonaMem harness** (exploratory): S0, S2-eager-storekeys, S3, S4; S1 is left out for cost.
  - The fake smoke passes. The real smoke is persona 4: 12 control questions, 56 user turns.
  - `make personamem-smoke` needs the GPU and is for Harsh to run.
- **Test report:** `scripts/test_report.py`, checked on Gate 2 dev at 10,000 resamples
  (`results/test-report-dev-check/`).
  - H1 holds for both comparators.
  - Secondary on dev:
    - narrower-exception NI vs S3 does **not** hold (lower −0.100);
    - rephrasing missed merges are below S3 and S4-lookup.
  - The failure-mode counting is now shared (`prefrev.harness.failure_modes`). Its output is unchanged.
- **Pre-registration updated.** Still open: the reworded-dev pilot and the PersonaMem smoke. Not tagged.

## 2026-12-03 (cont.): decisions before the tag (Harsh)

- **Reworded-dev pilot** (10 users, qwen2.5:7b): complete, committed (`results/f7-pilot-reworded-dev10/`).
  - It replays offline to the same table.
  - Replaying in place overwrote the live `summary.json`. The live copy was restored from a backup taken just
    before.
- **Replay** now writes to `<run>/replay/` in f5_pilot, personamem_run, gate1 and reword_prefrev
  (`prefrev.runinfo.run_dirs`), with tests.
- **Rewording scope:** rewording changes the sentence frame only. Concept phrases stay verbatim, and phrase
  variation comes from the disjoint phrase pools. Recorded in the pre-registration §3 and in D-reword.
- **PersonaMem budget:** k = 6, B = 6,000 for PersonaMem only; PrefRev keeps B = 800. Settable with
  `--k`/`--budget`, and recorded in `summary.json`.
  - Reason: user-turn lengths (`results/turn-lengths/table.md`, new `scripts/turn_lengths.py`), and the base
    paper's larger budget on public corpora (1,200; card §1).
  - Smoke at B = 800 (`results/personamem-smoke/`): at most 1 fact per block, and S0, S3 and S4 gave identical
    answers.
  - Smoke at B = 6,000 (`results/personamem-smoke-b6000/`): 6 facts in every block.
    - S4 differs from S0 in 10 of 12 blocks and 4 of 12 answers.
    - S3 equals S0, because S3 closed no facts for this persona.
- **Pre-registration:** no OPEN items left. Not tagged.

## 2026-12-03 (cont.): prereg-v1

- **Final pre-tag edits** (Harsh):
  - the test seed is stated: 303;
  - the test-rewording audit uses the dev procedure;
  - if 3 or more of 50 rewrites are unfaithful, the instructions are not revised: the error rate is reported,
    and the template results get equal weight.
- **New guard, `require_after_prereg`:** rewording and runs on test need a `prereg-*` tag in HEAD's history.
  Generation keeps `require_prereg` (tag on HEAD, clean tree).
  - **Why:** otherwise every test run would be refused once the split was committed after the tag.
  - **Tests:** the refusal tests now apply only before the tag.
- **Tag:** `prereg-v1` on this commit.

## 2026-12-03 (cont.): deviation, test report output wording

- **Change to frozen analysis code** (`scripts/test_report.py`, frozen at `prereg-v1`), output text only:
  - a header line gives the run's `complete` flag and commit (prereg §3: incomplete runs are reported as
    incomplete);
  - H3 parts whose runs were not passed now read "pending" instead of "not run".
- **Why:** Harsh wants the H1/H2 report on the primary run as soon as it finishes, before the H3 runs exist.
- **Unchanged:** H1/H2/H3 logic, tests, margins, resamples. Rerun on the Gate 2 dev run: `test_report.json`
  byte-identical to `results/test-report-dev-check/`, and the .md differs only in those lines.
- **New target:** `make test-report-primary` (reworded test, qwen2.5:7b, 10,000 resamples, output in the run folder).

## 2026-12-03 (cont.): primary run done; report wording, LaTeX tables, one post-hoc check

- **Primary run** (`results/test-reworded/qwen2.5_7b/`): complete, 0 failures. `summary.json` says dirty;
  `NOTE.md` there explains why (no file the run executes was uncommitted). Rule from now on: commit everything
  before starting a run.
- **Deviation, test report output only** (`scripts/test_report.py`, frozen at `prereg-v1`):
  - quotes the H1 decision rule verbatim from `docs/preregistration.md` at the tag;
  - words each verdict as "H1 holds against X" or "H1 is not supported against X (failed: <test>)";
  - adds a description of S1 (UPDATE answers, no-op UPDATEs, lost-value rate), marked as not a test;
  - writes LaTeX tabulars and macros to `<run>/tables/`, which the paper `\input`s.
  - Unchanged: every pre-existing key in `test_report.json` is identical (checked against the committed file).
- **Post-hoc, exploratory** (`scripts/posthoc_sibling_noanswer.py`, `<run>/posthoc/`): why S4 gave no answer
  on 4 of 13 unstated-sibling stance probes. Not pre-registered; descriptive only.

## 2026-12-04: template run done; H3 table for the paper

- **Template run** (`results/test-template/qwen2.5_7b/`): complete, 0 failures; dirty only from its own
  cassettes. H3 template filled in `test_report` (H1/H2 numbers unchanged).
- **Deviation, test report output only** (`scripts/test_report.py`): writes `tables/h3.tex` (H1's clean
  comparison per secondary run, "pending" until its run is given) and `HThree*` macros. No test, margin or
  JSON number changes; `test_report.md` and `.json` regenerate byte-identical.

## 2026-12-04 (cont.): llama run done; post-hoc S1 extraction check; H3 in the paper

- **Llama run** (`results/test-reworded/llama3.2_3b/`): complete, 0 failures, 3 invalid replies counted.
  Dirty only from this run's own embeddings in the nomic cassette. H3 llama filled in `test_report`.
- **Post-hoc, exploratory** (`scripts/posthoc_s1_extraction.py`, `results/posthoc-s1-extraction/`):
  - S1's Mem0 extraction returned no facts for most preference statements with llama3.2:3b, few with qwen2.5:7b
    (counts in the report). This makes the pre-registered S4 − S1 comparison on llama uninformative.
  - Truncation check: every llama S1 extraction prompt counted with the model's own tokenizer (GGUF, stdlib
    BPE, checked against known llama-3 ids) under its Ollama chat template; none exceeds num_ctx.
- **Deviation, test report output only:** `macros.tex` gains S4 chooser accuracy per run given
  (`\ChooserAcc*`, from each run's metrics.json). No test or JSON number changes.

## 2026-12-04 (cont.): PersonaMem run done; all pre-registered runs complete

- **PersonaMem run** (`results/personamem-all-b6000/qwen2.5_7b/`, exploratory): complete, 0 failures, 220 invalid
  S2-eager-storekeys replies counted. Resumed after a reboot; `NOTE.md` there says `summary.json` timings cover
  only the resumed part. Dirty only from its own cassettes.
- **Deviation, test report output only:** `macros.tex` gains PersonaMem macros (`\PM*`: S4 accuracy and the
  S4 − X range on the two update types, how many intervals include zero, invalid S2 replies). No JSON change.
- **Paper:** H3 PersonaMem sentence from those macros; Section 4 states that a NONE choice falls back to the S3 key.

## 2026-12-04 (cont.): abstract, discussion, conclusion; post-hoc closure precision

- **Post-hoc, exploratory** (`scripts/test_report.py`, new section at the end of `test_report.md` and key
  `closure_precision` in the JSON): closure precision = correct / (correct + false merges), correct = expected −
  missed − x closed earlier, per system, user-level percentile CIs, plus paired S4 − X for the H1 comparators. Not
  pre-registered; it changes no pre-registered number.
- **Deviation, output only:** `macros.tex` gains the macros the abstract, discussion, conclusion and the new
  Sim-grid subsection use. Every number in those sections is a macro; each was checked against `test_report.md`
  and the run tables.

## 2026-12-04 (cont.): last paper placeholders; error and cost tables

- **Deviation, output only** (`scripts/test_report.py`): writes `tables/s4_errors.tex` (S4 merge errors by cause;
  wrong concept choices by relation to gold, both from the pre-registered failure modes) and `tables/cost.tex`
  (model calls and recorded model-seconds per turn per system, from the run's per-pass call table, table.md §1),
  a "Cost" section in `test_report.md`, a `cost` key in the JSON, and their macros. No pre-registered number changes.
- **Paper:** introduction main-finding sentence; §6.6 error analysis and cost, all numbers via macros, checked
  against `test_report.md` and `table.md`.
