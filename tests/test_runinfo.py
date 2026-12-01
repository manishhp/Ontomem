import json

import pytest

from prefrev.ask import RunStats
from prefrev.llm import FakeModel
from prefrev.runinfo import write_summary


def test_summary_has_required_fields(tmp_path):
    stats = RunStats(asked=3, answered=3)
    p = write_summary(tmp_path / "run", model=FakeModel([]).describe(), seed=7, stats=stats, extra={"split": "dev"})
    s = json.loads(p.read_text())
    assert p.name == "summary.json"
    for k in ("model", "git", "seed", "started_at", "finished_at", "complete", "calls", "split"):
        assert k in s
    for k in ("tag", "digest", "quantisation", "options"):
        assert k in s["model"]
    assert s["seed"] == 7 and s["complete"] is True
    assert set(s["git"]) == {"commit", "dirty"}
    assert s["git"]["commit"] is None or len(s["git"]["commit"]) == 40


def test_failures_make_run_incomplete(tmp_path):
    stats = RunStats(asked=2, answered=1, failures=[{"item": "x", "reasons": ["invalid: y"], "raw": "z"}])
    s = json.loads(write_summary(tmp_path, model={}, seed=7, stats=stats).read_text())
    assert s["complete"] is False and s["calls"]["failed"] == 1


def test_extra_cannot_override_required(tmp_path):
    with pytest.raises(ValueError):
        write_summary(tmp_path, model={}, seed=7, stats=RunStats(), extra={"complete": True})
