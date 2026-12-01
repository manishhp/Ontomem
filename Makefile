PY := .venv/bin/python

.PHONY: test gate1 gate1-replay gate1-fake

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
