"""PersonaMem run (exploratory; pre-registration H3): S0, S2-eager-storekeys, S3, S4 on user turns only.

  python scripts/personamem_run.py --smoke                    # one persona, control question types only
  python scripts/personamem_run.py --personas all             # every persona, every question type
  python scripts/personamem_run.py --smoke --fake --out DIR   # scripted fake model (tests)
  ... --replay                                                # offline from the cassettes, writes <out>/replay/

--smoke picks the persona with the fewest user turns to ingest for its control-type questions and answers only
those types (suggest_new_ideas, generalizing_to_new_scenarios, provide_preference_aligned_recommendations,
recalling_facts_mentioned_by_the_user); the update types and recall_user_shared_facts are never touched.
Memory block: k = 6, B = 6,000 characters for PersonaMem (--k, --budget; PrefRev keeps B = 800).
Writes <out>/: answers/<system>.jsonl, decisions/<system>.jsonl, report.md, summary.json
(default out: results/personamem-<smoke|all>-b<budget>/<model>).
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from prefrev.harness import fake
from prefrev.harness import personamem as pm
from prefrev.harness import run as hr
from prefrev.harness.context import CAPS, Ctx
from prefrev.llm import DEFAULT_NUM_CTX, SEED, TEMPERATURE, FakeModel, OllamaClient
from prefrev.recorder import DEFAULT_CASSETTE_DIR, Recorder
from prefrev.runinfo import run_dirs, write_summary

ROOT = Path(__file__).resolve().parent.parent
EMBED_NUM_CTX = 2048
ROLES = {"fields": CAPS["fields"], "s2": CAPS["s2"], "s4_choose": CAPS["s4_choose"], "pm_answer": pm.ANSWER_CAP}


def opts(num_ctx, cap=None):
    o = {"temperature": TEMPERATURE, "seed": SEED, "num_ctx": num_ctx}
    return {"num_predict": cap, **o} if cap is not None else o


def recorders(args, cassette_dir):
    chat = {}
    for role, cap in ROLES.items():
        if args.fake:
            chat[role] = Recorder(FakeModel(fake.reply, tag="fake:f5", digest="0" * 64, options=opts(args.num_ctx, cap)),
                                  cassette_dir=cassette_dir)
        elif args.replay:
            chat[role] = Recorder.offline(args.model, cassette_dir=cassette_dir, options=opts(args.num_ctx, cap))
        else:
            chat[role] = Recorder(OllamaClient(args.model, num_ctx=args.num_ctx, options={"num_predict": cap}),
                                  cassette_dir=cassette_dir)
    if args.fake:
        emb = Recorder(FakeModel([], tag="fake:f5-embed", digest="1" * 64, options=opts(EMBED_NUM_CTX),
                                 embedder=fake.embedder), cassette_dir=cassette_dir)
    elif args.replay:
        emb = Recorder.offline(args.embed_model, cassette_dir=cassette_dir, options=opts(EMBED_NUM_CTX))
    else:
        emb = Recorder(OllamaClient(args.embed_model, num_ctx=EMBED_NUM_CTX), cassette_dir=cassette_dir)
    return chat, emb


def main() -> int:
    ap = argparse.ArgumentParser()
    who = ap.add_mutually_exclusive_group(required=True)
    who.add_argument("--smoke", action="store_true")
    who.add_argument("--persona", nargs="+")
    who.add_argument("--personas", choices=["all"])
    ap.add_argument("--types", nargs="+", help="question types (default: all; --smoke: control types)")
    ap.add_argument("--systems", nargs="+", default=list(pm.SYSTEMS), choices=list(pm.SYSTEMS))
    ap.add_argument("--model", default="qwen2.5:7b")
    ap.add_argument("--embed-model", default="nomic-embed-text:latest")
    ap.add_argument("--num-ctx", type=int, default=DEFAULT_NUM_CTX)
    ap.add_argument("--k", type=int, default=pm.K, help="facts per memory block")
    ap.add_argument("--budget", type=int, default=pm.BUDGET, help="memory block characters (PersonaMem: 6000)")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--replay", action="store_true")
    mode.add_argument("--fake", action="store_true")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()

    qs = pm.load_questions()
    if args.smoke:
        types = set(pm.CONTROL_TYPES)
        if args.types and set(args.types) - types:
            sys.exit("--smoke answers control question types only")
        n_user = {}

        def turns_before(c, n):
            if c not in n_user:
                n_user[c] = [i for i, m in enumerate(pm.load_contexts({c})[c]) if m.get("role") == "user"]
            return sum(i < n for i in n_user[c])
        personas = {pm.smoke_persona(qs, turns_before)}
    else:
        types = set(args.types) if args.types else {q["question_type"] for q in qs}
        personas = {q["persona_id"] for q in qs} if args.personas else set(args.persona)
    qs = [q for q in qs if q["persona_id"] in personas and q["question_type"] in types]
    if not qs:
        sys.exit("no questions selected")

    tag = args.model.replace(":", "_").replace("/", "_")
    out = args.out or (Path(tempfile.mkdtemp(prefix="pm-fake-")) if args.fake
                       else ROOT / "results" / f"personamem-{'smoke' if args.smoke else 'all'}-b{args.budget}" / tag)
    results = (ROOT / "results").resolve()
    if args.fake and out.resolve().is_relative_to(results):
        sys.exit("--fake must not write under results/")
    out, cassette_dir = run_dirs(out, args.replay, results, DEFAULT_CASSETTE_DIR)
    started = datetime.now(timezone.utc)

    users = pm.build_users(qs, pm.load_contexts({q["shared_context_id"] for q in qs}))
    print(f"personas {sorted(personas)}: {len(qs)} questions, {len(users)} contexts, "
          f"{sum(len(u.turns) for u in users)} user turns -> {out}")
    chat, emb = recorders(args, cassette_dir)
    ctx = Ctx(split="personamem", chat=chat, embed=emb)
    ing = pm.ingest(users, ctx, systems=args.systems)
    answers = pm.answer_all(qs, ing["stores"], ctx, k=args.k, budget=args.budget)

    for d in ("answers", "decisions"):
        (out / d).mkdir(exist_ok=True)
    acc = {}
    for name in args.systems:
        with (out / "answers" / f"{name}.jsonl").open("w") as f:
            for r in answers[name]:
                f.write(json.dumps(r, sort_keys=True) + "\n")
        with (out / "decisions" / f"{name}.jsonl").open("w") as f:
            for uid, ds in ing["decisions"][name].items():
                for d in ds:
                    f.write(json.dumps({"uid": uid, **d}, sort_keys=True, default=str) + "\n")
        acc[name] = pm.accuracy(answers[name])
    stats = hr.combined_stats(ctx)
    md = [f"# PersonaMem ({'smoke' if args.smoke else 'run'}), {chat['pm_answer'].description['tag']}: EXPLORATORY", "",
          "Generated by `scripts/personamem_run.py`; do not edit. User turns only; S1 left out for cost.", "",
          f"Personas: {', '.join(sorted(personas, key=int))}. Questions: {len(qs)}. Contexts: {len(users)}. "
          f"User turns ingested: {sum(len(u.turns) for u in users)}. Memory block: k = {args.k}, B = {args.budget}.", "",
          "| system | facts per block (mean) | blocks with 0 facts |", "| --- | --- | --- |",
          *[f"| {n} | {sum(len(r['shown_sids']) for r in answers[n]) / len(answers[n]):.2f} | "
            f"{sum(not r['shown_sids'] for r in answers[n])} of {len(answers[n])} |" for n in args.systems], "",
          "| system | question type | n | answered | accuracy | 95% CI (personas) |", "| --- | --- | --- | --- | --- | --- |"]
    for name, by in acc.items():
        for t, a in by.items():
            md.append(f"| {name} | {t} | {a['n']} | {a['answered']} | {a['accuracy']:.3f} | [{a['ci'][0]:.3f}, {a['ci'][1]:.3f}] |")
    md += ["", "| pass | asked | failures | invalid |", "| --- | --- | --- | --- |",
           *[f"| {k} | {s.asked} | {s.failed} | {s.invalid_replies} |" for k, s in sorted(ctx.stats.items())], ""]
    (out / "report.md").write_text("\n".join(md))
    write_summary(out, model=[{"role": k, **r.description} for k, r in chat.items()] + [{"role": "embed", **emb.description}],
                  seed=SEED, stats=stats, started_at=started,
                  extra={"dataset": "PersonaMem 32k", "personas": sorted(personas, key=int), "types": sorted(types),
                         "systems": args.systems, "questions": len(qs), "k": args.k, "budget": args.budget, "smoke": args.smoke, "accuracy": acc})
    print((out / "report.md").read_text())
    print(f"complete={stats.complete}  failures={stats.failed}  invalid={stats.invalid_replies}  -> {out}")
    return 0 if stats.complete else 1


if __name__ == "__main__":
    raise SystemExit(main())
