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
