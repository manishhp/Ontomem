# Which Preferences Compete? Ontology-Grounded Slot Keys for Preference Revision in LLM Memory

Dec 2, 2026 · @harsh patel

**\[Author names\]**, Dr. Somesh Nandi · RV College of Engineering, Bengaluru, India · \[emails\] **\[CHECK: author list, order, departments and corresponding author with the mentor\]**

**Keywords:** knowledge representation; preference revision; agent memory; ontologies; SKOS; SHACL; belief update; defeasible inheritance

**Target venue:** \[to be fixed; the text moves into the venue’s LaTeX template\]

## Draft status (remove before submission)

This is the complete paper skeleton, for a format and progress check. Sections 1–5 and 7 are written. Section 6 reports two completed stages: the reproduction of the base study (6.1) and the development-split comparison (6.2). Its remaining subsections are empty shells for the pre-registered test results.

- **\[RESULT: …\]** marks a number the test runs will produce. No result number is typed by hand; every figure shown comes from a script’s output file, named under its table.
- **\[CHECK: …\]** marks a detail to confirm against the repository before submission.
- Development-split numbers are labelled as such. They guided development and are not the headline; the headline comes from the test split, generated and run once after the pre-registration is tagged.
- Venue and page limit are not fixed yet. Appendices hold material that a page limit may push out of the main text.

## Abstract

An assistant with long-term memory must revise what it knows about a user as their tastes change. Recent work shows that a deterministic supersession rule retires outdated values reliably once a revision is filed under the same key as the value it replaces. The unsolved step is deciding which statements share a key. Keys written freely by a language model rarely merge true revisions, and model-judged updates silently delete preferences that are still valid.

Subjective preferences sharpen the difficulty. “I avoid seafood” and “I love sushi” coexist through specificity; “I loved Paris” and “I want to go back to Paris” differ in intent, not in truth. We define a preference slot by five parts: holder, concept, aspect, intent and context. Concepts come from a SKOS hierarchy, every write is validated with SHACL, and provenance is recorded with PROV-O. The language model only chooses among ontology concepts and typed values; it never invents a key.

In a pre-registered comparison that holds the store, update rule, retrieval and memory format fixed, we compare ontology-grounded keys with a keyless store, a Mem0-style updater, model-written keys and flat typed fields. The comparison runs on PrefRev, a new benchmark of preference revisions with gold keys, and on PersonaMem. We also reproduce the base study’s LongMemEval finding on public data. **\[RESULT: headline comparison of false merges, missed merges and clean retrieval, with intervals.\]** No model is trained, and every experiment runs on a laptop GPU with 6 GB of memory.

## 1 Introduction

Assistants increasingly remember their users. A user who says in March that they love sushi expects the assistant to know it in June. A user who says in June that they have gone off sushi expects the March preference to stop steering suggestions. Keeping such a memory current is a revision problem with two halves: a rule that retires an outdated value, and a decision about which stored value a new statement concerns.

The first half is largely solved. Keyed supersession stores each fact under a key that names a mutable slot; a new fact with the same key closes its predecessor and keeps it as history (Deng and Sinchaisri 2026; Yadav 2026; Wang 2026). Deng and Sinchaisri show that this rule removes stale values almost entirely when keys are right, and that keys are rarely right when a language model writes them. On their rewritten corpus, model-written keys produced clean memory blocks for 0.56–0.64 of queries, against 0.78 for a rule-based extractor, because wrong-slot merges deleted current values. On LongMemEval, model keys merged the two turns of a knowledge update for at most 6.2% of questions.

Their noise study prices each kind of error. With 5% of revisions filed under a new key, a stale value reaches 10% of prompts; with 5% filed under a wrong key, 6.1% of queries lose their current value altogether. The authors leave “a resolver operating over a richer schema” untested. This paper builds and tests one.

Preferences make the second half harder than facts about meeting rooms or deadlines, because whether two preference statements compete is not a matter of shared words.

- “I avoid seafood” and “I love sushi” share a topic but do not compete. Sushi is a kind of seafood, and the narrower statement is an exception, not a revision.
- “I loved Paris” and “I want to go back to Paris” share a target but answer different questions. One reports an experience; the other states a plan.
- “My partner hates horror films” says nothing about the user’s own taste.

Each case turns on a distinction that knowledge representation has long made explicit: subsumption, intent, context and the holder of an attitude. A free-text key leaves each of them to chance.

We therefore treat preference revision as a question of slot identity and answer it with a small ontology. A preference slot is a five-part key: holder, concept, aspect, intent and context. Concepts come from a SKOS hierarchy, so “sushi” and “seafood” are distinct slots joined by a broader link, and the read path, not the write path, decides that the specific preference wins. The language model is confined to choices. It picks a concept from a shortlist drawn from the hierarchy and fills four typed fields from closed value sets. SHACL shapes validate every write, and PROV-O records the utterance each preference came from.

Our contributions are:

1. **A formulation** of preference revision as slot identity: a five-part key, a supersession rule over it, and read-time rules that settle exceptions by specificity. The intent values (standing, past, plan) are justified from memory research, attitude theory and existing vocabularies.
2. **A small preference ontology**: a SKOS concept scheme with polyhierarchy over 13 everyday domains, SHACL shapes and PROV-O provenance, released with its competency questions.
3. **PrefRev**, a generator of preference revisions with gold keys. It covers seven revision types, probes one slot at a time as the base study does, and keeps phrase pools disjoint across splits.
4. **A controlled comparison** of five key-assignment strategies that share the store, update rule, retrieval and memory format, scored with the base study’s judge-free metrics, plus a reproduction of its LongMemEval result on public data.

**\[RESULT: one sentence stating the main finding, written after the test-set runs.\]**

## 2 Related work

Every ingredient of our method exists separately. What has not been tested is an ontology that defines preference slots, measured by how often revisions are filed under the right one.

**Memory for language-model agents.** Mem0 extracts facts from each turn and asks the model to add, update, delete or keep each fact against the most similar stored memories (Chhikara et al. 2025). Zep’s Graphiti engine keeps a temporal knowledge graph whose edges carry validity intervals; a model judges when a new edge invalidates an old one, and developers may prescribe entity and edge types (Rasmussen et al. 2025). Memanto uses a typed vector memory with 13 categories (Abtahi et al. 2026), and Yang et al. (2026) survey graph-based agent memory. Hu et al. (2026) show that unreported implementation details often outweigh architectural choices. We therefore hold everything fixed except key assignment.

**Stale and conflicting memories.** LongMemEval includes knowledge-update questions whose answer changed during the history (Wu et al. 2025). PersonaMem tracks preferences that evolve across sessions (Jiang et al. 2025). STALE, MemConflict, Memora and BeliefShift each show that assistants reuse outdated or conflicting memories (Chao et al. 2026; Tao et al. 2026; Uddin et al. 2026; Myakala et al. 2026). Several systems retire outdated facts deterministically, among them MemStrata, TOKI and a post-retrieval assembly pipeline (Yadav 2026; Wang 2026; Reddy and Challaram 2026). All assume that the key of the changing fact is known. Kumiho maps the AGM revision postulates onto a versioned graph memory but leaves the choice of which item a statement revises to the agent’s own conflict detection (Park 2026). Deng and Sinchaisri (2026) measure that choice directly. We adopt their store, metrics and probe design and change only the key.

**Ontologies for personal knowledge.** Middleton et al. (2004) inferred user interests over a topic ontology. Personal knowledge graphs represent preferences as reified RDF statements (Balog and Kenter 2019; Bernard et al. 2024). Dasgupta et al. (2026) extract likes, dislikes and viewings into a small RDF preference ontology, and name the updating of preferences over time as a capability such pipelines lack. OntoLogX and Salovskii and Gorshkova (2026) ground model extraction in an ontology and correct it through validation loops, but not for preferences or revision. Cao and Li (2026) use an ontology-guided memory graph to recall implicit preferences, again without revision.

The closest research precedent is Fortunate Recall (Mullick and Tüzun 2026), which files personal facts under a behavioural ontology of ten categories plus one and supersedes by slot key. In its ablation, generic lifecycle metadata in place of the typed ontology left correctness unchanged **\[CHECK: full text\]**. Our flat-typed baseline (S3) asks the same question, and our claim rests on what that design lacks: a concept hierarchy for exceptions, and exact counts of merge errors. The open-source OntoGr Agent Memory library keys facts by ontology-typed slots and closes the old value of a single-valued slot. It has no hierarchy, intent or evaluation, and we cite it as prior engineering.

**Slots and schemas in dialogue.** Task-oriented dialogue tracks a user’s goal as values in predefined slots (Budzianowski et al. 2018). Schema-guided tracking conditions on natural-language descriptions of each slot, so new services need no retraining (Rastogi et al. 2020). Our field definitions play the same role for preferences, with two differences. A dialogue state overwrites a slot within one conversation, whereas memory keeps history across sessions. And dialogue slots are flat, whereas preference slots are ordered by subsumption.

**Revision, update and inheritance.** The AGM postulates characterise rational revision of a belief set (Alchourrón et al. 1985). Katsuno and Mendelzon (1991) separate revision, where new information corrects a belief about a static world, from update, where the world itself has changed. A change of taste is an update in their sense. The earlier preference was true when stated, so we close it with an end time instead of discarding it. Our store revises a belief base indexed by slot keys rather than a logically closed theory, so the key, not a consistency check, decides what conflicts.

Read-time specificity follows defeasible inheritance: the most specific class that speaks to a question decides it (Touretzky 1986). A skeptical reasoner draws no conclusion when two equally specific paths disagree (Horty et al. 1987). Our “mixed” stance is that skeptical answer, and the polyhierarchy makes it necessary: sushi sits under both seafood and Japanese cuisine, a direct analogue of the classic Nixon diamond.

**Positioning.** We found no published work that evaluates ontology-defined slot keys, with a concept hierarchy, intent and context, for revising subjective preferences in language-model memory, measured by false and missed merges. We claim the first controlled evaluation of such keys, not the idea of typed slots. **\[CHECK: repeat the novelty search in the week before submission; last run 2 Dec 2026.\]**

## 3 Problem formulation

A user’s history is a sequence of utterances with timestamps. Some utterances state preferences; the rest are small talk. The memory must store each preference, decide which stored preference it revises, if any, and serve only valid preferences later.

**Preference facts.** A preference fact is a tuple

```latex
f = (h,\ c,\ a,\ i,\ x;\ \pi,\ \sigma;\ [b, e);\ s)
```

with holder h ∈ {self, partner, child, parent, friend, colleague}, concept c from the concept scheme, aspect a ∈ {general, price, quality, timing, place}, intent i ∈ {standing, past, plan} and context x ∈ {any, home, work, travel, social}. Polarity π ∈ {likes, dislikes} and strength σ ∈ {0.4, 0.7, 1.0} form the value. The interval \[b, e) records when the fact was active, with e = ∞ while it still is, and s is the source utterance.

**Slot key.** The key of a fact is its first five components:

```latex
\kappa(f) = \langle h,\ c,\ a,\ i,\ x \rangle
```

Polarity and strength are deliberately left out. A reversal such as “I’ve gone off sushi” therefore lands on the same key as the preference it reverses, and so does a change of strength.

**Supersession.** When a fact f′ is stored at time t, the active fact f with κ(f) = κ(f′), if there is one, is closed by setting its end to t, and f′ becomes active from t. Nothing is deleted. At any time at most one fact per key is active, matching Proposition 1 of Deng and Sinchaisri (2026). The rule is fixed and deterministic, so every difference between systems comes from the keys they assign.

**Merge errors.** Given gold keys, let E be the set of true revisions: pairs (f, g) of consecutive statements of one user with the same gold key. A system’s closure events are the pairs (f, g) in which storing g closed f.

- A **missed merge** is a pair (f, g) in E where f is still active immediately after g is stored. Both versions stay active, which is the base study’s definition in words.
- A **false merge** is a closure event (f, g) whose two facts have different gold keys. A valid preference has been retired by a statement about something else.

We report the missed-merge rate over E and false merges per preference statement stored. A false merge that removes a fact before its true revision arrives is counted once, as a false merge, and not again as a missed merge.

**Read-time stance.** Exceptions are settled when memory is read, never by retiring a fact. For a question about holder h, concept c, aspect a, intent i and context x, the candidates are the active facts that match h, a, i and x and whose concept is c or broader than c in the hierarchy **\[CHECK: whether context also inherits from any\]**. Let d be the length of the shortest broader-path from c to a candidate’s concept. The deciders are the candidates at the smallest d.

- If all deciders agree, their polarity is the stance. An inherited stance (d > 0) carries strength σ · 0.5 **\[CHECK: decay per step or once\]**.
- If the deciders disagree, the stance is *mixed*, and both facts are returned. Mixed exists only at read time; the SHACL shapes reject any attempt to store it.

With “I dislike seafood” and “I like Japanese food” stored, a question about sushi, which sits under both, returns mixed, and so does one about omakase below it. Prawns inherit the dislike and ramen the like. A single explicit statement about sushi ends the mix, because it is more specific than either parent.

Two properties follow directly from these definitions.

- **Exceptions never retire.** A statement about a narrower concept has a different key from one about its parent, so under correct keys it can never close the parent’s fact. Hierarchical conflict is resolved by specificity, not deletion.
- **Locality.** Storing a fact on concept c can change the stance only for c and concepts below it. Preferences elsewhere in the hierarchy are untouched.

## 4 Ontology-grounded slot keys

Our method changes one thing: how a statement gets its key. The model never writes a key in free text. It fills typed fields from closed value sets and picks a concept from a short list drawn from the ontology.

&#91;embedded content: Figure 1 · S4 write and read paths\]

Only steps 1 and 3 call a model. The key, its validation, supersession and the read-time stance are fixed rules over the ontology.

**Concept scheme.** The concepts form a SKOS concept scheme of 102 concepts over 13 everyday domains: books, dating, family relations, finance, food, home decoration, legal, medical, movies, music, study, therapy and travel **\[CHECK: final count in concepts.ttl; seeding from PersonaMem’s topics\]**. Concepts are linked by skos:broader, and a concept may have several parents: sushi sits under both Japanese cuisine and seafood. The deepest chain has four levels (food, Japanese cuisine, sushi, omakase). Each concept has one preferred label and several alternative labels. Labels that name a member rather than the concept itself, such as “espresso” for coffee, were removed so that a label match never jumps a level. We use SKOS rather than OWL classes because the hierarchy only has to order slots by generality; it carries no class axioms that a reasoner would have to keep consistent.

**Typed fields.** The other four key parts come from small closed sets, each value defined in one line in the extraction prompt.

- *Holder* names whose preference it is: the user, or a partner, child, parent, friend or colleague. A partner’s dislike of horror films and the user’s own taste never share a slot.
- *Aspect* names the facet of the concept the preference is about: the thing in general, or its price, quality, timing or place. Disliking the prices of holiday rentals is not disliking holiday rentals.
- *Intent* separates three kinds of statement that answer different questions: a *standing* attitude (“I love sushi”), a *past* experience (“I tried the new sushi bar and loved it”) and a *plan* (“I want to eat more sushi this year”).
- *Context* names where the preference holds: anywhere, at home, at work, when travelling or in social settings.

**Why these intent values.** The three values follow distinctions with independent support. Memory research separates general knowledge, including knowledge about oneself, from memories of particular events: semantic versus episodic memory (Tulving 1972), our standing versus past. The theory of planned behaviour treats attitudes and intentions as distinct constructs that predict different things (Ajzen 1991), our standing versus plan. The ReDial conversational-recommendation corpus labels each movie mention separately for whether the user has seen it and whether they liked it (Li et al. 2018), and the schema.org vocabulary keeps LikeAction and DislikeAction apart from WantAction (Schema.org 2026). Without intent in the key, “I want to eat more sushi this year” would retire “I love sushi”, which is a false merge. Desire and purchase intent are merged into plan because both look forward, and separating them rarely changes which stored preference a statement competes with.

**Validation and provenance.** SHACL shapes check every fact before it is stored. Each key part must take exactly one value from its set, the concept must belong to the scheme, polarity and strength must be valid, and the read-only value mixed is rejected. A SPARQL-based shape checks the graph-level invariant that at most one fact per key is active **\[CHECK: implemented as a shape or as a store check\]**. A write that fails validation is counted and not stored **\[CHECK: repair loop or reject\]**. Each fact points to the utterance it came from through prov:wasDerivedFrom, and a closed fact records the fact that closed it. The two standards do different jobs. The ontology gives concepts their meaning under the open-world assumption, where a missing fact is unknown. SHACL checks data quality under a closed-world reading, where a missing required field is an error.

**Assigning a key.** Each utterance passes through four steps.

1. **Field extraction.** One model call reads the utterance and returns, for each preference it states, the holder, aspect, intent, context, polarity, strength and the phrase naming what the preference is about. Small talk returns nothing. This call and its prompt are shared with the flat-field baseline (S3).
2. **Shortlist.** The phrase is matched against concept labels by an embedding model (nomic-embed-text; Nussbaum et al. 2024) and BM25, and the ten best concepts form a shortlist.
3. **Choice.** The model picks one concept from the shortlist, told to prefer the most specific concept that fits, or answers NONE when nothing fits **\[CHECK: how a NONE statement is stored\]**.
4. **Store.** The key is assembled from the chosen concept and the four fields, validated, and passed to the supersession rule.

An ablation, S4-lookup, replaces steps 2 and 3 with an exact match of the phrase against concept labels, which isolates the contribution of the model’s choice. Reading uses the same retrieval as every other system and adds the stance rules of Section 3 when a question concerns a concept with broader preferences on record.

## 5 Experimental setup

Every system shares one store, one supersession rule, one retriever, one memory-block format and one answer prompt. Only key assignment differs, so any difference in the results is attributable to the keys.

### 5.1 Hypotheses

The hypotheses, tests and analysis script were fixed in a pre-registration, committed and tagged before the test split was generated **\[CHECK: tag name and commit\]**. The comparators were fixed on the development split: S1, and the best-scoring S2 variant there, S2-eager-storekeys.

- **H1 (primary).** Against each comparator, S4 has higher clean retrieval, fewer false merges per preference statement, and a missed-merge rate no more than 0.05 above the comparator’s. H1 holds only if all six tests pass.
- **H2 (secondary).** (a) S4 misses fewer merges on rephrasings than S3 and S4-lookup, which isolates the ontology chooser. (b) On narrower-exception probes, S4 is no more than 0.05 worse than S3. (c) Removing intent, context, aspect or holder from S4’s recorded keys and replaying the store raises merge errors (descriptive).
- **H3 (secondary).** H1’s clean comparison also holds on the template test split and with llama3.2:3b. PersonaMem accuracy on the two update question types is reported as exploratory.

### 5.2 Systems

| Code | Key assignment | What it isolates |
| --- | --- | --- |
| S0 | None; every statement stays active | Lower bound: no update resolution |
| S1 | Mem0’s published prompts: the model sees the five most similar active memories and answers add, update, delete or none **\[CHECK: similarity measure\]** | Model-judged updates |
| S1-rules | S1, with the prompt also stating in words when two facts are the same memory | Whether stating the rule is enough |
| S2 | The model writes an (entity, attribute) key, stateless or shown the ten most overlapping stored keys, in two wordings | Keys without a schema, as in the base study |
| S3 | Shared typed fields plus a free-text phrase for what is liked | Typing without an ontology |
| S4 | Shared typed fields plus a concept chosen from a ten-item ontology shortlist (ours) | The full method |
| S4-lookup | S4 with exact label lookup instead of the model’s choice | The chooser’s contribution |
| Oracle | Gold keys | Ceiling under the shared retrieval |
| Sim(p, q) | Gold keys with missed merges at rate p and false merges at rate q | Link to the base study’s noise grid |

The base study publishes no verbatim key-assignment prompt. We therefore run S2 in two wordings fixed after the reproduction: a strict one that may return no key and an eager one that must return a key. Their keying rates bracket the base study’s. S1 follows Mem0’s own semantics: an update whose text equals the old memory leaves that memory unchanged, so it closes nothing.

### 5.3 PrefRev

PrefRev generates synthetic users who state, revise and qualify preferences over about eleven months. Each user makes 12 to 20 preference statements across three to five domains, mixed with two to four small-talk turns. Statements are drawn from seven revision types in three families.

- **Same key:** reversal, strength change and rephrasing. The new statement should close the old one.
- **Keep both:** narrower exception, intent shift, context-dependent preference, and distractors that change the holder or the concept. Both statements should stay active.
- **Single:** a preference that is never revised.

Each split draws its wording from its own phrase pools and templates, so no phrase used in development appears in the test set. At most 30% of dev and test statements name a concept by its exact ontology label; the rest paraphrase it. A validator replays every gold fact through the store and the SHACL shapes, and regeneration from the same seed is byte-identical. The training split has 100 users and 1,567 statements; the development split has 50 users, 849 statements, 143 small-talk turns and 659 probes **\[CHECK: final counts after the last regeneration\]**. The test split is generated only after the pre-registration is tagged.

**Probes.** Each probe asks about one gold slot at one time, as in the base study. Probes fall into three families: slots revised at least once, keep-both slots, and slots never revised. The headline figure weights revised and unrevised probes 0.8 and 0.2, matching the base study’s share of revised chains; keep-both probes are reported separately as our own measure.

**Rewording.** Template sentences read stiffly, so the evaluated statements are rewritten into natural conversation. Under our acceptance checks, the base study’s rewriter, qwen2:7b, produced usable rewrites for only 6 of 849 development statements: it added greetings and changed the words that carry the gold labels. We therefore rewrote with Claude (claude-opus-5-5, run through Claude Code), working from instructions frozen and committed before any rewrite.

The rewriter sees only the sentence and the spans it must keep: the concept phrase, the holder words, the strength adverb and, when the aspect is not general, its wording. Code accepts a rewrite only if every such span survives verbatim, no ontology label is added and the result is one sentence; otherwise the template sentence stays. On the development split, 848 of 849 rewrites were accepted. A separate session audited 50 randomly drawn accepted rewrites against the gold labels and found all 50 faithful, and an author’s spot-check of ten agreed **\[CHECK: auditor model; same family as the rewriter\]**. Training statements and probes stay templated, and the test split is reworded the same way after the tag.

### 5.4 Public data

**LongMemEval.** We reproduce the base study’s open-domain result (its Table 4) on the cleaned oracle release of LongMemEval, under the MIT licence. The corpus is the user turns of the 78 knowledge-update questions plus 160 randomly drawn distractor questions, 2,587 turns in all. A question qualifies when the old and new answer spans are copied verbatim by qwen2:7b, are at most ten tokens long and differ. Pass marks were fixed before the run.

**PersonaMem.** We use the 32k split (589 multiple-choice questions over 20 personas, MIT licence). Two question types concern updates and were fixed before any run: tracking the full evolution of a preference (139 questions) and recalling the reasons behind earlier updates (99). Only user turns are stored, and each question sees only the memory built before its position in the conversation. A fixed answer prompt picks one option using the memory block. This comparison is exploratory and covers S0, S2-eager-storekeys, S3 and S4; S1 is left out because it would add about eleven hours of model time. PersonaMem’s preferences are not limited to our catalogue, so it also shows how often the chooser abstains.

### 5.5 Metrics

Retrieval metrics follow the base study exactly. A stored fact is relevant (R) when its concept, aspect, intent and context match the probed slot, about the intended person (I) when its holder matches, and current (V) when its value equals the slot’s value at probe time. Each stored fact inherits these labels from the statement it came from.

| Metric | Definition | Source |
| --- | --- | --- |
| Current-value recall | The memory block holds a relevant, current fact about the right person | Base study |
| Stale exposure | The block holds a relevant fact about the right person whose value is outdated | Base study |
| Misattribution | The block holds a relevant fact about another person | Base study |
| Clean retrieval | Current, with nothing stale and nothing misattributed | Base study |
| Lost current value | No active fact holds the slot’s current value | Base study |
| Missed merges, false merges | As defined in Section 3; false merges per preference statement | Ours (base study defines them in words) |
| Stance accuracy | On questions about a narrower concept or an unstated sibling, the read-time stance matches gold | Ours, descriptive |
| Field and concept accuracy | Share of statements whose fields or concept match gold | Ours, diagnostic |
| Shortlist recall and NONE rate | Gold concept in the shortlist; share of NONE answers | Ours, diagnostic |
| Cost | Model calls and seconds per statement | Ours |

### 5.6 Retrieval, models and runs

Retrieval is BM25 (Robertson and Zaragoza 2009) over active facts, with the holder’s terms added to the query, keeping at most six facts within 800 characters. The memory block lists each fact with its date under the header “\[Relevant memory\]”. The base study found plain BM25 with participant names equivalent to its own ranker within ±0.02 (0.873 vs 0.877, TOST p = 0.038).

The main models are qwen2.5:7b (Qwen Team 2024) and llama3.2:3b (Grattafiori et al. 2024), served locally by Ollama at temperature 0 with a fixed seed; qwen2:7b (Yang et al. 2024) is used only for the reproduction. Every model call passes through a recorder keyed by model tag, weights digest, options and messages, and the recordings are released so every number can be replayed offline. A failed call is retried once, then counted as a failure; no default answer is ever substituted. All experiments run on one laptop GPU with 6 GB of memory.

### 5.7 Statistics and protocol

Users are the unit of analysis. Intervals come from a user-level bootstrap with 10,000 resamples and a fixed seed (Efron and Tibshirani 1993), and comparisons between systems are paired. Superiority tests require a two-sided 95% interval that excludes zero. The non-inferiority test compares the one-sided 95% bound with a margin of 0.05 (Schuirmann 1987). H1 is an intersection-union test: it holds only if every component test holds, so no multiplicity correction is needed (Berger 1982). Secondary results are reported with plain 95% intervals.

Development happened on the dev split only. Our field-extraction prompt received one documented revision there, adding one-line definitions and examples drawn from the training split by a fixed rule; the baseline prompts were not changed. A go/no-go check on dev (Section 6.2) preceded the pre-registration. The test split has 50 new users generated from a fresh seed and is run once.

## 6 Results

### 6.1 Reproducing the base study on public data

The base study’s central open-domain finding reproduces: model-written keys almost never file the old and new value of a knowledge update under one key. Merge recall was 0.037 for stateless keys and 0.111 with stored keys in the prompt, against 0.000 and 0.062 in the original. Showing stored keys also raised the share of keys shared across unrelated questions, from 0.097 to 0.278 (original: 0.042 to 0.294). Shared keys across questions are the precondition for false merges.

| Key assignment (qwen2:7b) | Questions | Both keyed | Merged given both | Merge recall | Cross-question | Stale | Clean |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Stateless, ours | 27 | 0.889 | 0.042 | 0.037 | 0.097 | 0.889 | 0.111 |
| Stateless, base study | 32 | 0.438 | 0.000 | 0.000 | 0.042 | 0.688 | 0.219 |
| Stored keys in prompt, ours | 27 | 0.741 | 0.150 | 0.111 | 0.278 | 0.778 | 0.222 |
| Stored keys in prompt, base study | 32 | 0.500 | 0.125 | 0.062 | 0.294 | 0.594 | 0.250 |
| No update resolution, ours | 27 | – | – | – | – | 0.926 | 0.074 |
| No update resolution, base study | 32 | – | – | – | – | 0.719 | 0.156 |

Ours from results/gate1/table.md; base study from its Table 4. Stale and clean intervals are about ±0.16 at this size.

Four of five pass marks fixed before the run were met. The fifth failed: our stateless wording keyed 89% of turns against 51% in the original, so “both keyed” overshot (0.889 against 0.438 ± 0.16). The original prompt is unpublished, so on PrefRev we run S2 in two wordings whose keying rates bracket the original’s. Invalid replies (10.6% of turns stateless, 19.8% with stored keys) stayed unkeyed and are counted. Stale exposure is higher than the original’s in every row, including the store with no update resolution, which points to the corpus or the memory block rather than to key assignment **\[CHECK: cause, e.g. the unpublished distractor draw\]**.

### 6.2 Development split: the go/no-go check

Before the pre-registration, every system ran once on the 50 development users with qwen2.5:7b and template sentences. The pass mark, fixed before the run, required S4’s clean retrieval to exceed the best S2 variant’s with a paired interval above zero, and no more false merges. S4 passed: clean 0.709 against 0.568 for S2-eager-storekeys, a paired difference of +0.140 \[+0.059, +0.229\], with 15 false merges against 137. On users 10–49, who were not used to revise the field prompt, the difference was +0.113 \[+0.012, +0.205\].

| System | Missed merges (of 190) | False merges | Clean \[95% CI\] | Stale | Lost |
| --- | --- | --- | --- | --- | --- |
| S0 | 190 | 0 | 0.430 \[0.373, 0.488\] | 0.486 | 0.000 |
| S1 | 138 | 31 | 0.500 \[0.432, 0.562\] | 0.380 | 0.290 |
| S1-rules | 130 | 66 | 0.500 \[0.439, 0.561\] | 0.344 | 0.280 |
| S2, strict (both variants) | 189–190 | 0 | 0.430 \[0.373, 0.488\] | 0.486 | 0.000 |
| S2-eager-stateless | 178 | 3 | 0.454 \[0.397, 0.515\] | 0.456 | 0.000 |
| S2-eager-storekeys | 111 | 137 | 0.568 \[0.498, 0.631\] | 0.243 | 0.105 |
| S3 | 134 | 0 | 0.613 \[0.552, 0.670\] | 0.278 | 0.000 |
| S4-lookup | 132 | 0 | 0.607 \[0.549, 0.662\] | 0.278 | 0.000 |
| S4 | 50 | 15 | 0.709 \[0.631, 0.775\] | 0.132 | 0.000 |
| Oracle | 0 | 0 | 0.815 \[0.757, 0.868\] | 0.000 | 0.000 |

Development split, 50 users, qwen2.5:7b, template sentences; from results/gate2-dev50/qwen2.5\_7b/gate2.md. Not the pre-registered test.

Three patterns stood out on dev.

- **S4 also beat S1 on every measure.** Clean +0.209 \[+0.129, +0.294\], missed-merge rate −0.463 \[−0.546, −0.380\] and false merges per statement −0.019 \[−0.035, −0.005\]. S1’s errors were destructive: 29% of its probes had lost their current value, largely because the model answered “update” while returning the old memory unchanged, which drops the new statement.
- **The concept layer catches rephrasings.** S3 and S4-lookup missed 65 and 63 of 65 rephrasings, because a new phrase gives a new key; S4 missed 20.
- **S4’s main weakness is choosing a broader concept.** Of its 118 wrong concept picks, 70 were an ancestor of the gold concept, which files a narrower exception under its parent. On narrower-exception probes S4 scored below S3, and the pre-registered non-inferiority test failed on dev (lower bound −0.100 against a margin of −0.05).

With S4’s keys, the read-time stance answered 90% of narrower-concept and 90% of unstated-sibling questions correctly, against 100% with gold keys; S3, which has no hierarchy, answered 83% and 0% (results/test-report-dev-check/). S4’s 50 missed merges split between field errors (24), chooser errors (22) and shortlist misses (4).

### 6.3 Main comparison on the PrefRev test split (H1)

**\[RESULT: one paragraph stating whether H1 holds, with the paired differences.\]**

| System | Missed-merge rate | False merges per statement | Current | Stale | Clean \[95% CI\] | Keep-both clean | Lost |
| --- | --- | --- | --- | --- | --- | --- | --- |
| S0 | — | — | — | — | — | — | — |
| S1 | — | — | — | — | — | — | — |
| S1-rules | — | — | — | — | — | — | — |
| S2-strict-stateless | — | — | — | — | — | — | — |
| S2-strict-storekeys | — | — | — | — | — | — | — |
| S2-eager-stateless | — | — | — | — | — | — | — |
| S2-eager-storekeys | — | — | — | — | — | — | — |
| S3 | — | — | — | — | — | — | — |
| S4-lookup | — | — | — | — | — | — | — |
| S4 (ours) | — | — | — | — | — | — | — |
| Oracle | — | — | — | — | — | — | — |

Test split, 50 users, reworded statements, qwen2.5:7b. Clean uses the base study’s mix (0.8 revised, 0.2 unrevised probes); keep-both clean is ours. **\[RESULT: source file\]**

| H1 test | S4 − S1 | S4 − S2-eager-storekeys |
| --- | --- | --- |
| Clean, difference \[95% CI\] | — | — |
| False merges per statement, difference \[95% CI\] | — | — |
| Missed-merge rate, difference \[one-sided 95% bound\] vs margin 0.05 | — | — |
| All three hold | — | — |

### 6.4 Which part of the key does the work (H2)

**\[RESULT: one paragraph per H2 part.\]**

| H2 test | Comparison | Estimate \[95% CI\] | Holds |
| --- | --- | --- | --- |
| (a) Missed merges on rephrasings | S4 vs S3 | — | — |
| (a) Missed merges on rephrasings | S4 vs S4-lookup | — | — |
| (b) Clean on narrower-exception probes, margin 0.05 | S4 vs S3 | — | — |

| S4 keys with one part removed (replay, no model calls) | Missed merges | False merges | Clean |
| --- | --- | --- | --- |
| None (S4 as run) | — | — | — |
| Without intent | — | — | — |
| Without context | — | — | — |
| Without aspect | — | — | — |
| Without holder | — | — | — |

| Read-time stance accuracy | Narrower concept | Unstated sibling |
| --- | --- | --- |
| S3 (exact matches only) | — | — |
| S4 | — | — |
| Oracle | — | — |

### 6.5 Robustness to wording and model (H3)

**\[RESULT: S4 minus each comparator in clean retrieval, with 95% intervals, on (i) the reworded test split with qwen2.5:7b (from 6.3), (ii) the template test split with qwen2.5:7b and (iii) the reworded test split with llama3.2:3b, the last without S1-rules and the strict S2 variants.\]**

### 6.6 Where the errors come from

**\[RESULT: field accuracy per field, concept accuracy, shortlist recall and NONE rate for S4; an error taxonomy of at least 50 failures, split into field errors, concept errors and retrieval misses.\]**

### 6.7 Simulated key noise

**\[RESULT: the Sim(p, q) grid on PrefRev beside the base study’s Table 16. The figures will differ; the shape should not: stale exposure rises with p toward the keyless store, and lost values rise with q. Each system’s measured (p, q) is placed on the grid.\]**

### 6.8 PersonaMem

**\[RESULT: exploratory. Accuracy on the two update question types (139 and 99 questions) for S0, S2-eager-storekeys, S3 and S4 with qwen2.5:7b, with 95% intervals, and the share of statements S4 left outside the catalogue (NONE).\]**

### 6.9 Cost

**\[RESULT: model calls and seconds per statement for each system.\]**

## 7 Limitations and discussion

**\[RESULT: discussion of what the results mean, written after the test-set runs.\]**

The limitations below are known before the results and hold whatever they show.

- **Synthetic language.** PrefRev statements start from templates. Disjoint phrase pools and a rewording pass reduce the risk that a system learns the templates, but the language is still narrower than real conversation. PersonaMem is also generated by a model, so no result here comes from real users.
- **One model family wrote, reworded and audited.** Claude wrote the harness under the authors’ direction, reworded the evaluation sentences and audited a sample of the rewrites. The guards are instructions frozen before use, no gold labels in the rewriter’s view, acceptance decided in code, and an author’s spot-check.
- **Catalogue coverage.** The ontology has about one hundred concepts in 13 domains. PrefRev contains no preference outside the catalogue, so the chooser’s ability to abstain is tested only on PersonaMem, and that comparison is exploratory and leaves out S1 for cost.
- **Small models.** All evaluated models have at most seven billion parameters, because the experiments run on a 6 GB GPU. The base study found that model size did not order its results, but larger models may narrow the gaps.
- **Unpublished baseline prompts.** The base study does not publish its key-assignment prompt, so S2 is bracketed by two wordings rather than matched exactly.
- **Tuning asymmetry.** Our field-extraction prompt received one documented revision on the development split, while the baselines ran as published. The go/no-go result held on the development users not used for that revision, and the test split was generated after it and run once.
- **Scoring by provenance.** Each stored fact inherits the gold labels of the statement it came from. When Mem0 merges two statements into one memory line, that line is scored through one source; this was rare on dev (1 such line for S1 and 15 for S1-rules).
- **Read-time rules are evaluated only on generated probes.** Most probes ask about a stated slot. The specificity and inheritance rules are scored on stance probes derived from narrower-exception cases, a descriptive measure.
- **Retrieval ceiling.** With six facts and 800 characters, even gold keys do not reach full current-value recall (Oracle clean 0.815 on dev). Absolute numbers depend on this budget; comparisons between systems share it.
- **Retiring is not deleting.** A closed fact stays in the store as history. A deployed system needs a separate deletion path for privacy requests.
- **Memory and sycophancy.** Retrieved user memories can push agents to over-align with the user (Xiang et al. 2026). Better-keyed memory does not remove that risk.
- **Scope.** English only, one seed and temperature 0.

## 8 Conclusion

**\[RESULT: written after the test-set runs. Planned shape: one sentence restating the problem (which stored preference a statement revises); one or two on the finding for H1 with its numbers; one on what the ablations say about the hierarchy and intent (H2); one on whether the gains held on reworded and public data (H3); one on what is released (ontology, shapes, PrefRev generator, harness and recorded model calls).\]**

## Acknowledgements

**\[To be written: RV College of Engineering, the Centre of Excellence and the AIML lab, and anyone else the authors wish to thank.\]**

## Ethics and data statement

No personal data was collected. PrefRev is synthetic, with invented users. LongMemEval (cleaned release) and PersonaMem are used under their MIT licences. Closing a fact hides it from retrieval but keeps it as history, so a deployed system would need a separate deletion path for privacy requests.

## Reproducibility statement

The ontology (Turtle), SHACL shapes, PrefRev generator, harness, analysis scripts, pre-registration, reworded sentences and every recorded model call are released at **\[repository URL\]**. The recorded calls let every reported number be replayed offline without a GPU. Models are served by Ollama at temperature 0 with a fixed seed, and each run summary lists the model tags and weight digests.

## Use of AI assistants

Claude (Anthropic) was used to write and test code under the authors’ direction, to reword the evaluation sentences as described in Section 5.3, to audit a sample of those rewrites, and to help draft and edit this text. The authors designed the study, fixed the hypotheses, checked the outputs and take responsibility for the content. **\[CHECK: the venue’s required disclosure wording\]**

## References

Titles and authors of arXiv entries were checked against their arXiv pages on 2 Dec 2026, or in the scope review of 14 Oct–10 Nov 2026. Preprints are not peer-reviewed unless a venue is given. **\[CHECK: venue status of each preprint before submission.\]**

- Abtahi, S. M., Rahnema, R., Patel, H., Patel, N., Fekri, M., Khani, T. (2026). Memanto: Typed Semantic Memory with Information-Theoretic Retrieval for Long-Horizon Agents. [arXiv:2604.22085](https://arxiv.org/abs/2604.22085).
- Ajzen, I. (1991). The theory of planned behavior. *Organizational Behavior and Human Decision Processes* 50(2), 179–211.
- Alchourrón, C. E., Gärdenfors, P., Makinson, D. (1985). On the logic of theory change: Partial meet contraction and revision functions. *Journal of Symbolic Logic* 50(2), 510–530.
- Balog, K., Kenter, T. (2019). Personal knowledge graphs: A research agenda. *ICTIR 2019*.
- Berger, R. L. (1982). Multiparameter hypothesis testing and acceptance sampling. *Technometrics* 24(4), 295–300.
- Bernard, N., et al. (2024). PKG API: A tool for personal knowledge graph management. *WWW 2024 Companion*. [arXiv:2402.07540](https://arxiv.org/abs/2402.07540).
- Budzianowski, P., et al. (2018). MultiWOZ: A large-scale multi-domain Wizard-of-Oz dataset for task-oriented dialogue modelling. *EMNLP 2018*.
- Cao, …, Li, … (2026). Ontology-guided long-term agent memory for conversational RAG. *MLSys 2026*. [Paper](https://proceedings.mlsys.org/paper_files/paper/2026/file/2fb4be70fc9668e9ec2c71b34fb127d4-Paper-Conference.pdf). **\[CHECK: full author names\]**
- Chao, H., Bai, Y., Sheng, R., Li, T., Sun, Y. (2026). STALE: Can LLM agents know when their memories are no longer valid? [arXiv:2605.06527](https://arxiv.org/abs/2605.06527).
- Chhikara, P., Khant, D., Aryan, S., Singh, T., Yadav, D. (2025). Mem0: Building production-ready AI agents with scalable long-term memory. [arXiv:2504.19413](https://arxiv.org/abs/2504.19413).
- Cotti, …, et al. (2026). OntoLogX. *Advanced Intelligent Systems*. doi:10.1002/aisy.202501381. [arXiv:2510.01409](https://arxiv.org/abs/2510.01409). **\[CHECK: full title and authors\]**
- Dasgupta, Spadea, Seneviratne (2026). From “Strings” to “Things” for personal knowledge graphs. *TEXT2KG workshop at ESWC 2026*, CEUR Vol-4233.
- Deng, H., Sinchaisri, P. (2026). Stale, misattributed, or late: Where personal memory fails before generation. [arXiv:2610.10265](https://arxiv.org/abs/2610.10265).
- Efron, B., Tibshirani, R. J. (1993). *An Introduction to the Bootstrap*. Chapman & Hall.
- Grattafiori, A., et al. (2024). The Llama 3 herd of models. [arXiv:2407.21783](https://arxiv.org/abs/2407.21783).
- Horty, J. F., Thomason, R. H., Touretzky, D. S. (1987). A skeptical theory of inheritance in nonmonotonic semantic networks. *AAAI 1987*, 358–363.
- Hu, S., Wei, Y., Ran, J., Yao, Z., Han, X., Wang, H., Chen, R., Zou, L. (2026). Does memory need graphs? A unified framework and empirical analysis for long-term dialog memory. *ACL 2026*. [arXiv:2601.01280](https://arxiv.org/abs/2601.01280).
- Jiang, B., Hao, Z., Cho, Y.-M., Li, B., Yuan, Y., Chen, S., Ungar, L., Taylor, C. J., Roth, D. (2025). Know me, respond to me: Benchmarking LLMs for dynamic user profiling and personalized responses at scale. [arXiv:2504.14225](https://arxiv.org/abs/2504.14225).
- Katsuno, H., Mendelzon, A. O. (1991). On the difference between updating a knowledge base and revising it. *KR 1991*, 387–394.
- Knublauch, H., Kontokostas, D. (2017). Shapes Constraint Language (SHACL). W3C Recommendation.
- Lebo, T., Sahoo, S., McGuinness, D. (2013). PROV-O: The PROV Ontology. W3C Recommendation.
- Li, R., Kahou, S. E., Schulz, H., Michalski, V., Charlin, L., Pal, C. (2018). Towards deep conversational recommendations. *NeurIPS 2018*.
- Middleton, S. E., Shadbolt, N. R., De Roure, D. C. (2004). Ontological user profiling in recommender systems. *ACM Transactions on Information Systems* 22(1), 54–88.
- Miles, A., Bechhofer, S. (2009). SKOS Simple Knowledge Organization System Reference. W3C Recommendation.
- Mullick, A., Tüzun, E. (2026). Fortunate Recall: Ontology-driven memory lifecycle management for persistent coherence in LLMs. [arXiv:2609.10413](https://arxiv.org/abs/2609.10413).
- Myakala, P. K., Agrawal, M., Manche, R. (2026). BeliefShift: Benchmarking temporal belief consistency and opinion drift in LLM agents. [arXiv:2603.23848](https://arxiv.org/abs/2603.23848).
- Nussbaum, Z., Morris, J. X., Duderstadt, B., Mulyar, A. (2024). Nomic Embed: Training a reproducible long context text embedder. [arXiv:2402.01613](https://arxiv.org/abs/2402.01613).
- OntoGr Agent Memory. Open-source library. **\[CHECK: repository link and version\]**
- Park, Y. B. (2026). Graph-native cognitive memory for AI agents: Formal belief revision semantics for versioned memory architectures. [arXiv:2603.17244](https://arxiv.org/abs/2603.17244).
- Qwen Team (2024). Qwen2.5 technical report. [arXiv:2412.15115](https://arxiv.org/abs/2412.15115).
- Rasmussen, P., et al. (2025). Zep: A temporal knowledge graph architecture for agent memory. [arXiv:2501.13956](https://arxiv.org/abs/2501.13956).
- Rastogi, A., Zang, X., Sunkara, S., Gupta, R., Khaitan, P. (2020). Towards scalable multi-domain conversational agents: The schema-guided dialogue dataset. *AAAI 2020*.
- Reddy, Challaram (2026). Reliable post-retrieval assembly for agent memory: Separating evidence extraction from policy execution. [arXiv:2606.01435](https://arxiv.org/abs/2606.01435) (v2).
- Robertson, S., Zaragoza, H. (2009). The probabilistic relevance framework: BM25 and beyond. *Foundations and Trends in Information Retrieval* 3(4), 333–389.
- Salovskii, Gorshkova (2026). Automatic ontology construction using LLMs as an external layer of memory, verification, and planning. [arXiv:2604.20795](https://arxiv.org/abs/2604.20795).
- Schema.org (2026). LikeAction, DislikeAction and WantAction. [schema.org](https://schema.org/WantAction), accessed December 2026.
- Schuirmann, D. J. (1987). A comparison of the two one-sided tests procedure and the power approach for assessing the equivalence of average bioavailability. *Journal of Pharmacokinetics and Biopharmaceutics* 15(6), 657–680.
- Tao, Z., Zhao, J., Liu, P., Xi, D., Chen, Y., Xu, W., Li, Z. (2026). MemConflict: Evaluating long-term memory systems under memory conflicts. [arXiv:2605.20926](https://arxiv.org/abs/2605.20926).
- Touretzky, D. S. (1986). *The Mathematics of Inheritance Systems*. Morgan Kaufmann.
- Tulving, E. (1972). Episodic and semantic memory. In E. Tulving and W. Donaldson (eds.), *Organization of Memory*, 381–403. Academic Press.
- Uddin, M. N., Shubham, K., Blanco, E., Baral, C., Wang, G. (2026). From recall to forgetting: Benchmarking long-term memory for personalized agents. *Findings of ACL 2026*. [arXiv:2604.20006](https://arxiv.org/abs/2604.20006).
- Wang (2026). TOKI: A bitemporal operator algebra for contradiction resolution in LLM-agent persistent memory. [arXiv:2606.06240](https://arxiv.org/abs/2606.06240).
- Wu, D., et al. (2025). LongMemEval: Benchmarking chat assistants on long-term interactive memory. *ICLR 2025*. [arXiv:2410.10813](https://arxiv.org/abs/2410.10813).
- Xiang, Z., Chen, Z., Tang, Y., Wei, Z., Ning, R., Lin, Y., Zhang, Q., Su, J. (2026). MemSyco-Bench: Benchmarking sycophancy in agent memory. [arXiv:2607.01071](https://arxiv.org/abs/2607.01071).
- Yadav (2026). Temporal validity in retrieval memory: Eliminating stale-fact errors for AI agents over evolving knowledge. [arXiv:2606.26511](https://arxiv.org/abs/2606.26511).
- Yang, A., et al. (2024). Qwen2 technical report. [arXiv:2407.10671](https://arxiv.org/abs/2407.10671).
- Yang, et al. (2026). Graph-based agent memory: Taxonomy, techniques, and applications. [arXiv:2602.05665](https://arxiv.org/abs/2602.05665).

## Appendix A: Prompts

Every prompt is released verbatim in the repository and was frozen before the test split existed. **\[The full text goes here or in supplementary material, depending on the page limit.\]**

| Prompt | Used by | Status |
| --- | --- | --- |
| Field extraction, revision 1 (definitions and examples) | S3, S4, S4-lookup | One documented revision on dev; revision 0 kept |
| Concept choice from a ten-item shortlist | S4 | Unchanged since the pilot |
| Mem0 fact extraction and update | S1 | Mem0’s published prompts, verbatim |
| Mem0 update with the same-memory rule in words | S1-rules | Ours, fixed before any run |
| Model-written keys, strict and eager, stateless and store-keys | S2 | Wordings fixed after the reproduction |
| Rewording instructions | Test-set preparation | Frozen before any rewrite |
| PersonaMem answer prompt | All PersonaMem runs | Frozen in the pre-registration |

**\[CHECK: file names in docs/prompts/ for each row.\]**

## Appendix B: Ontology excerpt

The food branch shows the polyhierarchy: sushi and omakase sit under both Japanese cuisine and seafood.

- food
  - drinks: coffee, wine
  - Italian cuisine: pasta, pizza
  - Japanese cuisine: ramen, sushi (narrower: omakase)
  - meat: beef, chicken
  - seafood: prawns, sushi (narrower: omakase)
  - spicy food

```turtle
:sushi a skos:Concept ;
    skos:inScheme :preferences ;
    skos:prefLabel "sushi"@en ;
    skos:broader :japanese_cuisine , :seafood .
```

**\[CHECK: IRIs, labels and scheme name as in concepts.ttl; add one SHACL shape excerpt from shapes.ttl.\]**

## Appendix C: PrefRev examples

Template statements from the development split, with their gold keys (holder | concept | aspect | intent | context).

| Revision type | Earlier statement | Later statement | Gold keys |
| --- | --- | --- | --- |
| Reversal (same key) | “I truly steer clear of budgeting money, as a rule.” | “For the record, I truly appreciate budgets.” | Both self \| budgeting \| general \| standing \| any |
| Strength change (same key) | “I gave date nights at restaurants a go the other week and utterly disliked it.” | “… and sort of disliked it.” | Both self \| dinner\_dates \| general \| past \| any |
| Narrower exception (keep both) | “I sort of go for going travelling, as a rule.” | “For the record, I completely detest trips to the hills.” | self \| travel … then self \| mountains … |
| Intent shift (keep both) | “I’m completely put off by revision.” | “My last go at study time left me completely happy.” | self \| study \| general \| standing … then … \| past … |

**\[CHECK: regenerate these rows from the final dev split and add each statement’s reworded version from data/prefrev/reword/dev.jsonl, plus one probe.\]**

## Appendix D: Pre-registration summary

The pre-registration (docs/preregistration.md, tag **\[CHECK\]**) fixes the hypotheses and comparators of Section 5.1, the margins and tests of Section 5.7, the analysis script, the systems and models for each run, every prompt in Appendix A, and the failure modes named in advance. The chief one is the chooser picking a broader concept: 70 of its 118 wrong picks on dev were an ancestor of the gold concept.

## Appendix E: Additional results

**\[RESULT: full tables for the template test split and the llama3.2:3b run; results by domain; the error taxonomy of at least 50 failures; cost per system.\]**
