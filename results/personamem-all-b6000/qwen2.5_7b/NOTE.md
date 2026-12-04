# Note on this run's resume, the reboot, and what `summary.json` covers

Written by hand on 2026-12-04 (not generated output), at Harsh's request. It changes no number in this folder.

- **Command:** `python scripts/personamem_run.py --personas all` (qwen2.5:7b, 20 personas, k = 6, B = 6,000), at
  commit `6b02d20` with a clean tree.
- **First invocation:** its first recorded model call is at 04:40:40 UTC. Recorded calls stop from 04:57 to 05:51
  and again from 07:19 UTC. The machine rebooted at 12:18 UTC (`who -b`), which ended that invocation.
- **Resume:** the same command was started again at 12:20 UTC and finished at 15:03 UTC. The 1,528 qwen2.5:7b
  calls recorded before the reboot were served from the cassette; every call is written to the cassette when it
  returns, so nothing was lost or asked twice with a different answer.
- **What `summary.json` covers:** only the resumed invocation. Its `started_at` (12:20:21) and `finished_at`
  (15:02:58) and any timings are for that part alone; the work from 04:40 to 07:19 is not in them. Call counts,
  failures and invalid replies cover the whole run (cached calls are counted too).
- **Flags:** `complete: true`, 0 failures. `dirty: true` comes only from this run's own calls appended to the
  tracked cassettes `results/cassettes/qwen2.5_7b-845dbda0ea48.jsonl` and
  `results/cassettes/nomic-embed-text_latest-0a109f422b47.jsonl`; no other file was uncommitted.
- **Invalid replies:** 220, all in the S2-eager-storekeys key pass, counted in `summary.json` and `report.md`; those
  turns are stored without a key, as the harness does for any invalid reply.
