# CLAUDE.md: read this first, every session

## What this repo is for

One research question, for a workshop paper: **when an assistant's memory gets a new preference statement, which stored preference does it replace? Do slot keys built from an ontology (concept hierarchy + intent + context) make fewer wrong and missed merges than keys a language model makes up, on realistic wording, and what does each part contribute?**

This is research code only: no web app, API, SDK or Docker.

## What to trust, in order

1. **Harsh's Scope doc and Roadmap** (claude.ai docs you can't open). They are the plan; Harsh relays changes. If something here seems to conflict with the plan, stop and ask.
2. **`docs/PAPER-CARD-PFM.md`**: the base paper's exact definitions, numbers and the Gate 1 target. Metrics must match its §2.
3. This file.

## Design in one paragraph

- **Facts and keys.** Each preference is stored as its own fact. Its slot key is ⟨holder, concept, aspect, intent, context⟩. Polarity (likes or dislikes) is the value, not part of the key, so a reversal lands on the same key.
- **Updates.** A new fact with the same key closes the old one. Nothing is deleted; the old fact stays as history with its end time.
- **Concepts.** They come from a SKOS hierarchy, and SHACL checks every fact before it is stored.
- **Reading.** Rules run at read time: the more specific preference wins over the general one. Fixed Python code applies them, with no model involved.

## Systems

All systems share the store, the update rule, retrieval, the memory-block format and the answer prompt. Only key assignment differs.

| Code | System |
| --- | --- |
| S0 | No update resolution (keyless store) |
| S1 | Mem0-style updater: the model sees the 5 most similar active memories and answers ADD / UPDATE / DELETE / NONE (Mem0's published update prompt). Variant **S1-rules**: the prompt also states in words when two facts are the same memory |
| S2 | The model writes the key, as in the base paper: entity, attribute, value. Two variants: **stateless** and **store-keys** (card §1) |
| S3 | Flat typed fields (holder, aspect, intent, context) plus a free-text "what"; no ontology |
| S4 | Ontology keys (ours). The model picks a concept from a shortlist; it is told to prefer the most specific concept and may answer NONE |
| S4-lookup | Ablation: exact label lookup instead of the model chooser |
| Oracle | Gold keys (ceiling) |
| Sim | Gold keys with injected missed and false merges at rates p and q |

## Rules

**Where numbers come from**
- **Only from scripts that write to `results/`.** Never hand-edit `results/` or type a figure into a doc.

**Model calls**
- **Every model call goes through one cached recorder.** Cache identity = model tag + digest + options + messages + schema. Cassettes go in `results/cassettes/<tag>-<digest12>.jsonl` and are committed. Offline replay fails on any request that isn't recorded.
- **Ollama settings:** temperature 0, seed 7, explicit `num_ctx`. Every `summary.json` records the model tag, digest, quantisation, options, git commit and a `complete` flag.
- **Failures are counted, never hidden.** Retry once, then record and count the failure, and mark the run incomplete. Never substitute a default answer silently.

**Benchmark**
- **Hygiene.** Train, dev and test use disjoint *phrase pools*, not just disjoint sentence templates. The test split is generated only after the pre-registration commit is tagged; nothing runs on it before then.
- **Robustness tests use real model output**, never hand-picked corruptions that a repair table already knows.
- **Probes follow the paper card.** Each probe asks about one slot, and 80% of probes are on revised slots. Retrieval uses k = 6 facts and B = 800 characters.

**Statistics**
- **Cluster at the user level.** Use user-level bootstrap intervals and paired tests.
- **"As good as" claims need TOST** with a margin set in advance.

**Working style**
- **Test everything without a GPU.** Every system and metric has tests that use a scripted fake model.
- **Keep it simple.** Ask before adding a dependency, and make small commits whose message says what changed and why.
- **Plan first.** Start each task in plan mode and name the roadmap item it serves.

## Models and machine

- **Main models:** `qwen2.5:7b` and `llama3.2:3b`. `qwen2:7b` is for Gate 1 only. The GPU has 6 GB, so no 14B models. Run one Ollama server at a time.
- **Machine:** WSL2 Ubuntu, RTX 3050 with 6 GB, 16 GB RAM, Python 3.11, Ollama 0.17.6. qwen2.5:7b loads at 4.9 GB and runs 100% on the GPU at about 27 tokens/s. A short call takes 0.5–0.9 s.

## Order of work

1. Setup and data inspection (PersonaMem, LongMemEval).
2. Gate 1: S2 reproduces the base paper's LongMemEval Table 4 (card §5).
3. Ontology v0, SHACL shapes, and the PrefRev generator with slot probes.
4. Systems S0–S4 on one harness, then a 10-user pilot.
5. Gate 2 on template dev (S2 vs S4), while the rewording pass is built; rewritten-corpus runs follow.
6. Pre-register and tag, generate a fresh test split, run the main experiments, then PersonaMem.
