PY := .venv/bin/python

.PHONY: test gate1 gate1-replay gate1-fake gate1-run2 gate1-run2-replay prefrev prefrev-validate f5-pilot f5-pilot-replay f5-pilot-fake f5-pilot-goldfields f6-s1-rescore f6-pilot f6-pilot-replay f6-merges-rescore gate2 gate2-replay gate2-report reword reword-fake reword-rescore reword-agent-input reword-apply reworded-pilot reworded-pilot-replay prereg-failure-modes personamem-smoke personamem-smoke-replay test-report-dev test-report-primary

test:
	.venv/bin/pytest -q

# Real run (qwen2:7b via Ollama). Record mode: resumes from results/cassettes after an interruption.
gate1:
	$(PY) scripts/gate1.py --model qwen2:7b

# Offline: rebuild results/gate1 from the committed cassette; fails on any unrecorded request.
gate1-replay:
	$(PY) scripts/gate1.py --model qwen2:7b --replay

# Dry run with the scripted fake model; writes to a temporary folder, never results/.
gate1-fake:
	$(PY) scripts/gate1.py --fake

# Gate 1 run 2: the one permitted revision (prompts *_v2). Final for Gate 1.
gate1-run2:
	$(PY) scripts/gate1.py --model qwen2:7b --revision 2

gate1-run2-replay:
	$(PY) scripts/gate1.py --model qwen2:7b --revision 2 --replay

# PrefRev benchmark (no model calls). Test split: refused unless HEAD has a prereg-* tag.
prefrev:
	$(PY) scripts/gen_prefrev.py --split train dev

prefrev-validate:
	$(PY) scripts/validate_prefrev.py

# F5 pilot: systems S0–S4 on the shared harness, first 10 dev users, qwen2.5:7b (+ nomic-embed-text for S4).
# Record mode: resumes from results/cassettes after an interruption.
f5-pilot:
	$(PY) scripts/f5_pilot.py --split dev --users 10 --model qwen2.5:7b

f5-pilot-replay:
	$(PY) scripts/f5_pilot.py --split dev --users 10 --model qwen2.5:7b --replay

f5-pilot-fake:
	$(PY) scripts/f5_pilot.py --fake

# Diagnostic only (never headline): S3/S4/S4-lookup read gold fields instead of the extraction call.
f5-pilot-goldfields:
	$(PY) scripts/f5_pilot.py --split dev --users 10 --model qwen2.5:7b --gold-fields

# F6 item 1: S1/S1-rules re-scored with the no-op UPDATE rule from the recorded F5 decisions (no model calls).
f6-s1-rescore:
	$(PY) scripts/f6_s1_rescore.py

# F6 rerun: the 10-user pilot on the regenerated dev, with the S1 no-op rule and field prompt revision 1.
# Record mode, resumable. Writes results/f6-pilot-dev10/qwen2.5_7b (the F5 run stays as it was).
f6-pilot:
	$(PY) scripts/f5_pilot.py --split dev --users 10 --model qwen2.5:7b --out results/f6-pilot-dev10/qwen2.5_7b

f6-pilot-replay:
	$(PY) scripts/f5_pilot.py --split dev --users 10 --model qwen2.5:7b --out results/f6-pilot-dev10/qwen2.5_7b --replay

# F6 follow-up item 1: F5 missed merges before vs after D-merges, from the recorded decisions (no model calls).
f6-merges-rescore:
	$(PY) scripts/f6_merges_rescore.py

# Gate 2: all systems on the full dev split (50 users), qwen2.5:7b. Record mode, resumable (users 0-9 replay
# from the F6 cassette). Pass mark fixed in notebook.md (2026-12-02) and scripts/gate2_report.py.
gate2:
	$(PY) scripts/f5_pilot.py --split dev --users 50 --model qwen2.5:7b --out results/gate2-dev50/qwen2.5_7b

gate2-replay:
	$(PY) scripts/f5_pilot.py --split dev --users 50 --model qwen2.5:7b --out results/gate2-dev50/qwen2.5_7b --replay

gate2-report:
	$(PY) scripts/gate2_report.py --run results/gate2-dev50/qwen2.5_7b

# Rewording pass (card §4): qwen2:7b rewrites train and dev preference statements; only checked rewrites are kept.
# Needs the GPU: do not run while another Ollama job (e.g. make gate2) is running.
reword:
	$(PY) scripts/reword_prefrev.py --split train dev

reword-fake:
	$(PY) scripts/reword_prefrev.py --fake --split dev

# D-reword: the qwen2:7b replies re-scored under the current checks (cassette replay, no GPU).
reword-rescore:
	$(PY) scripts/reword_prefrev.py --replay --split train dev --out results/prefrev-reworded-rescored

# Agent rewriter (docs/prompts/reword_agent.md): input file, then apply the rewrites with the code checks.
reword-agent-input:
	$(PY) scripts/reword_agent_input.py --split dev

reword-apply:
	$(PY) scripts/reword_apply.py --split dev

# Reworded-dev 10-user pilot (agent rewrites, results/prefrev-reworded-agent). Needs the GPU.
reworded-pilot:
	$(PY) scripts/f5_pilot.py --split dev --users 10 --model qwen2.5:7b --data-root results/prefrev-reworded-agent --out results/f7-pilot-reworded-dev10/qwen2.5_7b

reworded-pilot-replay:
	$(PY) scripts/f5_pilot.py --split dev --users 10 --model qwen2.5:7b --data-root results/prefrev-reworded-agent --out results/f7-pilot-reworded-dev10/qwen2.5_7b --replay

prereg-failure-modes:
	$(PY) scripts/prereg_failure_modes.py

# PersonaMem (exploratory): one-persona smoke on control question types only. Needs the GPU.
personamem-smoke:
	$(PY) scripts/personamem_run.py --smoke

personamem-smoke-replay:
	$(PY) scripts/personamem_run.py --smoke --replay

# Pre-registered analysis report, checked on dev (Gate 2 run as the primary); offline, no GPU.
test-report-dev:
	$(PY) scripts/test_report.py --run results/gate2-dev50/qwen2.5_7b --n-boot 10000 --out results/test-report-dev-check

test-report-primary:  # H1/H2 on the primary run alone; H3 parts print as pending
	$(PY) scripts/test_report.py --run results/test-reworded/qwen2.5_7b --n-boot 10000
