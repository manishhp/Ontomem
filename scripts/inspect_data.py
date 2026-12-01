"""Read-only first look at the downloaded data. Writes results/data_inspection.md.

For each dataset: files, sizes, formats; the field paths (with value types) of
each record type, unioned over every file of that type; one example record of
each type; and for LongMemEval the knowledge-update counts and how
answer-bearing turns are marked.

Examples are abbreviated so the report stays readable: strings longer than
STR_CAP characters are cut (with the original length noted) and lists show their
first LIST_CAP items plus a count. Nothing here interprets the data.

Also writes results/personamem_inspection.md (PersonaMem 32k).

Usage: python -I scripts/inspect_data.py [--only longmemeval|perma|personamem]
"""
from __future__ import annotations

import collections
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "results" / "data_inspection.md"
STR_CAP = 300
LIST_CAP = 2
MAP_THRESHOLD = 12  # dicts with more keys than this are treated as maps: key -> {*}


# ---------------------------------------------------------------- helpers
def tname(v) -> str:
    return {dict: "object", list: "array", str: "string", bool: "bool", int: "int",
            float: "float", type(None): "null"}[type(v)]


def schema(v, path: str, acc: dict, key_samples: dict) -> None:
    acc.setdefault(path, collections.Counter())[tname(v)] += 1
    if isinstance(v, dict):
        if len(v) > MAP_THRESHOLD:
            key_samples.setdefault(path, set()).update(list(v)[:5])
            for x in v.values():
                schema(x, f"{path}.{{*}}", acc, key_samples)
        else:
            for k, x in v.items():
                schema(x, f"{path}.{k}", acc, key_samples)
    elif isinstance(v, list):
        for x in v:
            schema(x, f"{path}[]", acc, key_samples)


def abbreviate(v, cap_str: int = STR_CAP):
    if isinstance(v, str):
        return v if len(v) <= cap_str else v[:cap_str] + f" …[{len(v)} chars]"
    if isinstance(v, list):
        out = [abbreviate(x, cap_str) for x in v[:LIST_CAP]]
        if len(v) > LIST_CAP:
            out.append(f"…[+{len(v) - LIST_CAP} more, {len(v)} total]")
        return out
    if isinstance(v, dict):
        return {k: abbreviate(x, cap_str) for k, x in v.items()}
    return v


REDACT = {"hashed_ip", "header", "state"}  # WildChat request metadata of real users


def redact(v):
    if isinstance(v, dict):
        return {k: ("<redacted>" if k in REDACT and x is not None else redact(x)) for k, x in v.items()}
    if isinstance(v, list):
        return [redact(x) for x in v]
    return v


def schema_table(acc: dict, key_samples: dict, limit: int = 120) -> str:
    lines = ["| path | types (count) |", "| --- | --- |"]
    for i, (p, c) in enumerate(acc.items()):
        if i >= limit:
            lines.append(f"| … {len(acc) - limit} more paths | |")
            break
        types = ", ".join(f"{t} ({n})" for t, n in c.most_common())
        lines.append(f"| `{p}` | {types} |")
    for p, ks in key_samples.items():
        lines.append(f"\nMap at `{p}`: dynamic keys, e.g. {sorted(ks)[:8]}")
    return "\n".join(lines)


def fence(obj) -> str:
    return "```json\n" + json.dumps(obj, indent=1, ensure_ascii=False) + "\n```"


def human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def file_listing(base: Path) -> tuple[str, dict]:
    def pattern_of(rel: str) -> str:
        rel = re.sub(r"user\d+", "user{N}", rel)
        rel = re.sub(r"(SD-[A-Za-z ]+|MD)-task-\d+_\d", lambda m: ("SD-{domain}" if m.group(1) != "MD" else "MD") + "-task-{K}_{T}", rel)
        return re.sub(r"WildChat-1M/.+_labeled_checked", "WildChat-1M/{country}_labeled_checked", rel)
    groups = collections.defaultdict(list)
    for p in sorted(base.rglob("*")):
        rel = str(p.relative_to(base))
        if p.is_file() and ".cache" not in rel.split("/"):
            groups[pattern_of(rel)].append(p)
    lines = ["| file pattern | files | total size | format |", "| --- | --- | --- | --- |"]
    for pat, ps in sorted(groups.items()):
        lines.append(f"| `{pat}` | {len(ps)} | {human(sum(p.stat().st_size for p in ps))} | {ps[0].suffix or '(none)'} |")
    total = sum(p.stat().st_size for ps in groups.values() for p in ps)
    lines.append(f"| **total** | {sum(map(len, groups.values()))} | {human(total)} | |")
    return "\n".join(lines), groups


# ---------------------------------------------------------------- PERMA
def perma(md: list[str]) -> None:
    base = DATA / "perma"
    md.append("## PERMA (`data/perma/`)\n")
    listing, groups = file_listing(base)
    md.append(listing + "\n")
    users = sorted({m.group(0) for p in base.glob("*/user*") for m in [re.search(r"user\d+", p.name)] if m})
    md.append(f"Users (directories under tasks/ and profile/): {len(users)}: {', '.join(users)}\n")

    # record = how one item of the file is defined
    def records(pat: str, obj):
        if pat.endswith("profile.json"):
            return [obj]
        if pat.endswith(("tasks.json", "tasks_md.json")):
            return list(obj.values())
        if "input_data" in pat:
            return obj["overall"]
        if pat.endswith(".json") and pat.startswith("evaluation/"):
            return [obj]
        if isinstance(obj, list):
            return obj
        if isinstance(obj, dict):
            return [obj]
        return []

    for pat, ps in sorted(groups.items()):
        if not pat.endswith(".json"):
            continue
        acc, keys, n_rec, example = {}, {}, 0, None
        for p in ps:
            with p.open() as f:
                obj = json.load(f)
            top = f"top-level {tname(obj)}" + (f" with keys {list(obj)[:6]}" if isinstance(obj, dict) else "")
            for r in records(pat, obj):
                schema(r, "$", acc, keys)
                n_rec += 1
                if example is None:
                    example = r
        md.append(f"### `{pat}`\n")
        md.append(f"{len(ps)} files; {top} (last file); {n_rec} records in total.\n")
        md.append(schema_table(acc, keys) + "\n")
        ex = abbreviate(redact(example))
        if "input_data" in pat and isinstance(ex, dict):
            # context is a list of [messages, date] sessions; show one session only
            ex = dict(ex)
            ex["context"] = abbreviate(example["context"][:1]) + [f"…[{len(example['context'])} sessions total]"]
        md.append("Example record (abbreviated):\n\n" + fence(ex) + "\n")


# ---------------------------------------------------------------- LongMemEval
def longmemeval(md: list[str]) -> None:
    base = DATA / "longmemeval"
    md.append("## LongMemEval (`data/longmemeval/`)\n")
    listing, _ = file_listing(base)
    md.append(listing + "\n")
    src = json.loads((base / "SOURCE.json").read_text())
    md.append(f"Source: HF dataset `{src['repo_id']}` @ `{src['revision']}`, licence on the dataset card: "
              f"`{src['licence']}`, named by {src.get('source_named_by')}.\n")

    data = json.loads((base / "longmemeval_oracle.json").read_text())
    acc, keys = {}, {}
    for r in data:
        schema(r, "$", acc, keys)
    md.append(f"### `longmemeval_oracle.json`\n\nTop level: array of {len(data)} question records.\n")
    md.append(schema_table(acc, keys) + "\n")

    types = collections.Counter(r["question_type"] for r in data)
    md.append("Question types:\n\n| question_type | n | of which `_abs` |\n| --- | --- | --- |")
    for t, n in types.most_common():
        a = sum(1 for r in data if r["question_type"] == t and r["question_id"].endswith("_abs"))
        md.append(f"| {t} | {n} | {a} |")
    md.append("")

    ku = [r for r in data if r["question_type"] == "knowledge-update"]
    has_vals = collections.Counter()
    for r in data:
        for s in r["haystack_sessions"]:
            for t in s:
                has_vals[(t["role"], repr(t.get("has_answer", "<missing>")))] += 1
    per_q = collections.Counter()
    ans_sess = collections.Counter()
    user_turns_ku = 0
    for r in ku:
        n = sum(1 for s in r["haystack_sessions"] for t in s if t.get("has_answer") is True)
        per_q[n] += 1
        user_turns_ku += sum(1 for s in r["haystack_sessions"] for t in s if t["role"] == "user")
        marked_sess = sum(1 for s in r["haystack_sessions"] if any(t.get("has_answer") for t in s))
        ans_sess[(len(r["answer_session_ids"]), marked_sess)] += 1
    md.append(f"### Knowledge-update questions\n\n- Count: **{len(ku)}** "
              f"({sum(r['question_id'].endswith('_abs') for r in ku)} of them abstention, `_abs`).")
    md.append(f"- User turns across the sessions of these {len(ku)} questions: {user_turns_ku}.")
    md.append("- `has_answer` values over all turns of all 500 questions, by role: " +
              ", ".join(f"{role} {v}: {n}" for (role, v), n in sorted(has_vals.items())))
    md.append("- Turns with `has_answer: true` per knowledge-update question: " +
              ", ".join(f"{k} turns → {v} questions" for k, v in sorted(per_q.items())))
    md.append("- (len(answer_session_ids), sessions containing a `has_answer: true` turn) per KU question: " +
              ", ".join(f"{k} → {v}" for k, v in sorted(ans_sess.items())))
    md.append("- `haystack_session_ids` in the oracle file are not sorted by time (README); order sessions by "
              "`haystack_dates` before treating one answer turn as earlier.\n")

    ex = next(r for r in ku if not r["question_id"].endswith("_abs"))
    show = {k: v for k, v in ex.items() if k != "haystack_sessions"}
    show["haystack_sessions"] = [
        [{**t, "content": t["content"] if t["role"] == "user" else abbreviate(t["content"])} for t in s]
        for s in ex["haystack_sessions"]
    ]
    md.append("Example knowledge-update record (complete; assistant turns cut at "
              f"{STR_CAP} characters, user turns in full):\n\n" + fence(show) + "\n")
    md.append("Answer-bearing turns of that example:\n")
    order = sorted(range(len(ex["haystack_dates"])), key=lambda i: ex["haystack_dates"][i])
    for i in order:
        for t in ex["haystack_sessions"][i]:
            if t.get("has_answer"):
                md.append(f"- {ex['haystack_dates'][i]} ({ex['haystack_session_ids'][i]}, {t['role']}): "
                          f"{t['content']}")
    md.append("")


# ---------------------------------------------------------------- PersonaMem
PM_OUT = ROOT / "results" / "personamem_inspection.md"
UPDATE_TYPES_ASKED = ["acknowledge latest user preferences", "track_full_preference_evolution"]
NEG_CUE = re.compile(r"\b(dislik\w*|avoid\w*|not really|not a fan|don'?t (?:like|enjoy|love)|do not (?:like|enjoy)|"
                     r"didn'?t|did not|wasn'?t|aren'?t|isn'?t|hate\w*|no longer|anymore|stopped|lost interest|"
                     r"not interested|not (?:particularly|too|very|that)|uncomfortable|awkward|out of place|"
                     r"stifl\w*|frustrat\w*|thought you)\b", re.I)
PREF_CLAIM = re.compile(r"\b(you (?:like|love|enjoy|prefer|dislike|hate|avoid)|your (?:love|passion|interest)|"
                        r"remember|recall|thought you|you(?:'ve| have)? (?:always )?(?:enjoyed|liked|loved|preferred))\b", re.I)
STOP = set("""a an the and or but if of to in on at for with from by as is are was were be been being it its this that
these those you your i me my we our they their he she him her his them there here so such very just also too
than then now not no do does did have has had will would can could should may might must about into over after
before up down out more most some any all each own same other really what which who whom how when where why
remember recall thought like likes liked love loves loved enjoy enjoys enjoyed prefer preferred dislike dislikes
disliked avoid avoiding hate it's that's i'm you're you've great wonderful lovely sounds seems must""".split())


def pm_options(s: str) -> list[str]:
    import ast
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        return ast.literal_eval(s)


def pm_letter(opt: str) -> str:
    m = re.match(r"\s*\(([a-z])\)", opt)
    return f"({m.group(1)})" if m else "?"


def content_tokens(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z][a-z'-]+", s.lower()) if w not in STOP and len(w) > 2}


def variable_parts(options: list[str]) -> list[str]:
    """Each option minus the word prefix and suffix that all options share."""
    toks = [re.sub(r"^\s*\([a-z]\)\s*", "", o).split() for o in options]
    pre = 0
    while all(len(t) > pre for t in toks) and len({t[pre] for t in toks}) == 1:
        pre += 1
    suf = 0
    while all(len(t) > pre + suf for t in toks) and len({t[-1 - suf] for t in toks}) == 1:
        suf += 1
    return [" ".join(t[pre:len(t) - suf]) for t in toks]


def option_role(opt: str, correct_opt: str, is_correct: bool) -> str:
    """Heuristic: a memory claim whose polarity (negative cue present or not) differs from the correct
    option's and that shares a content word with it is 'opposite polarity'."""
    if is_correct:
        return "correct"
    if not PREF_CLAIM.search(opt):
        return "generic (no memory claim)"
    same_topic = bool(content_tokens(opt) & content_tokens(correct_opt))
    if same_topic and bool(NEG_CUE.search(opt)) != bool(NEG_CUE.search(correct_opt)):
        return "opposite polarity"
    return "other claim (e.g. wrong topic)"


def personamem(md: list[str]) -> None:
    import csv
    import random
    import statistics
    base = DATA / "personamem"
    man = json.loads((DATA / "MANIFEST.json").read_text()).get("personamem", {})
    md += ["# PersonaMem inspection", "",
           "Generated by `scripts/inspect_data.py --only personamem` from `data/personamem/`. Do not edit by hand. "
           "No model calls.", "",
           f"Source: HF `{man.get('repo_id')}` @ `{man.get('revision')}`, licence on the dataset card: "
           f"`{man.get('licence')}`. Only the 32k files were downloaded.", ""]
    listing, _ = file_listing(base)
    md.append(listing + "\n")

    with (base / "questions_32k.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    ctx: dict[str, list[dict]] = {}
    n_lines = 0
    with (base / "shared_contexts_32k.jsonl").open() as f:
        for line in f:
            if line.strip():
                n_lines += 1
                ctx.update(json.loads(line))

    # ---- schema
    acc, keys = {}, {}
    for r in rows:
        schema(r, "$", acc, keys)
    md += ["## `questions_32k.csv`", "", f"{len(rows)} rows. Columns (all strings in the CSV):", "",
           schema_table(acc, keys), "", "`all_options` is a list literal: JSON in some rows, a Python list "
           "(single quotes) in others; parsed with json, falling back to ast.literal_eval. "
           f"Options per question: {dict(collections.Counter(len(pm_options(r['all_options'])) for r in rows))}. "
           f"Correct letters: {dict(sorted(collections.Counter(r['correct_answer'] for r in rows).items()))}.", ""]
    acc, keys = {}, {}
    for v in ctx.values():
        schema(v, "$.{context}", acc, keys)
    md += ["## `shared_contexts_32k.jsonl`", "",
           f"{n_lines} lines; each line is an object {{shared_context_id: [messages]}}; {len(ctx)} contexts in total.", "",
           schema_table(acc, {}), ""]

    # ---- counts
    personas = sorted({r["persona_id"] for r in rows}, key=int)
    per_ctx = []
    for cid, msgs in ctx.items():
        sess = sum(1 for m in msgs if m["role"] == "system")
        users = [m for m in msgs if m["role"] == "user"]
        per_ctx.append((cid, len(msgs), sess, len(users)))
    stat = lambda xs: f"min {min(xs)}, median {statistics.median(xs):g}, max {max(xs)}, total {sum(xs)}"
    user_all = [m["content"] for msgs in ctx.values() for m in msgs if m["role"] == "user"]
    ctx_per_persona = collections.Counter()
    for cid in ctx:
        ps = {r["persona_id"] for r in rows if r["shared_context_id"] == cid}
        for p in ps:
            ctx_per_persona[p] += 1
    md += ["## Counts", "",
           f"- Personas (`persona_id`): **{len(personas)}**",
           f"- Shared contexts: **{len(ctx)}** (all {len({r['shared_context_id'] for r in rows})} referenced by questions); "
           f"contexts per persona: {dict(sorted(collections.Counter(ctx_per_persona.values()).items()))} (n contexts: n personas)",
           f"- Sessions per context: {stat([p[2] for p in per_ctx])}. Rule: a session starts at each `role: system` "
           "message (the persona description, repeated at each session start); the files carry no other session marker.",
           f"- User turns per context: {stat([p[3] for p in per_ctx])}. {sum(c.startswith('User:') for c in user_all)} of "
           f"{len(user_all)} user turns begin with the literal prefix 'User:'.",
           f"- Distinct user-turn texts across all contexts: {len(set(user_all))} (contexts of one persona can share sessions).",
           f"- Messages per context: {stat([p[1] for p in per_ctx])}",
           f"- Topics: {dict(sorted(collections.Counter(r['topic'] for r in rows).items()))}", "",
           "Questions per `question_type` (exact strings):", "", "| question_type | questions |", "| --- | --- |"]
    qt = collections.Counter(r["question_type"] for r in rows)
    for t, n in qt.most_common():
        md.append(f"| `{t}` | {n} |")
    qpc = collections.Counter(r["shared_context_id"] for r in rows)
    md += ["", f"Questions per context: {stat(list(qpc.values()))}. Questions per persona: "
           f"{stat(list(collections.Counter(r['persona_id'] for r in rows).values()))}.", ""]

    # ---- the two update types
    md += ["## The two update types", ""]
    missing = [t for t in UPDATE_TYPES_ASKED if t not in qt and t.replace(' ', '_') not in qt]
    if missing:
        md += [f"**Not in this file:** {', '.join(repr(t) for t in missing)}. The 32k CSV has no `question_type` for the "
               "PersonaMem paper's 'Acknowledge latest user preferences' skill; the seven strings present are listed "
               "above. The README does not map type strings to skill names. The nearest candidate by option structure is "
               "`recall_user_shared_facts`, whose options often include one with the opposite preference "
               "(e.g. 'I thought you preferred avoiding …'); that is a candidate, not a documented mapping. Examples of "
               "it are shown below in place of the missing type.", ""]
    rng = random.Random(0)
    example_flags: list[tuple[str, list[str]]] = []
    for t in ["recall_user_shared_facts (candidate for 'acknowledge latest user preferences')",
              "track_full_preference_evolution"]:
        tname_ = t.split(" ")[0]
        rs = [r for r in rows if r["question_type"] == tname_]
        md += [f"### `{t}` ({len(rs)} questions): 3 examples, random.Random(0)", ""]
        for r in rng.sample(rs, 3):
            if tname_ == "recall_user_shared_facts":
                _o = pm_options(r["all_options"])
                _ci = next(i for i, o in enumerate(_o) if pm_letter(o) == r["correct_answer"])
                _flag = [pm_letter(o) for i, o in enumerate(_o) if option_role(o, _o[_ci], i == _ci) == "opposite polarity"]
                example_flags.append((r["question_id"], _flag))
            opts = pm_options(r["all_options"])
            md += [f"- question_id `{r['question_id']}`, persona {r['persona_id']}, topic {r['topic']}, "
                   f"distance_to_ref_in_blocks {r['distance_to_ref_in_blocks']}, end_index {r['end_index_in_shared_context']}",
                   f"- **Question:** {r['user_question_or_message']}", "- **Options:**"]
            for o in opts:
                md.append(f"  - {o}{'  ← **correct**' if pm_letter(o) == r['correct_answer'] else ''}")
            md += [f"- **Correct:** {r['correct_answer']}", ""]

    # ---- outdated-preference check
    md += ["## Does a wrong option state the user's older preference?", "",
           "No column marks option roles or an outdated option; the CSV gives only the options and the correct letter. "
           "So any 'picked the outdated preference' count needs a rule of our own. What the data supports:", ""]
    INITIAL = re.compile(r"\b(initial(?:ly)?|at first|originally|first|began|used to|in the beginning|start(?:ed)?)\b", re.I)
    rs = [r for r in rows if r["question_type"] == "track_full_preference_evolution"]
    vp_initial, opts_total, all_initial_q = 0, 0, 0
    for r in rs:
        vparts = variable_parts(pm_options(r["all_options"]))
        hits = [bool(INITIAL.search(v)) for v in vparts]
        vp_initial += sum(hits)
        opts_total += len(hits)
        all_initial_q += all(hits)
    md += [f"### `track_full_preference_evolution` ({len(rs)} questions)", "",
           "The cue-word role rule does not apply here: every option, the correct one included, describes a change "
           "of preference. Instead, the part where the four options differ was checked for words that describe the "
           f"starting stance (regex `INITIAL`: initially, at first, originally, …): {vp_initial} of {opts_total} "
           f"differing parts; in {all_initial_q} of {len(rs)} questions all four do.", ""]
    for tname_ in ["recall_user_shared_facts", "recalling_the_reasons_behind_previous_updates"]:
        rs = [r for r in rows if r["question_type"] == tname_]
        roles = collections.Counter()
        q_with_opp = 0
        supported = 0
        varlens = []
        for r in rs:
            opts = pm_options(r["all_options"])
            vparts = variable_parts(opts)
            varlens.append(statistics.median(len(v.split()) for v in vparts))
            ci = next(i for i, o in enumerate(opts) if pm_letter(o) == r["correct_answer"])
            rl = [option_role(o, opts[ci], i == ci) for i, o in enumerate(opts)]
            roles.update(rl)
            opp = [i for i, x in enumerate(rl) if x == "opposite polarity"]
            if opp:
                q_with_opp += 1
                # is the opposite claim backed by an earlier user turn in this question's context?
                cut = int(r["end_index_in_shared_context"])
                turns = [m["content"] for m in ctx[r["shared_context_id"]][:cut] if m["role"] == "user"]
                topic = content_tokens(vparts[ci]) | content_tokens(r["user_question_or_message"])
                # the opposite option's polarity, stated by the user earlier on the same topic
                neg = bool(NEG_CUE.search(opts[opp[0]]))
                hits = [t for t in turns if bool(NEG_CUE.search(t)) == neg and len(content_tokens(t) & topic) >= 2]
                supported += bool(hits)
        md += [f"### `{tname_}` ({len(rs)} questions)", "",
               f"- Median length of the part where the four options differ: {statistics.median(varlens):g} words.",
               "- Option roles by a cue-word rule (heuristic; regexes `PREF_CLAIM` and `NEG_CUE` in the script): " +
               ", ".join(f"{k} {v}" for k, v in roles.most_common()),
               f"- Questions with at least one wrong option of opposite polarity: {q_with_opp} of {len(rs)}. "
               "This is a lower bound: the cue list misses some phrasings of dislike.",
               f"- Of those, questions whose context before `end_index` has a user turn with the opposite option's "
               f"polarity and ≥ 2 content words shared with the correct option or the question: {supported} (heuristic; "
               "it shows the user once spoke that way about the topic, not that the option is exactly an earlier preference)"
               + (". It matches almost every flagged question, so it is too permissive to tell an outdated preference "
                  "from a plain negation." if q_with_opp and supported / q_with_opp > 0.9 else "."),
               ""]
    md += ["Check of the rule against the three `recall_user_shared_facts` examples above, each of which has an "
           "opposite-preference option on hand reading: flagged " +
           "; ".join(f"`{q[:8]}` → {f or 'none'}" for q, f in example_flags) + ".", ""]
    md += ["Reading of the examples above and the counts:", "",
           "- `track_full_preference_evolution`: the four options narrate the same preference history and each wrong "
           "option perturbs one step: the polarity of the initial or an intermediate stance, the order of two steps, or "
           "a dropped step. Some perturbations leave an older stance as the final one (example above: 'shifted into a "
           "continued liking for courtroom dramas' drops the later dislike), i.e. they present an outdated preference "
           "as current; others only misstate an earlier step. Which is which is not marked and is not separable by a "
           "simple rule.",
           "- `recall_user_shared_facts`: wrong options are of three kinds: the opposite preference (positive or "
           "negative, whichever the correct one is not), a wrong topic, or a generic reply with no memory. The "
           "opposite-preference option is the only candidate for 'outdated', and the data does not say whether it is "
           "the user's earlier preference or just a negation.",
           "- `recalling_the_reasons_behind_previous_updates`: options differ in the stated *reason* for an earlier "
           "change; wrong options give other reasons.",
           "- Conclusion: 'picked the outdated preference' cannot be counted from the release as is. It can be "
           "approximated for `recall_user_shared_facts` by the opposite-polarity option, with the caveat above; a "
           "reliable count would need labelling the option roles (by hand or a separate, documented model pass).", ""]

    # ---- call estimate
    n_user = sum(p[3] for p in per_ctx)
    per_turn = ["S1", "S1-rules", "S2-stateless", "S2-store-keys", "S3", "S4"]
    md += ["## Model-call estimate (if every user turn is processed once per system)", "",
           f"- User turns over all {len(ctx)} contexts: **{n_user}** ({len(set(user_all))} distinct texts). "
           "Each context is ingested once; a question reads the store as of its `end_index`.",
           f"- Per-turn model systems: {', '.join(per_turn)} = {len(per_turn)}. No ingestion calls: S0, S4-lookup "
           "(exact label lookup), Oracle, Sim.",
           f"- Ingestion: {n_user} × {len(per_turn)} systems = **{n_user * len(per_turn):,}** calls per model; "
           f"× 2 models (qwen2.5:7b, llama3.2:3b) = **{n_user * len(per_turn) * 2:,}**.",
           f"- Answering: {len(rows)} questions × 10 systems (S0, S1, S1-rules, S2 ×2, S3, S4, S4-lookup, Oracle, Sim at one "
           f"(p, q) cell) × 2 models = **{len(rows) * 10 * 2:,}** calls; each further Sim cell adds {len(rows) * 2:,}.",
           f"- Time at the Gate 1 probe's rate of 0.3–0.9 s per call (an estimate; PersonaMem turns are longer than "
           f"LongMemEval's): ingestion {n_user * len(per_turn) * 2 * 0.3 / 3600:.1f}–"
           f"{n_user * len(per_turn) * 2 * 0.9 / 3600:.1f} h, answering {len(rows) * 20 * 0.3 / 3600:.1f}–"
           f"{len(rows) * 20 * 0.9 / 3600:.1f} h.", ""]


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["longmemeval", "perma", "personamem"])
    only = ap.parse_args().only
    if only in (None, "longmemeval", "perma"):
        md = ["# Data inspection", "",
              "Generated by `scripts/inspect_data.py` from `data/` (see `data/MANIFEST.json` for revisions and sha256). "
              "Do not edit by hand.", ""]
        if only != "perma":
            longmemeval(md)
        if only != "longmemeval":
            perma(md)
        if only is None:  # a partial run must not overwrite the combined report
            OUT.parent.mkdir(exist_ok=True)
            OUT.write_text("\n".join(md) + "\n")
            print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")
    if only in (None, "personamem"):
        md = []
        personamem(md)
        PM_OUT.write_text("\n".join(md) + "\n")
        print(f"wrote {PM_OUT} ({PM_OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
