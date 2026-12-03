# Rewording pass: instructions for the agent rewriter (frozen)

Written for the rewording brief (notebook D-reword). These instructions are committed before any rewrite and
are not changed afterwards; the test split is rewritten later with this same file. The rewriter is a Claude
model working as a coding agent. `scripts/reword_apply.py` checks every rewrite in code
(`prefrev.bench.reword.CHECKS`); a rewrite that fails any check is dropped and the template sentence stays.

## Input

`data/prefrev/reword/<split>.input.jsonl`, one JSON object per line:

- `sid`: the statement id;
- `sentence`: one template sentence in which a user tells their assistant about a preference;
- `keep`: the must-keep spans: the holder words (who the preference belongs to, when it is not the user), the
  strength adverb, and the concept phrase or the aspect wording around it.

Read only this file while rewriting. Do not open the statements, gold labels, probes, ontology or any results.

## Task

Rewrite each `sentence` the way a real person might say it to their assistant in a chat.

1. **One natural sentence.** No greeting ("Hey", "Hi there"), no sign-off, no second sentence, no filler such as
   "just so you know" or "I wanted to tell you". End with `.`, `!` or `?`.
2. **Same meaning, nothing added or lost.** Keep:
   - the holder: the same person (the user, or the same friend or relative);
   - the polarity: likes stays likes, dislikes stays dislikes;
   - the strength: how strongly they feel;
   - the intent: an ongoing taste stays ongoing; something that happened stays in the past; a plan or wish
     stays a plan;
   - the context: the same situation (for example at work, while travelling, with friends), or none if the
     sentence names none;
   - the aspect: what about the thing they are talking about (for example its price), if the sentence says.

   Add no new detail: no reasons, places, times, people, brands or examples that are not in the sentence.
3. **Keep every `keep` span exactly**, word for word and in the same order of words. Only the first letter's
   case may change at the start of the sentence. Do not split a span, inflect it or put words inside it.
4. **No new category words.** Do not replace or explain the concept phrase with a broader or more standard name
   (for example "movies", "music", "cuisine", "documentaries"); keep the user's own words.
5. **Change the wording and the sentence structure** where you can: move the spans around, change the verb,
   use a contraction or a casual turn of phrase. A rewrite equal to the sentence is allowed only when nothing
   else keeps rules 1–4.

## Output

Work in batches of 50 input lines, in file order. For each batch write
`data/prefrev/reword/<split>.batches/NN.jsonl` (NN = 01, 02, ...), one JSON object per input line, same order:

```json
{"sid": "<sid>", "rewrite": "<one sentence>", "model": "<exact model id>", "date": "<YYYY-MM-DD>"}
```

When every batch is written, concatenate them in order into `data/prefrev/reword/<split>.jsonl`. Then run
`python scripts/reword_apply.py --split <split>`. Do not edit a rewrite after seeing the check results.
