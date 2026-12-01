"""Read-only first look at the downloaded data. Writes results/data_inspection.md.

For each dataset: files, sizes, formats; the field paths (with value types) of
each record type, unioned over every file of that type; one example record of
each type; and for LongMemEval the knowledge-update counts and how
answer-bearing turns are marked.

Examples are abbreviated so the report stays readable: strings longer than
STR_CAP characters are cut (with the original length noted) and lists show their
first LIST_CAP items plus a count. Nothing here interprets the data.

Usage: python -I scripts/inspect_data.py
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


def main() -> None:
    md = ["# Data inspection", "",
          "Generated by `scripts/inspect_data.py` from `data/` (see `data/MANIFEST.json` for revisions and sha256). "
          "Do not edit by hand.", ""]
    longmemeval(md)
    perma(md)
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text("\n".join(md) + "\n")
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
