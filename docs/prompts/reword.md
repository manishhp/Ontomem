# Rewording pass: the rewriter prompt (card §4)

Written by us (Gate-2 item 4). One call per preference statement, sent to **qwen2:7b**, which is not a model we
evaluate. Settings: temperature 0, seed 7, output cap 80 tokens ("at most 80 tokens for a rewrite", card App. F).
The reply is plain text. Small talk is not rewritten.

KEEP lists the spans that must survive word for word, each in double quotes: the concept phrase, the holder
words, and the strength, context and aspect wordings when present. `prefrev.bench.reword` checks the reply and
keeps a rewrite only if every check passes; otherwise the template sentence stays (card §4: "keep a rewrite only
if every name and value survives", and reject any rewrite that contains an ontology label).

Placeholders: KEEP (comma-separated quoted spans), TEXT (the template sentence).

<!-- TEMPLATE START -->
```text
Rewrite the message below the way a real person might say it to their assistant in a chat. Change the wording and the sentence structure, but keep the meaning: who it is about, what they like or dislike, how strongly, and whether it is an ongoing taste, a past experience or a plan.

Keep these words exactly as written: <<KEEP>>.
Do not add any new detail. Reply with the rewritten message only.

Message: <<TEXT>>
```
<!-- TEMPLATE END -->
