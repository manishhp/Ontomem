# Gate 1: answer-span labelling, v2 (run 2)

Revision of `gate1_span.md` for Gate 1 run 2 (the one permitted revision; reason in `notebook.md`).
In run 1 the model often replied to the user's message instead of copying from it. v2 presents the
turn as delimited, quoted source text inside the instruction. The paper's instruction sentence
(App. E, p. 14) is kept verbatim. Output cap 32 tokens (App. F, p. 15). No JSON schema. The
matching rules are unchanged.

Placeholders: QUESTION, QUESTION_DATE, TURN_DATE, TURN.

<!-- TEMPLATE START -->
```text
Below is a message the user wrote on <<TURN_DATE>>, quoted as source text between the lines MESSAGE START and MESSAGE END. Do not reply to it; copy from it.

MESSAGE START
<<TURN>>
MESSAGE END

Question (asked on <<QUESTION_DATE>>): <<QUESTION>>

Copy, verbatim and in at most eight words, the span that answered the question at that time. Reply with the span only, taken from the quoted message.
```
<!-- TEMPLATE END -->
