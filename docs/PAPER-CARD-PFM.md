# Paper card: the base paper

Deng, H., & Sinchaisri, P. (2026). *Stale, Misattributed, or Late: Where Personal Memory Fails Before Generation.* arXiv 2610.10265v1 (7 Oct 2026; only version). The paper calls its reference memory layer "PFM".

Read in full from the arXiv HTML on 11 Nov 2026. Numbers below are copied from the paper with their table or section. **[GAP]** marks what the HTML does not state.

## 1. What the paper studies

- **The store (§3, Definition 1).** A fact is f = (z, E, P, κ, a, b, s): prompt text, entities, participants, an optional key κ naming a mutable slot, an active interval [a, b), and last-seen time. The active view at request t is every f with a ≤ τ_t < b.
- **Keyed updates (§3).** Revisions of a slot carry the same key and are applied in arrival order. Committing f′ with key κ at time u closes the active predecessor (b = u); the old fact stays as history. Proposition 1 says at most one value per key is active. If revisions arrive out of order, the *last to arrive* stays active, not the latest stated.
- **Controlled benchmark (§6, App. B).**
  - Per instance: 160 revision chains over **person or project slots**, such as a meeting room or a deadline. These are facts, not preferences.
  - Each chain has 0–4 revisions, and **80% of chains are revised**. Each instance also has 1,000 filler messages.
  - 240 queries per instance; 5 seeds (7, 11, 13, 17, 19) give 1,200 queries.
  - A query is an unfinished message that stops just before the value, so **each query asks about one slot**.
  - Pairs of people with the same first name create wrong-person competitors: 40–50 ambiguous queries per instance.
- **Rewritten corpus (§7.2, App. B).** qwen2:7b rewrote the chain messages for seeds 7, 11 and 13. 1,012 of 1,268 rewrites were accepted; a rewrite is accepted only if every name and value survives. All key assigners see this corpus.
- **LongMemEval corpus (§7.4, App. E).**
  - Turns ingested: "The corpus the store ingests is every user turn of those 78 questions plus every user turn of 160 further questions drawn at random from the other five question types, which serve as distractors." "Assistant turns are not ingested: the memory is of what the user said." (App. E, p. 14).
  - Stored units are sentences: the public-corpus stores use "a rule that keeps every sentence" (2.75 sentences per turn), and "the normalized (entity, attribute) pair becomes the key for the sentence carrying that value" (App. E, p. 14).
  - Ours: in the cleaned oracle file, 68 of the 78 knowledge-update questions mark exactly two answer turns (`results/data_inspection.md`). Drawing the 160 distractors with `random.Random(7)` from the 422 other questions gives 2,587 user turns, the §8 figure (`results/gate1/corpus.json`).
- **Retrieval (§6, App. A).**
  - The PFM ranker scores facts with BM25F, field weights text 1.0, entities 2.5, participants 2.0, k₁ 1.2, b 0.75.
  - It adds recency (half-life 30 days, floor 0.15), usage and a one-hop graph term.
  - It keeps **k = 6 facts within B = 800 characters** (1,200 on public corpora), from a shortlist of 50.
  - Plain BM25 over active facts, with participant names added to the query, is equivalent within ±0.02: 0.873 vs 0.877, TOST p = 0.038.
- **Memory block (App. C).** Header "[Relevant memory]", then one line per fact with its date and participants.
- **Key assigners (§4, §7.2, App. E).**
  - **Rule keys:** a key is assigned when a sentence names a gazetteer entity, a slot noun and a value of that slot's type.
  - **Model keys:** for each message the model returns entity, attribute and value, and "reuse[s] the same wording when a property recurs". The normalised (entity, attribute) pair is the key. Models: llama3.2:3b, qwen2:7b, qwen2.5:7b, qwen2.5:14b.
  - **Store-keys variant:** adds the ten existing keys with the largest token overlap and asks the model to copy an existing pair when appropriate.
  - **Model updates (Mem0-shaped):** a model decision over "the five highest-scoring active facts by PFM's own ranking" (App. B, p. 12).
  - **[GAP]** No verbatim prompt is published.
    - *PDF check (2026-12-01): still not published.* The only verbatim prompt in the PDF is the response-level prompt (App. C, p. 13). The key prompt is described in words only: "For each turn the model returns an entity, attribute, and value and is instructed to reuse the same wording when a property recurs" (App. E, p. 14). The Mem0-shaped path: "the model-resolved path shows the model the five highest-scoring active facts by PFM's own ranking" (App. B, p. 12). Token caps: "at most 80 tokens for a rewrite, 48 for a key, and 8 for an update decision" and, for §7.4, "at most 32 tokens for an open-domain key and 32 for a label span" (App. F, p. 15).

## 2. Metric definitions (§3, Eq. 1)

Per query t, with retrieved block S. For a fact f: R(f) = 1 if f states the requested slot, I(f) = 1 if it is about the intended entity, V(f) = 1 if its value is still current. G = {f : R = I = V = 1}.

| Metric | Definition |
| --- | --- |
| Current-value recall | C = 1{S ∩ G ≠ ∅} |
| Stale exposure | 1{∃ f ∈ S : R = I = 1, V = 0} |
| Misattribution | 1{∃ f ∈ S : R = 1, I = 0} |
| Clean retrieval (answerable, G ≠ ∅) | C · (1 − stale) · (1 − misattribution) |
| Clean retrieval (unanswerable, G = ∅) | 1 − 1{∃ f ∈ S : R = 1} |
| Deadline-constrained clean | clean · 1{latency ≤ D} |
| Lost current value (Table 10) | share of queries whose current value is held by no active fact |
| Merge recall (Table 4, App. E) | both keyed × merged given both (the two answer-bearing turns of a question receive the same key) |

Missed and false merges are described in words, not formulas. A missed merge means revisions get different keys and both stay active. A false merge means a revision gets a wrong slot's key and can remove a current value. Model false merges were always to a wrong slot of the *correct entity* (Table 11).

## 3. Numbers we may reuse

**Table 1** (controlled benchmark, k = 6, B = 800, 1,200 queries):

| Store | Current | Stale | Wrong person | Clean |
| --- | --- | --- | --- | --- |
| Keyed | 0.998 | 0.000 | 0.121 | 0.877 |
| Keyless | 0.950 | 0.703 | 0.004 | 0.247 |

**Table 16** (injected key noise; each cell is clean / stale / current not active):

| p \ q | 0 | 0.05 | 0.1 | 0.2 |
| --- | --- | --- | --- | --- |
| 0 | 0.877 / 0.000 / 0.000 | 0.795 / 0.048 / 0.061 | 0.713 / 0.102 / 0.125 | 0.553 / 0.193 / 0.225 |
| 0.05 | 0.797 / 0.100 / 0.000 | 0.709 / 0.152 / 0.068 | 0.614 / 0.210 / 0.129 | 0.496 / 0.271 / 0.214 |
| 0.1 | 0.730 / 0.193 / 0.000 | 0.637 / 0.242 / 0.062 | 0.562 / 0.281 / 0.118 | 0.460 / 0.332 / 0.205 |
| 0.2 | 0.579 / 0.370 / 0.000 | 0.522 / 0.398 / 0.048 | 0.462 / 0.425 / 0.102 | 0.368 / 0.463 / 0.186 |
| 0.4 | 0.376 / 0.592 / 0.000 | 0.341 / 0.592 / 0.044 | 0.331 / 0.587 / 0.083 | 0.288 / 0.598 / 0.121 |

**[GAP]** The paper does not say how the noise is injected: per message or per revision, or which wrong key a false merge picks.
- *PDF check (2026-12-01): still unstated.* The only method statement is "Proposition 1 assumes that revisions of a slot share a key. We violate that premise directly after extraction." (§7.2, p. 6). Figure 3 (p. 21) says only "Keyed PFM under injected key errors (1,200 queries). Left: missed merges at rate p (q = 0). Right: false merges at rate q (p = 0)." Table 16 (p. 22) gives only "Key-noise grid: clean retrieval / stale exposure / share of queries whose current value is not active (1,200 queries per cell)." Appendix J ("Additional Results", p. 17) is an empty heading.

**Table 10** (rewritten corpus, 720 queries, seeds 7, 11, 13; "model updates" rows use seed 7 only):

| Construction | Key precision | Key recall | Clean | Lost |
| --- | --- | --- | --- | --- |
| Rule keys | 1.000 | 0.807 | 0.781 | 0.047 |
| Model keys: llama3.2:3b / qwen2:7b / qwen2.5:7b / qwen2.5:14b | 0.930 / 0.926 / 0.990 / 0.969 | 0.994 / 0.991 / 0.996 / 0.980 | 0.592 / 0.560 / 0.644 / 0.593 | 0.331 / 0.342 / 0.275 / 0.307 |
| Model updates (Mem0-shaped): same four models | – | – | 0.292 / 0.358 / 0.429 / 0.596 | 0.517 / 0.308 / 0.521 / 0.279 |
| Keyless | – | – | 0.243 | 0.047 |

**Table 4** (LongMemEval oracle release, knowledge-update questions; 32 of 78 qualify; stale and clean intervals about ±0.16):

| Key assignment | Both keyed | Merged given both | Merge recall | Cross-question | Stale | Clean |
| --- | --- | --- | --- | --- | --- | --- |
| Stateless, qwen2:7b | 0.438 | 0.000 | 0.000 | 0.042 | 0.688 | 0.219 |
| + store in the prompt | 0.500 | 0.125 | 0.062 | 0.294 | 0.594 | 0.250 |
| Stateless, qwen2.5:7b | 0.219 | 0.143 | 0.031 | 0.012 | 0.688 | 0.188 |
| No update resolution | – | – | – | – | 0.719 | 0.156 |

A question qualifies when its two answer-bearing turns (the old value and the new one) have spans that qwen2:7b copies verbatim ("copy, verbatim and in at most eight words, the span that answered the question at that time"). The spans must be at most ten tokens long and differ from each other. The caption counts 2,369 turns; §8 says 2,587 (the paper is inconsistent).

## 4. What our build must match to be comparable

| Point | Base paper | Our build |
| --- | --- | --- |
| What is stored | Facts about people or projects (room, deadline) | Preferences with a five-part key. This is our contribution, so it differs on purpose |
| What a query asks | One slot | **Slot probes**: each probe asks about one gold slot |
| Share of queries on changed values | 80% of chains revised | 80% of probes on slots revised at least once, 20% unrevised |
| Retrieval | PFM ranker, k = 6, B = 800 characters | BM25 over active facts with holder terms, k = 6, B = 800 (equivalent to the ranker within 0.02, Table 2). Oracle relevance only as a diagnostic |
| Metrics | §2 | Exactly §2. Any extra metric is labelled as ours |
| Lost current value | Per query | Per query, as in Table 10 |
| What key assigners see | Raw (rewritten) message text | Raw sentences. Gold fields only in a diagnostic mode, never in the headline |
| Rewriting | qwen2:7b; keep a rewrite only if every name and value survives | Same acceptance rule, and also reject any rewrite that contains an ontology label |
| Models | llama3.2:3b, qwen2:7b, qwen2.5:7b, qwen2.5:14b | qwen2.5:7b and llama3.2:3b; qwen2:7b for Gate 1 only; no 14B (6 GB GPU) |

## 5. Gate 1, proposed

Exact replication on the controlled benchmark is impossible: its data and code are not public, and Table 16's noise method is unstated. Two checks instead:

1. **Reproduce Table 4 on public data (the real reproduction).** Build S2, where the model writes the key, from §1 (stateless and store-keys variants). Run it with qwen2:7b on the LongMemEval knowledge-update questions and compare with the paper's rows. Pass marks, fixed now:
   - 25–40 questions qualify (paper: 32).
   - Stateless: merge recall ≤ 0.10 (paper 0.000), and both keyed within 0.438 ± 0.16.
   - Store-keys: merge recall ≤ 0.20 (paper 0.062), with a cross-question share above stateless (paper 0.294 vs 0.042).
   - This also shows our S2 matches the paper's key assigner.
   - *Result (2026-12-02): FAIL on one mark.* Stateless both keyed is 0.889, against 0.438 ± 0.16. The other four marks pass, and 27 questions qualify. The qualitative result reproduces: merge recall is 0.037 (stateless) and 0.111 (store-keys), and cross-question share is 0.097 and 0.278, against the paper's 0.042 and 0.294. The cause is that the key prompt is unpublished: our two wordings key 14% and 89% of turns, against the paper's 51%. Source: `results/gate1-run2/table.md` (tag `gate1-run2`); the decision is in `notebook.md` (2026-12-02).
2. **Check the shape against Table 16 on PrefRev.** Run the simulated keyer (gold keys with injected missed and false merges at rates p and q) across the same p × q grid with slot probes. The numbers won't match, because the benchmarks differ. The shape should: stale rises with p and approaches the keyless store; lost and clean move with q as in the table. Write down any gap and its cause.

## 6. Not settled from the HTML

- How Table 16's noise is injected (Figure 3 caption, Appendices J and M).
  - *PDF (2026-12-01): not settled.* "We violate that premise directly after extraction." (§7.2, p. 6) is the only description. Figure 3 caption (p. 21) and Table 16 caption (p. 22) give rates only. Appendix J (p. 17) is an empty heading. Appendix M uses the noise but doesn't define it: "Under injected key noise at p = q = 0.05, the memory block contains a superseded value on 18.3% of requests" (p. 20).
- Verbatim key-assigner and Mem0-shaped prompts. Email the authors; build from the descriptions meanwhile.
  - *PDF (2026-12-01): not settled; no verbatim prompt.* Key assigner: "For each turn the model returns an entity, attribute, and value and is instructed to reuse the same wording when a property recurs" (App. E, p. 14). Store-keys: "adds the ten existing keys with the largest token overlap and asks the model to copy an existing pair when appropriate" (App. E, p. 14). Mem0-shaped: "the model-resolved path shows the model the five highest-scoring active facts by PFM's own ranking" (App. B, p. 12). The PDF also says "Model outputs are cached by model, length, and prompt and included with the anonymous materials" (App. F, p. 15), so the prompts exist in the authors' materials.
- The LongMemEval turn count (2,369 vs 2,587).
  - *PDF (2026-12-01): still inconsistent, 2 places vs 1.* 2,369: "Table 4: Open-domain key assignment on 32 LongMemEval knowledge-update questions over 2,369 turns." (p. 7), and "these do: 1,198, 1,657 and 438 of 2,369 turns." (App. E, p. 14). 2,587: "we use 2,587 turns rather than the full corpus" (§8, p. 8). The ingested corpus is "every user turn of those 78 questions plus every user turn of 160 further questions drawn at random from the other five question types" (App. E, p. 14); our own count from that rule can tell which number fits.
- LongMemEval's licence; check before downloading.
  - *PDF (2026-12-01): no licence stated.* The only statement is "LongMemEval and LoCoMo are obtained from their original public sources and are not redistributed." (Reproducibility Statement, p. 9). The licence must come from the dataset's own source.
