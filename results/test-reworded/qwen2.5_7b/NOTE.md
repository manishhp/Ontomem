# Note on this run's `dirty: true` flag

Written by hand on 2026-12-03 (not generated output), at Harsh's request. It changes no number in this folder.

`summary.json` records `git.commit = 0ad86df` and `git.dirty = true`.

- **How the flag is computed:** `prefrev.runinfo` runs `git status --porcelain --untracked-files=no` when the
  summary is written at the end of the run. It counts tracked files only.
- **Uncommitted tracked files at that point**, the only ones `git status` showed:

| file | what changed | executed by the run? |
| --- | --- | --- |
| `results/cassettes/qwen2.5_7b-845dbda0ea48.jsonl` | this run's own recorded calls, appended while it ran | written by the run, never imported |
| `results/cassettes/nomic-embed-text_latest-0a109f422b47.jsonl` | this run's own recorded embeddings | written by the run, never imported |
| `scripts/test_report.py` | output wording only ("pending" for H3, a run-complete line); see notebook.md 2026-12-03 | no: the run is `scripts/f5_pilot.py`, which imports only `prefrev.*` modules (none changed) |
| `Makefile` | new target `test-report-primary` | no: the run was started with `python scripts/f5_pilot.py ...`, not through make |
| `notebook.md` | deviation entry for the test_report.py wording | no: documentation |

- **Untracked at the time, so not counted in the flag:** `paper/` and the Markdown paper draft. Neither is code
  the run uses.
- **Code the run executed:** `scripts/f5_pilot.py`, `src/prefrev/**` and `docs/prompts/**`. All were unchanged
  from `0ad86df`; the `git diff` at the time touched none of them.
- **Run command:** `python scripts/f5_pilot.py --split test --users 50 --model qwen2.5:7b --data-root
  results/prefrev-reworded-agent --out results/test-reworded/qwen2.5_7b`. It was resumed once. The resumed part
  started at 12:47 UTC and served the fields and S1 passes from the cassette.

From now on, everything is committed before a run starts. A recording run still appends to its own cassette, so
`dirty` can become true again from that alone; any other dirty file would be a hygiene failure.
