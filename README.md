# prefrev

Research code for one workshop-paper question: when an assistant's memory receives a new
preference statement, which stored preference should it replace? We compare slot keys built from
an ontology (concept hierarchy + intent + context) against keys a language model makes up, on
realistic wording, and measure what each key part contributes. Base paper and metric definitions:
`docs/PAPER-CARD-PFM.md`. Working rules: `CLAUDE.md`. Lab log: `notebook.md`.

This is research code only: no web app, API, SDK or Docker.

## Setup

Requires Python 3.11 and [uv](https://docs.astral.sh/uv/). Ollama (localhost:11434) is needed
only for real model runs, not for tests.

```bash
uv venv -p 3.11 .venv
uv pip install --python .venv/bin/python -r requirements.txt -e .
# exact transitive versions used so far: requirements.lock
```

## Data

```bash
.venv/bin/python scripts/get_data.py          # both datasets
.venv/bin/python scripts/get_data.py --only longmemeval
```

This downloads into `data/` (gitignored), with no copy in `~/.cache/huggingface`:

- PERMA: HF `ustclsc/PERMA` (Apache-2.0, about 886 MB), saved to `data/perma/`
- LongMemEval oracle file: HF `xiaowu0162/longmemeval-cleaned`, file `longmemeval_oracle.json` (MIT), saved to `data/longmemeval/`

Revisions, licences and sha256 are recorded in `data/MANIFEST.json`. To inspect the data:
`.venv/bin/python -I scripts/inspect_data.py` writes `results/data_inspection.md`.

## Tests

```bash
.venv/bin/pytest -q              # offline, no GPU, uses a scripted fake model
.venv/bin/pytest -q -m ollama    # opt-in smoke test against a running Ollama (qwen2.5:7b)
```

## Layout

| Path | What it holds |
| --- | --- |
| `src/prefrev/` | library code (model client, recorder, …) |
| `scripts/` | entry points; every number in `results/` comes from one of these |
| `tests/` | pytest suite |
| `results/` | generated outputs and committed model cassettes (`results/cassettes/`); never hand-edited |
| `docs/` | paper card and design notes |
