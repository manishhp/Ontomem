"""Stance probes (generation and scoring), replay from recorded decisions, key-part ablations, paired bootstrap.
All offline: no model calls."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from prefrev import ontology as o
from prefrev.bench import io
from prefrev.bench import stance_probes as stp
from prefrev.harness import metrics as mx
from prefrev.harness import replay, stance
from prefrev.harness.data import load_split, load_split_at
from prefrev.harness.store import FactStore
from prefrev.harness.systems import gold

ROOT = Path(__file__).resolve().parents[1]
GATE2 = ROOT / "results" / "gate2-dev50" / "qwen2.5_7b"


def rows(split, name):
    return [json.loads(l) for l in (io.OUT / split / name).open()]


def test_split_files_regenerate_byte_identical_with_stance_probes():
    files = io.render_split("dev")
    for name, b in files.items():
        assert (io.OUT / "dev" / name).read_bytes() == b, name


@pytest.mark.parametrize("split", ["train", "dev"])
def test_stance_probes_follow_the_rule(split):
    st = {t["sid"]: t for t in rows(split, "statements.jsonl")}
    sp = rows(split, "stance_probes.jsonl")
    assert {p["kind"] for p in sp} == {"narrower", "sibling"}
    for p in sp:
        src = st[p["sources"][0]]
        case = sorted((t for t in st.values() if t.get("case_id") == p["case_id"]), key=lambda t: t["date"])
        anchor, narrow = case[0]["gold"], case[-1]["gold"]
        assert case[-1]["revision_type"] == "narrower_exception"
        assert all(p["slot"][k] == anchor[k] for k in ("holder", "aspect", "intent", "context"))
        if p["kind"] == "narrower":
            assert p["slot"]["concept"] == narrow["concept"] and p["expected"]["polarity"] == narrow["polarity"]
            assert not p["expected"]["inferred"] and src["sid"] == case[-1]["sid"]
        else:
            c = p["slot"]["concept"]
            assert o.up(o.PRC[c]).get(o.PRC[anchor["concept"]]) == 1 and c != narrow["concept"]
            assert p["expected"] == {"polarity": anchor["polarity"], "inferred": True,
                                     "strength": float(anchor["strength"]) * 0.5}
            assert p["phrase"] in io.lx.load().phrases(c, split)
            assert not any(t["is_preference"] and t["gold"]["concept"] == c and t["uid"] == p["uid"] for t in st.values())


def test_oracle_answers_every_stance_probe_and_s3_cannot_infer():
    users = load_split("dev")
    stmts = {t["sid"]: t for u in users for t in u.turns}
    stores, decs = {}, {}
    for u in users:
        stores[u.uid], d = gold.oracle(u, None)
        decs.update({x["sid"]: x for x in d})
    sp = rows("dev", "stance_probes.jsonl")
    r = stance.summary(stance.score("Oracle", sp, stores, decs, stmts))
    assert r["narrower"]["accuracy"] == 1.0 and r["sibling"]["accuracy"] == 1.0
    assert r["sibling"]["strength_ok"] == 1.0 and r["narrower"]["inferred_ok"] == 1.0


def test_s3_exact_match_only():
    st = FactStore()
    st.add("u-t1", "2025-01-01T10:00", "x", ("s3", "self", "general", "standing", "any", "walking trails"))
    stmts = {"u-t1": {"sid": "u-t1"}}
    decs = {"u-t1": {"fields": {"polarity": "dislikes", "strength": 0.4}}}
    probe = {"uid": "u", "asked_at": "2025-02-01T10:00", "phrase": "Walking trails",
             "slot": {"holder": "self", "concept": "hiking", "aspect": "general", "intent": "standing", "context": "any"}}
    assert stance.answer("S3", probe, st, decs, stmts)["polarity"] == "dislikes"
    assert stance.answer("S3", {**probe, "phrase": "good hikes"}, st, decs, stmts) == {"polarity": None}


@pytest.mark.skipif(not GATE2.exists(), reason="Gate 2 run not present")
def test_identity_replay_reproduces_the_gate2_run():
    summ = json.loads((GATE2 / "summary.json").read_text())
    m = json.loads((GATE2 / "metrics.json").read_text())["systems"]
    users = load_split_at(summ["git"]["commit"], "dev", len(summ["users"]))
    for name in ("S4", "S3", "Oracle"):
        ev = mx.evaluate(replay.rebuild(users, replay.load_decisions(GATE2, name)), users, "dev")
        assert ev["merges"]["missed"] == m[name]["merges"]["missed"] and ev["merges"]["false"] == m[name]["merges"]["false"]
        assert ev["families"]["paper_mix"] == m[name]["families"]["paper_mix"]


def test_ablate_blanks_one_onto_part_only():
    k = ("onto", "self", "sushi", "price", "plan", "home")
    assert replay.ablate("intent")(k) == ("onto", "self", "sushi", "price", "*", "home")
    assert replay.ablate("holder")(k) == ("onto", "*", "sushi", "price", "plan", "home")
    assert replay.ablate("context")(("s3", 1)) == ("s3", 1)          # non-ontology keys untouched
    with pytest.raises(ValueError):
        replay.ablate("concept")


def test_ablating_intent_merges_an_intent_shift():
    users = load_split("dev", 50)
    decs = {}
    for u in users:
        for d in gold.oracle(u, None)[1]:
            if d["key"]:
                h, c, a, i, x = d["key"][1].split("|")
                d = {**d, "key": ["onto", h, c, a, i, x]}
            decs[d["sid"]] = d
    full = mx.evaluate(replay.rebuild(users, decs), users, "dev")
    no_int = mx.evaluate(replay.rebuild(users, decs, replay.ablate("intent")), users, "dev")
    assert full["merges"]["false"] == 0 and no_int["merges"]["false"] > 0


@pytest.mark.skipif(not (GATE2 / "gate2.json").exists(), reason="Gate 2 report not present")
def test_paired_bootstrap_matches_the_committed_gate2_report():
    m = json.loads((GATE2 / "metrics.json").read_text())["systems"]
    g = json.loads((GATE2 / "gate2.json").read_text())["gate"]
    r = mx.paired_bootstrap(m["S4"], m[g["best_s2"]])
    assert r["ci"] == g["vs_best_s2"]["ci"] and r["point"] == g["vs_best_s2"]["point"]


@pytest.mark.skipif(not (GATE2 / "gate2.json").exists(), reason="Gate 2 report not present")
def test_test_report_h1_matches_gate2_and_applies_the_rules():
    import importlib.util
    spec = importlib.util.spec_from_file_location("test_report", ROOT / "scripts" / "test_report.py")
    tr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tr)
    R = tr.load_run(GATE2)
    h = tr.h1(R, 1000)
    g = json.loads((GATE2 / "gate2.json").read_text())["gate"]
    assert h["S2-eager-storekeys"]["ci"] == g["vs_best_s2"]["ci"] and h["S1"]["ci"] == g["vs_s1"]["ci"]
    for r in h.values():
        assert r["tests"]["clean_above_0"] == (r["ci"]["clean"][0] > 0)
        assert r["tests"]["missed_noninferior"] == (r["ci"]["missed_rate"][1] < tr.MARGIN)
        assert r["holds"] == all(r["tests"].values())


def _load_test_report():
    import importlib.util
    spec = importlib.util.spec_from_file_location("test_report", ROOT / "scripts" / "test_report.py")
    tr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tr)
    return tr


def test_test_report_quotes_prereg_rule_and_words_verdicts():
    tr = _load_test_report()
    rule = tr.prereg_h1_rule()
    assert rule.startswith("For each comparator X, H1 holds only if all three")
    assert rule.endswith("Supporting one does not count as supporting the\nother.")
    ok = {"clean_above_0": True, "false_below_0": True, "missed_noninferior": True}
    assert tr.h1_verdict("S1", {"holds": True, "tests": ok}) == "H1 holds against S1."
    bad = {**ok, "false_below_0": False}
    assert tr.h1_verdict("S1", {"holds": False, "tests": bad}) == \
        "H1 is not supported against S1 (failed: false-merge test)."


def test_test_report_h3_tex_marks_pending(tmp_path):
    tr = _load_test_report()
    v = {"point": {"clean": 0.2}, "ci": {"clean": [0.1, 0.3]}, "a": {"clean": 0.7}}
    res = {"H3": {"template": {"S1": v, "S2-eager-storekeys": None}, "llama": None}}
    mac = tr.h3_tex(tmp_path, "", res)
    tex = (tmp_path / "h3.tex").read_text()
    assert "$+0.200$ [$+0.100$, $+0.300$] & not in run" in tex
    assert "llama3.2:3b & pending & pending" in tex
    assert mac == {"HThreeTemplateDiffSOne": "$+0.200$", "HThreeTemplateCISOne": "[$+0.100$, $+0.300$]",
                   "HThreeTemplateCleanSFour": "0.700"}


def _load_posthoc_s1():
    import importlib.util
    p = Path(__file__).resolve().parents[1] / "scripts" / "posthoc_s1_extraction.py"
    spec = importlib.util.spec_from_file_location("posthoc_s1_extraction", p)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_posthoc_s1_llama_template_render():
    ph = _load_posthoc_s1()
    tpl = "<|start_header_id|>system<|end_header_id|>\n\nCutting Knowledge Date: December 2023\n\n{{ .System }}"
    r = ph.render_llama32("SYS", "hi", tpl)
    assert r.endswith("SYS<|eot_id|><|start_header_id|>user<|end_header_id|>\n\nhi<|eot_id|>"
                      "<|start_header_id|>assistant<|end_header_id|>\n\n")
    assert ph.LLAMA3_PRE.findall("Hello, world! It's 2026.") == ["Hello", ",", " world", "!", " It", "'s", " ", "202", "6", "."]


def test_posthoc_s1_tokenizer_matches_known_llama3_ids():
    import pytest
    ph = _load_posthoc_s1()
    man = ph.OLLAMA / "manifests/registry.ollama.ai/library/llama3.2/3b"
    if not man.exists():
        pytest.skip("llama3.2:3b not installed")
    import hashlib
    gguf, _ = ph.ollama_blobs("llama3.2:3b", hashlib.sha256(man.read_bytes()).hexdigest())
    tok = ph.Llama3Tokenizer(gguf)
    for s, ids in ph.SELF_CHECK.items():
        assert tok.encode(s) == ids
    assert tok.encode("<|eot_id|>") == [tok.vocab["<|eot_id|>"]]


def test_test_report_pm_macros(tmp_path):
    tr = _load_test_report()
    (tmp_path / "decisions").mkdir()
    (tmp_path / "decisions" / "S2-eager-storekeys.jsonl").write_text(
        "\n".join(json.dumps({"status": s}) for s in ("key", "invalid", "null")) + "\n")
    (tmp_path / "summary.json").write_text(json.dumps({"personas": ["0", "1"], "questions": 9,
                                                       "calls": {"invalid_replies": 1}}))
    v = lambda p, lo, hi: {"point": {"accuracy": p}, "ci": {"accuracy": [lo, hi]}}
    pmr = {"paired": {"S0": {"track_full_preference_evolution": v(0.02, -0.1, 0.1),
                             "recalling_the_reasons_behind_previous_updates": v(-0.01, 0.01, 0.2),
                             "suggest_new_ideas": v(0.5, 0.4, 0.6)}},
           "accuracy": {"S4": {"track_full_preference_evolution": {"accuracy": 0.5},
                               "recalling_the_reasons_behind_previous_updates": {"accuracy": 0.7}}}}
    m = tr.pm_macros(pmr, tmp_path)
    assert (m["PMIntervals"], m["PMIntervalsWithZero"]) == ("2", "1")  # non-update types are ignored
    assert (m["PMDiffMin"], m["PMDiffMax"], m["PMSTwoInvalid"], m["PMTurns"]) == ("$-0.010$", "$+0.020$", "1", "3")


def test_test_report_closure_precision_counts():
    tr = _load_test_report()
    md = {"u1": {"expected": [1, 2, 3, 4], "missed": [1], "x_closed_earlier": [2], "false": [9]},
          "u2": {"expected": [5, 6], "missed": [], "x_closed_earlier": [], "false": [7, 8]}}
    c = tr._closure_counts(md, ["u1", "u2"])
    assert (c["correct"], c["false"]) == (4, 3) and abs(c["precision"] - 4 / 7) < 1e-12
    assert tr._closure_counts({"u": {"expected": [], "missed": [], "x_closed_earlier": [], "false": []}}, ["u"])["precision"] is None


def test_test_report_cost_per_turn():
    tr = _load_test_report()
    calls = [{"pass": "fields (shared: S3, S4, S4-lookup)", "asked": 4, "seconds_per_reply": 2.0},
             {"pass": "S1", "asked": 8, "seconds_per_reply": 1.0}, {"pass": "S1-rules", "asked": 8, "seconds_per_reply": 9.0},
             {"pass": "S4 embed (nomic)", "asked": 4, "seconds_per_reply": 0.5}, {"pass": "S4 choose", "asked": 2, "seconds_per_reply": 1.0}]
    R = {"metrics": {"calls": calls}, "stmts": {i: {} for i in range(4)},
         "systems": {k: {} for k in ("S1", "S1-rules", "S3", "S4")}}
    c = tr.cost(R)["systems"]
    assert c["S1"] == {"passes": ["S1"], "calls_per_turn": 2.0, "seconds_per_turn": 2.0}
    assert c["S4"]["calls_per_turn"] == 2.5 and c["S4"]["seconds_per_turn"] == (8 + 2 + 2) / 4
    assert c["S3"]["seconds_per_turn"] == 2.0 and "S2-eager-storekeys" not in c
