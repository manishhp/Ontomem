"""Validate the generated PrefRev splits and write results/prefrev/validation.{md,json}.

Checks (any failure -> exit 1, still writes the report):
  1. gold replay: the gold keys, replayed through Store in date order, give the generator's gold
     state (active set, validTo, supersededBy, probe histories), and SHACL passes per user;
  2. hygiene: no phrase / wording / template text is shared across splits; every generated
     statement and probe uses its own split's pools and templates;
  3. determinism: regenerating in memory is byte-identical to the files and to MANIFEST.json;
  4. label share in dev (and test, when present) is at most 0.30.
Reports: distribution tables, label share, phrase-pool sizes, model-call estimates on dev,
3 dev examples per revision type.

  python scripts/validate_prefrev.py
"""
from __future__ import annotations

import json
import statistics
import sys
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from prefrev import ontology as o
from prefrev.bench import generate as gen
from prefrev.bench import io as bio
from prefrev.bench import lexicon as lx
from prefrev.store import Key, Pref, Store

OUT = bio.OUT
SPLITS = [s for s in ("train", "dev", "test") if (OUT / s / "statements.jsonl").exists()]


def read_jsonl(p: Path) -> list[dict]:
    return [json.loads(line) for line in p.read_text().splitlines()]


def table(rows: list[list], head: list[str]) -> str:
    out = ["| " + " | ".join(head) + " |", "|" + "|".join([" --- "] * len(head)) + "|"]
    out += ["| " + " | ".join(str(x) for x in r) + " |" for r in rows]
    return "\n".join(out)


def dist_table(counters: dict[str, Counter], order: list[str] | None = None) -> str:
    keys = order or sorted({k for c in counters.values() for k in c})
    rows = []
    for k in keys:
        row = [k]
        for s in SPLITS:
            c = counters[s]
            n = sum(c.values())
            row.append(f"{c[k]} ({c[k] / n:.1%})" if n else "0")
        rows.append(row)
    rows.append(["total"] + [sum(counters[s].values()) for s in SPLITS])
    return table(rows, [""] + SPLITS)


# ------------------------------------------------------------------------------ 1. gold replay
def replay(turns: list[dict], probes: list[dict]) -> list[str]:
    errs = []
    by_user = defaultdict(list)
    for t in turns:
        by_user[t["uid"]].append(t)
    probes_by_user = defaultdict(list)
    for p in probes:
        probes_by_user[p["uid"]].append(p)
    for uid, ts in sorted(by_user.items()):
        prefs = sorted((t for t in ts if t["is_preference"]), key=lambda t: (t["date"], t["sid"]))
        s = Store(validate=False)
        for t in prefs:
            g = t["gold"]
            key = Key(o.HLD[g["holder"]], o.PRC[g["concept"]], o.ASP[g["aspect"]], o.INT[g["intent"]], o.CTX[g["context"]])
            s.add(Pref(key, o.POL[g["polarity"]], g["strength"], datetime.fromisoformat(t["date"])), t["text"], t["sid"])
        try:
            s.check()
        except Exception as exc:  # noqa: BLE001
            errs.append(f"{uid}: SHACL: {str(exc)[:300]}")
        recs = s.records()
        sid_of = {r.iri: lx.local(r.source) for r in recs}
        got = {}
        for r in recs:
            got[sid_of[r.iri]] = (r.valid_to.isoformat(timespec="minutes") if r.valid_to else None,
                                  sid_of.get(r.superseded_by) if r.superseded_by else None,
                                  lx.local(r.polarity), str(r.strength))
        want = {}
        for k, st in gen.gold_state(ts).items():
            for v in st["superseded"]:
                want[v["sid"]] = (v["valid_to"], v["superseded_by"], v["polarity"], str(v["strength"]))
            c = st["current"]
            want[c["sid"]] = (None, None, c["polarity"], str(c["strength"]))
        if got != want:
            diff = sorted(k for k in set(got) | set(want) if got.get(k) != want.get(k))
            errs.append(f"{uid}: replay differs on {diff[:5]}")
        active = {lx.local(r.source) for r in s.active()}
        if active != {st["current"]["sid"] for st in gen.gold_state(ts).values()}:
            errs.append(f"{uid}: active set differs")
        for p in probes_by_user[uid]:
            sl = p["slot"]
            key = Key(o.HLD[sl["holder"]], o.PRC[sl["concept"]], o.ASP[sl["aspect"]], o.INT[sl["intent"]], o.CTX[sl["context"]])
            hist = [lx.local(r.source) for r in s.history(key)]
            if hist != [v["sid"] for v in p["superseded"]] + [p["current"]["sid"]]:
                errs.append(f"{p['pid']}: probe history {hist} differs")
    return errs


# ------------------------------------------------------------------------------ 2. hygiene
def wordings(lex: lx.Lexicon, split: str) -> dict[str, set[str]]:
    raw = lex.raw
    w = {"concept phrase": {p for c in raw["concept"] for p in raw["concept"][c][split]}}
    for tab in ("holder", "context", "aspect", "strength"):
        w[tab] = {p.strip() for n in raw[tab] for p in raw[tab][n][split]}
    w["smalltalk"] = set(raw["smalltalk"][split])
    w["template"] = {x for t in lex.templates if t.split == split for x in (t.self, t.other)}
    w["distractor phrase"] = {x for d in lex.distractors(split) for x in (d[1], d[3])}
    return {k: {x.lower() for x in v} for k, v in w.items()}


def contained(a: list[str], b: list[str]) -> bool:
    return len(b) <= len(a) and any(a[i:i + len(b)] == b for i in range(len(a) - len(b) + 1))


def hygiene(lex, data) -> tuple[list[str], dict]:
    errs, info = [], {}
    ws = {s: wordings(lex, s) for s in ("train", "dev", "test")}
    for kind in ws["train"]:
        for i, a in enumerate(("train", "dev", "test")):
            for b in ("train", "dev", "test")[i + 1:]:
                shared = ws[a][kind] & ws[b][kind]
                if shared:
                    errs.append(f"{kind} shared by {a} and {b}: {sorted(shared)[:5]}")
    # all wordings, across kinds too
    flat = {s: set().union(*ws[s].values()) for s in ws}
    for i, a in enumerate(("train", "dev", "test")):
        for b in ("train", "dev", "test")[i + 1:]:
            if flat[a] & flat[b]:
                errs.append(f"wording shared by {a} and {b}: {sorted(flat[a] & flat[b])[:5]}")
    tpl_split = {t.id: t.split for t in lex.templates}
    for s, (turns, probes) in data.items():
        for t in turns:
            if t["is_preference"]:
                pairs = {(c, p) for d in lex.distractors(s) for c, p in ((d[0], d[1]), (d[2], d[3]))}
                if t["pair_phrase"] and (t["gold"]["concept"], t["phrase"]) not in pairs:
                    errs.append(f"{t['sid']}: pair phrase {t['phrase']!r} not a {s} pair")
                elif not t["pair_phrase"] and t["phrase"] not in lex.phrases(t["gold"]["concept"], s):
                    errs.append(f"{t['sid']}: phrase {t['phrase']!r} not in {s} pool")
                if tpl_split[t["template_id"]] != s:
                    errs.append(f"{t['sid']}: template {t['template_id']} not {s}")
            elif t["text"] not in lex.smalltalk(s):
                errs.append(f"{t['sid']}: small talk not from {s}")
        for p in probes:
            pair_ok = p["phrase"] in {x for d in lex.distractors(s) for x in (d[1], d[3])}
            if (p["phrase"] not in lex.phrases(p["slot"]["concept"], s) and not pair_ok) or tpl_split[p["template_id"]] != s:
                errs.append(f"{p['pid']}: probe wording not from {s}")
    # report only: dev/test phrases containing a whole train phrase as a token run
    train_toks = [(p, lx.tokens(p)) for p in ws["train"]["concept phrase"]]
    for s in ("dev", "test"):
        hits = []
        for p in sorted(ws[s]["concept phrase"]):
            tp = lx.tokens(p)
            inner = sorted(q for q, tq in train_toks if contained(tp, tq))
            if inner:
                hits.append((p, inner))
        info[s] = {"n": len(hits), "of": len(ws[s]["concept phrase"]), "examples": hits[:8]}
    return errs, info


# ------------------------------------------------------------------------------ 3. determinism
def determinism() -> list[str]:
    errs = []
    man = json.loads((OUT / "MANIFEST.json").read_text())
    if man.get("inputs") != bio.inputs_hashes():
        errs.append("MANIFEST inputs hashes differ from the current generator files")
    for s in SPLITS:
        if s == "test":
            continue  # regenerating test needs the prereg tag; its file hashes are still checked below
        files = bio.render_split(s)
        for name, b in files.items():
            disk = (OUT / s / name).read_bytes()
            if disk != b:
                errs.append(f"{s}/{name}: regeneration not byte-identical")
            if man["splits"][s]["files"][name]["sha256"] != bio.sha(b):
                errs.append(f"{s}/{name}: MANIFEST sha256 differs")
    if "test" in SPLITS:
        for name, f in man["splits"]["test"]["files"].items():
            if bio.sha((OUT / "test" / name).read_bytes()) != f["sha256"]:
                errs.append(f"test/{name}: MANIFEST sha256 differs")
    return errs


# ------------------------------------------------------------------------------ reports
def label_gap(lex, data) -> dict[str, tuple[float, float]]:
    """Dev vs test exact-label share. The test split cannot be generated before pre-registration, so test
    is compared (a) by pool share and (b) as the share expected for dev's own concept mix if each
    statement drew uniformly from the test pool, next to dev's actual statement share."""
    lab = lx.all_labels()
    pool = {s: [p for c in lex.stateable() for p in lex.phrases(c, s)] for s in ("dev", "test")}
    out = {"pool phrases": tuple(sum(p in lab for p in pool[s]) / len(pool[s]) for s in ("dev", "test"))}
    if "dev" in data:
        prefs = [t for t in data["dev"][0] if t["is_preference"] and not t["pair_phrase"]]
        frac = lambda c, s: sum(p in lab for p in lex.phrases(c, s)) / len(lex.phrases(c, s))  # noqa: E731
        out["statements (dev actual, test expected)"] = (
            sum(t["phrase"] in lab for t in prefs) / len(prefs),
            sum(frac(t["gold"]["concept"], "test") for t in prefs) / len(prefs))
        out["statements (both expected for dev's concept mix)"] = (
            sum(frac(t["gold"]["concept"], "dev") for t in prefs) / len(prefs),
            sum(frac(t["gold"]["concept"], "test") for t in prefs) / len(prefs))
    return out


def phrase_change(turns) -> dict[str, list[int]]:
    """case type -> [revisions whose concept phrase differs from the statement before, revisions],
    over revisions on the same concept as the statement before (same key, or keep-both same concept)."""
    out = defaultdict(lambda: [0, 0])
    for sts in case_lists(turns).values():
        for prev, cur in zip(sts, sts[1:]):
            if prev["gold"]["concept"] != cur["gold"]["concept"]:
                continue
            typ = cur["revision_type"]
            if typ == "distractor":
                typ = f"distractor ({cur['distractor_kind']})"
            out[typ][0] += prev["phrase"] != cur["phrase"]
            out[typ][1] += 1
    return out


def case_lists(turns) -> dict[str, list[dict]]:
    cases = defaultdict(list)
    for t in turns:
        if t["is_preference"]:
            cases[t["case_id"]].append(t)
    return cases


def contains_label(phrase: str) -> bool:
    tp = lx.tokens(phrase)
    return any(contained(tp, lx.tokens(lab)) for lab in lx.all_labels())


def label_containment(lex, data) -> list[list]:
    rows = []
    for s in ("train", "dev", "test"):
        ps = sorted({p for c in lex.stateable() for p in lex.phrases(c, s)}
                    | {x for d in lex.distractors(s) for x in (d[1], d[3])})
        exact = sum(p in lx.all_labels() for p in ps)
        cont = sum(contains_label(p) for p in ps)
        row = [f"{s} pool + pair phrases", len(ps), f"{exact / len(ps):.3f}", f"{cont / len(ps):.3f}"]
        rows.append(row)
        if s in data:
            prefs = [t for t in data[s][0] if t["is_preference"]]
            exact = sum(t["phrase"] in lx.all_labels() for t in prefs)
            cont = sum(contains_label(t["phrase"]) for t in prefs)
            rows.append([f"{s} statements", len(prefs), f"{exact / len(prefs):.3f}", f"{cont / len(prefs):.3f}"])
    return rows


def case_types(turns) -> Counter:
    cases = defaultdict(list)
    for t in turns:
        if t["is_preference"]:
            cases[t["case_id"]].append(t)
    c = Counter()
    for sts in cases.values():
        c[sts[1]["revision_type"] if len(sts) > 1 else "single"] += 1
    return c


def pool_sizes(lex) -> list[list]:
    rows = []
    lab = lx.labels()
    for s in ("train", "dev", "test"):
        sizes = [len(lex.phrases(c, s)) for c in lex.stateable()]
        nlab = sum(p in (lab[c][0], *lab[c][1]) for c in lex.stateable() for p in lex.phrases(c, s))
        rows.append([s, len(lex.stateable()), sum(sizes), nlab, min(sizes), statistics.median(sizes), max(sizes),
                     len(lex.distractors(s)), sum(len(t.self) > 0 for t in lex.templates if t.split == s and t.kind == "statement"),
                     sum(1 for t in lex.templates if t.split == s and t.kind == "probe")])
    return rows


def call_estimates(turns, probes) -> tuple[list[list], dict]:
    T = len(turns)
    P = len(turns) - sum(t["is_preference"] for t in turns)
    S = T - P
    n = len(probes)
    sys_rows = [
        ("S0 keyless", 0, "no key assignment"),
        ("S1 Mem0-style", 2 * T, "1 extraction + 1 update decision per turn (upper bound: 1 fact per turn)"),
        ("S1-rules", 2 * T, "as S1"),
        ("S2 stateless (strict, eager)", 2 * T, "1 key call per turn x 2 wordings"),
        ("S2 store-keys (strict, eager)", 2 * T, "1 key call per turn x 2 wordings"),
        ("S3 flat fields", T, "1 call per turn"),
        ("S4 ontology keys", T, "1 chooser call per turn"),
        ("S4-lookup", 0, "exact label lookup"),
        ("Oracle / Sim", 0, "gold keys"),
    ]
    rows, total_ingest = [], 0
    for name, calls, how in sys_rows:
        total_ingest += calls
        rows.append([name, calls, calls * 2, how])
    answer = n * 11  # 11 system variants listed above (S2 counted as 4), one answer per probe
    info = {"turns": T, "preference_statements": S, "smalltalk": P, "probes": n,
            "ingest_calls_per_model": total_ingest, "ingest_calls_both_models": 2 * total_ingest,
            "answer_calls_per_model_if_run": answer, "answer_calls_both_models_if_run": 2 * answer,
            "seconds_at_0.9s_per_call_ingest_both_models": round(2 * total_ingest * 0.9)}
    return rows, info


def examples(turns, k=3) -> str:
    cases = defaultdict(list)
    for t in turns:
        if t["is_preference"]:
            cases[t["case_id"]].append(t)
    by_type = defaultdict(list)
    for cid in sorted(cases):
        sts = cases[cid]
        typ = sts[1]["revision_type"] if len(sts) > 1 else "single"
        if typ == "distractor":
            typ = f"distractor ({sts[1]['distractor_kind']})"
        by_type[typ].append(sts)
    order = [*gen.MERGE, "narrower_exception", "intent_shift", "context_dependent", "distractor (concept)",
             "distractor (holder)", "single"]
    out = []
    for typ in order:
        out.append(f"\n**{typ}**\n")
        for sts in by_type[typ][:k]:
            out.append(f"- case `{sts[0]['case_id']}`")
            for t in sts:
                g = t["gold"]
                out.append(f"  - {t['date'][:10]} [{t['revision_type']}] \"{t['text']}\"  \n"
                           f"    key `{t['gold_key']}`, {g['polarity']} {g['strength']}"
                           f"{', label' if t['uses_label'] else ''}"
                           f"{', rules: ' + ', '.join(t['rules']) if t['rules'] else ''}")
    return "\n".join(out)


def main() -> int:
    lex = lx.load()
    data = {s: (read_jsonl(OUT / s / "statements.jsonl"), read_jsonl(OUT / s / "probes.jsonl")) for s in SPLITS}
    checks = {}
    errs_replay = []
    for s, (turns, probes) in data.items():
        errs_replay += replay(turns, probes)
    checks["gold replay through Store + SHACL"] = errs_replay
    errs_h, contain = hygiene(lex, data)
    checks["no wording shared across splits"] = errs_h
    checks["byte-identical regeneration + MANIFEST"] = determinism()
    label = {}
    for s, (turns, probes) in data.items():
        prefs = [t for t in turns if t["is_preference"]]
        label[s] = {"statements": sum(t["uses_label"] for t in prefs) / len(prefs),
                    "statements_n": sum(t["uses_label"] for t in prefs), "statements_of": len(prefs),
                    "probes": sum(p["uses_label"] for p in probes) / len(probes)}
    checks["label share <= 0.30 in dev/test"] = [f"{s}: {label[s]['statements']:.3f}" for s in label
                                                  if s != "train" and label[s]["statements"] > 0.30]
    bad_aspect = []
    for s, (turns, probes) in data.items():
        for t in turns:
            if t["is_preference"]:
                g = t["gold"]
                if g["aspect"] not in lex.plausible(t["domain"], g["concept"])[1] or (
                        g["aspect"] != "general" and (g["intent"] != "standing" or g["context"] != "any")):
                    bad_aspect.append(t["sid"])
    checks["aspect plausible for the concept, standing only, at most one modifier"] = bad_aspect
    gap = label_gap(lex, data)
    checks["dev and test exact-label shares within 0.05"] = [
        f"{k}: dev {v[0]:.3f} vs test {v[1]:.3f}" for k, v in gap.items() if abs(v[0] - v[1]) > 0.05 or max(v) > 0.30]

    C = lambda f: {s: Counter(f(turns, probes)) for s, (turns, probes) in data.items()}  # noqa: E731
    prefs_of = lambda ts: [t for t in ts if t["is_preference"]]  # noqa: E731
    d = {
        "statement revision_type": C(lambda ts, ps: [t["revision_type"] for t in prefs_of(ts)]),
        "case type": {s: case_types(ts) for s, (ts, ps) in data.items()},
        "distractor kind (cases)": C(lambda ts, ps: [t["distractor_kind"] for t in prefs_of(ts) if t["distractor_kind"]]),
        "domain (statements)": C(lambda ts, ps: [t["domain"] for t in prefs_of(ts)]),
        "holder": C(lambda ts, ps: [t["gold"]["holder"] for t in prefs_of(ts)]),
        "intent": C(lambda ts, ps: [t["gold"]["intent"] for t in prefs_of(ts)]),
        "context": C(lambda ts, ps: [t["gold"]["context"] for t in prefs_of(ts)]),
        "aspect": C(lambda ts, ps: [t["gold"]["aspect"] for t in prefs_of(ts)]),
        "polarity": C(lambda ts, ps: [t["gold"]["polarity"] for t in prefs_of(ts)]),
        "strength": C(lambda ts, ps: [str(t["gold"]["strength"]) for t in prefs_of(ts)]),
        "probe family": C(lambda ts, ps: [p["family"] for p in ps]),
        "probe case type": C(lambda ts, ps: [p["case_type"] for p in ps]),
        "probe intent": C(lambda ts, ps: [p["slot"]["intent"] for p in ps]),
        "probes with >=1 competitor slot": C(lambda ts, ps: ["yes" if p["competitors"] else "no" for p in ps]),
        "probe superseded values": C(lambda ts, ps: [str(len(p["superseded"])) for p in ps]),
    }
    per_user = {}
    for s, (ts, ps) in data.items():
        n = Counter(t["uid"] for t in ts if t["is_preference"])
        nd = defaultdict(set)
        for t in prefs_of(ts):
            nd[t["uid"]].add(t["domain"])
        small = Counter(t["uid"] for t in ts if not t["is_preference"])
        np_ = Counter(p["uid"] for p in ps)
        per_user[s] = [len(n), min(n.values()), statistics.median(n.values()), max(n.values()),
                       min(len(v) for v in nd.values()), max(len(v) for v in nd.values()),
                       min(small.values()), max(small.values()), min(np_.values()), statistics.median(np_.values()),
                       max(np_.values())]
    advice = {s: sum(d["domain (statements)"][s][x] for x in gen.ADVICE) / sum(d["domain (statements)"][s].values())
              for s in SPLITS}
    span = {}
    for s, (ts, _) in data.items():
        by = defaultdict(list)
        for t in ts:
            by[t["uid"]].append(t["date"])
        span[s] = statistics.median((datetime.fromisoformat(max(v)) - datetime.fromisoformat(min(v))).days for v in by.values())
    venue = {s: [t for t in prefs_of(ts) if t["gold"]["intent"] == "standing"
                 and t["gold"]["concept"] in lex.raw["aspect_concepts"]["place"]] for s, (ts, _) in data.items()}
    call_rows, call_info = call_estimates(*data["dev"])

    ok = all(not v for v in checks.values())
    md = ["# PrefRev validation", "",
          "Written by `scripts/validate_prefrev.py`; do not edit. Splits present: " + ", ".join(SPLITS) + ".", "",
          "## Checks", ""]
    md.append(table([[k, "PASS" if not v else f"FAIL ({len(v)}): " + "; ".join(v[:3])] for k, v in checks.items()],
                    ["check", "result"]))
    md += ["", "## Per user", "",
           table([[s, *per_user[s], span[s]] for s in SPLITS],
                 ["split", "users", "stmts min", "median", "max", "domains min", "max", "small talk min", "max",
                  "probes min", "median", "max", "median span (days)"]),
           "", f"Advice-domain share of statements (legal, medical, therapy): "
               + ", ".join(f"{s} {advice[s]:.1%}" for s in SPLITS) + "."]
    fam_of = {**{m: "same-key" for m in gen.MERGE}, **{k: "keep-both" for k in gen.KEEP_BOTH}, "single": "single"}
    md += ["", "## Case mix by family", "",
           dist_table({s: Counter(fam_of[k] for k, v in d["case type"][s].items() for _ in range(v)) for s in SPLITS},
                      ["same-key", "keep-both", "single"])]
    md += ["", "## Concept phrase changed within a case", "",
           "Revisions on the same concept as the statement before them; share whose concept phrase differs. "
           "Rephrasing: always. Reversal, strength change and the same-concept keep-both types (intent shift, "
           "context, holder distractor; the latter by our choice, so a phrase change does not signal a same-key "
           "revision): every other such revision of a user, from a seeded start, so half by design.", ""]
    pc = {s: phrase_change(data[s][0]) for s in SPLITS}
    order = [*gen.MERGE, "intent_shift", "context_dependent", "distractor (holder)"]
    md.append(table([[k] + [f"{pc[s][k][0]}/{pc[s][k][1]} = {pc[s][k][0] / pc[s][k][1]:.2f}" if pc[s][k][1] else "-"
                            for s in SPLITS] for k in order]
                    + [["same-key total"] + [f"{sum(pc[s][k][0] for k in gen.MERGE)}/{sum(pc[s][k][1] for k in gen.MERGE)}"
                                             f" = {sum(pc[s][k][0] for k in gen.MERGE) / sum(pc[s][k][1] for k in gen.MERGE):.2f}"
                                             for s in SPLITS]], ["revision type", *SPLITS]))
    rules = {s: Counter(r for t in data[s][0] if t["is_preference"] for r in t["rules"]) for s in SPLITS}
    nst = {s: sum(t["is_preference"] for t in data[s][0]) for s in SPLITS}
    md += ["", "## Plausibility rules", "",
           "Statements whose case draw was changed by each rule (lexicon [plausible]): aspect-plausible (aspect not "
           "plausible in the domain, or place for a concept without venues; redrawn), context-domain (context not plausible in the domain, redrawn), "
           "one-modifier (aspect and context both drawn: context set to any). A statement can count under more "
           "than one rule.", "",
           table([[k] + [f"{rules[s][k]} / {nst[s]}" for s in SPLITS] for k in ("aspect-plausible", "context-domain", "one-modifier")]
                 + [["any rule"] + [f"{sum(1 for t in data[s][0] if t['is_preference'] and t['rules'])} / {nst[s]}" for s in SPLITS]],
                 ["rule", *SPLITS])]
    md += ["", "## Label share (exact prefLabel or altLabel as the concept phrase)", "",
           table([[s, f"{label[s]['statements_n']} / {label[s]['statements_of']} = {label[s]['statements']:.3f}",
                   f"{label[s]['probes']:.3f}", "none" if s == "train" else "0.30"] for s in SPLITS],
                 ["split", "statements", "probe questions", "cap"])]
    md += ["", "Dev vs test exact-label share (pool-drawn statements; pair phrases excluded). The test split is "
               "not generated before pre-registration, so its statement share is the expectation for dev's concept "
               "mix under uniform phrase draws.", "",
           table([[k, f"{v[0]:.3f}", f"{v[1]:.3f}", f"{abs(v[0] - v[1]):.3f}"] for k, v in gap.items()],
                 ["measure", "dev", "test", "gap"])]
    md += ["", "Exact label vs whole-word containment (any ontology prefLabel or altLabel, of any concept, "
               "appearing as a whole-word run inside the phrase; exact matches count as contained). Report only.", "",
           table(label_containment(lex, data), ["phrases", "n", "exact label", "contains a label"])]
    md += ["", "## Phrase pools", "",
           table(pool_sizes(lex), ["split", "concepts", "phrases", "of which labels", "min / concept", "median",
                                   "max", "distractor pairs", "statement templates", "probe templates"]),
           "", f"Container concepts with no phrases (not stated by users): {', '.join(sorted(lex.containers))}.", "",
           "AltLabels removed from the ontology in the lexicon review (member-naming or ambiguous) are listed "
           "in notebook.md (2026-12-02).", "",
           "Report only: dev/test phrases that contain a whole train phrase as a token run "
           + "; ".join(f"{s}: {contain[s]['n']} of {contain[s]['of']}" for s in contain) + ". Examples: "
           + "; ".join(f"{p!r} ⊃ {q}" for s in contain for p, q in contain[s]["examples"][:4]) + "."]
    md += ["", "## Distributions"]
    orders = {"statement revision_type": ["anchor", "single", *gen.MERGE, *gen.KEEP_BOTH],
              "case type": [*gen.MERGE, *gen.KEEP_BOTH, "single"],
              "holder": list(gen.HOLDERS), "intent": list(gen.INTENTS), "context": list(gen.CONTEXTS),
              "aspect": list(gen.ASPECTS), "probe family": ["revised", "keep-both", "unrevised"]}
    for name, cs in d.items():
        md += ["", f"### {name}", "", dist_table(cs, orders.get(name))]
    md += ["", "Aspect rates like for like: standing statements on venue concepts (all four aspects allowed). A "
               "statement that can name an aspect does so with probability 0.2/0.7 = 0.286, spread uniformly over "
               "the aspects its concept allows, so on venue concepts each aspect is drawn at 0.071 per free draw "
               "(anchors of intent-shift, context and concept-distractor cases are general by construction, which "
               "lowers all four alike). Genre concepts allow only timing, so timing is the most frequent aspect "
               "overall.", "",
           table([[a] + [f"{sum(t['gold']['aspect'] == a for t in venue[s])} / {len(venue[s])} = "
                         f"{sum(t['gold']['aspect'] == a for t in venue[s]) / max(1, len(venue[s])):.3f}" for s in SPLITS]
                  for a in ("price", "quality", "timing", "place")], ["aspect", *SPLITS])]
    fam = {s: d["probe family"][s] for s in SPLITS}
    md += ["", "Paper-comparable figure (card §4, decision D-probes) = 0.8 × revised + 0.2 × unrevised; "
               "keep-both is reported separately (ours). Probes per family: "
           + "; ".join(f"{s}: {fam[s]['revised']} revised, {fam[s]['keep-both']} keep-both, {fam[s]['unrevised']} unrevised"
                       for s in SPLITS) + "."]
    md += ["", "## Estimated model calls on dev", "",
           f"Dev has {call_info['turns']} turns ({call_info['preference_statements']} preference statements, "
           f"{call_info['smalltalk']} small talk) and {call_info['probes']} probes. Every system ingests every turn.", "",
           table(call_rows, ["system", "ingest calls, one model", "both models", "assumption"]), "",
           f"Ingest total: {call_info['ingest_calls_per_model']} calls per model, "
           f"{call_info['ingest_calls_both_models']} for qwen2.5:7b and llama3.2:3b "
           f"(about {call_info['seconds_at_0.9s_per_call_ingest_both_models'] / 3600:.1f} h at 0.9 s per call). "
           f"If the answer prompt is run on every probe for all 11 system variants: "
           f"{call_info['answer_calls_per_model_if_run']} more per model. Retrieval metrics (card §2) need no answer calls."]
    md += ["", "## Dev examples (first 3 cases of each type, by case id)", examples(data["dev"][0]), ""]
    (OUT / "validation.md").write_text("\n".join(md))
    js = {"checks": {k: {"pass": not v, "errors": v[:50]} for k, v in checks.items()}, "label_share": label,
          "advice_share": advice, "distributions": {k: {s: dict(sorted(c.items())) for s, c in v.items()} for k, v in d.items()},
          "calls_dev": call_info, "phrase_change": {s: dict(v) for s, v in pc.items()},
          "rules": {s: dict(v) for s, v in rules.items()}, "phrase_containment": {s: {"n": v["n"], "of": v["of"]} for s, v in contain.items()}}
    (OUT / "validation.json").write_text(json.dumps(js, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    for k, v in checks.items():
        print(f"{'PASS' if not v else 'FAIL'}  {k}" + ("" if not v else f": {v[:3]}"))
    print(f"-> {OUT / 'validation.md'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
